import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError

import app.database as database
import app.main as bluehub
from app.models import Base, Call, RoomMember, Session, User, utcnow
from app.security import verify_pin
from app.rate_limit import reset_for_tests


class BlueHubTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.engine = create_engine(
            f"sqlite:///{Path(self.temp_dir.name) / 'test.db'}",
            connect_args={"check_same_thread": False},
        )
        Base.metadata.create_all(self.engine)
        with self.engine.begin() as conn:
            conn.exec_driver_sql(
                """CREATE TRIGGER room_member_capacity_insert BEFORE INSERT ON room_members WHEN
                (SELECT COUNT(*) FROM room_members WHERE room_id=NEW.room_id AND revoked_at IS NULL)>=2
                BEGIN SELECT RAISE(ABORT,'room capacity reached'); END"""
            )
            conn.exec_driver_sql(
                """CREATE TRIGGER room_member_capacity_update BEFORE UPDATE OF revoked_at,room_id ON room_members WHEN
                NEW.revoked_at IS NULL AND OLD.revoked_at IS NOT NULL AND
                (SELECT COUNT(*) FROM room_members WHERE room_id=NEW.room_id AND revoked_at IS NULL)>=2
                BEGIN SELECT RAISE(ABORT,'room capacity reached'); END"""
            )
        database.SessionLocal.configure(bind=self.engine)
        bluehub.SessionLocal.configure(bind=self.engine)
        bluehub.connections.clear()
        bluehub.active_calls.clear()
        bluehub.video_pending.clear()
        bluehub.video_accepted.clear()
        bluehub.connection_loops.clear()
        reset_for_tests()
        self.a, self.b, self.c = (TestClient(bluehub.app) for _ in range(3))
        self.ws_client = TestClient(bluehub.app)

    def tearDown(self):
        self.a.close()
        self.b.close()
        self.c.close()
        self.ws_client.close()
        self.engine.dispose()
        self.temp_dir.cleanup()

    def register(self, client, username):
        r = client.post(
            "/api/auth/register",
            json={
                "username": username,
                "pin": "482916",
                "device_name": f"{username} phone",
            },
        )
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()

    def headers(self, client):
        return {"X-CSRF-Token": client.cookies.get("bluehub_csrf", "")}

    def create_room(self, client, name="Kitchen"):
        r = client.post(
            "/api/rooms", json={"room_name": name}, headers=self.headers(client)
        )
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["room"]

    def authorize_second_member(self):
        self.register(self.a, "alice")
        self.register(self.b, "bobby")
        room = self.create_room(self.a)
        invitation = self.a.post(
            f"/api/rooms/{room['id']}/invitations", headers=self.headers(self.a)
        ).json()
        token = invitation["url"].split("#invite=", 1)[1]
        self.assertEqual(
            self.b.post("/api/invitations/preview", json={"token": token}).status_code,
            200,
        )
        self.assertEqual(
            self.b.post(
                "/api/invitations/request",
                json={"token": token},
                headers=self.headers(self.b),
            ).status_code,
            200,
        )
        pending = self.a.get("/api/invitations/pending").json()["invitations"]
        self.assertEqual(len(pending), 1)
        self.assertEqual(
            self.a.post(
                f"/api/invitations/{pending[0]['id']}/approve",
                headers=self.headers(self.a),
            ).status_code,
            200,
        )
        return room

    def connect_as(self, client, room_id):
        cookie = client.cookies.get("bluehub_session", "")
        return self.ws_client.websocket_connect(
            f"/ws/{room_id}", headers={"cookie": f"bluehub_session={cookie}"}
        )

    def test_register_hashes_pin_and_rejects_duplicate_username(self):
        self.register(self.a, "alice")
        with database.SessionLocal() as db:
            user = db.scalar(select(User).where(User.username == "alice"))
            self.assertNotEqual(user.pin_hash, "482916")
            self.assertTrue(verify_pin(user.pin_hash, "482916"))
            self.assertFalse(verify_pin(user.pin_hash, "482915"))
        self.assertEqual(
            self.b.post(
                "/api/auth/register", json={"username": "ALICE", "pin": "482916"}
            ).status_code,
            409,
        )

    def test_login_generic_failure_and_new_device_registration(self):
        first = self.register(self.a, "alice")
        self.a.post("/api/auth/logout", headers=self.headers(self.a))
        self.assertEqual(
            self.a.post(
                "/api/auth/login", json={"username": "alice", "pin": "000000"}
            ).status_code,
            401,
        )
        logged = self.a.post(
            "/api/auth/login",
            json={
                "username": "alice",
                "pin": "482916",
                "device_credential": first["device_credential"],
            },
        )
        self.assertEqual(logged.status_code, 200, logged.text)
        self.assertEqual(self.a.get("/api/me").status_code, 200)
        new = self.b.post(
            "/api/auth/login",
            json={"username": "alice", "pin": "482916", "device_name": "New phone"},
        )
        self.assertEqual(new.status_code, 200)
        self.assertTrue(new.json().get("device_credential"))

    def test_csrf_and_session_expiration(self):
        self.register(self.a, "alice")
        self.assertEqual(
            self.a.post("/api/rooms", json={"room_name": "A"}).status_code, 403
        )
        with database.SessionLocal() as db:
            session = db.scalar(select(Session))
            session.expires_at = utcnow() - timedelta(seconds=10)
            db.commit()
        self.assertEqual(self.a.get("/api/me").status_code, 401)

    def test_room_persists_across_logout_and_login(self):
        self.register(self.a, "alice")
        room = self.create_room(self.a)
        self.a.post("/api/auth/logout", headers=self.headers(self.a))
        self.assertEqual(
            self.a.post(
                "/api/auth/login", json={"username": "alice", "pin": "482916"}
            ).status_code,
            200,
        )
        self.assertEqual(self.a.get("/api/rooms").json()["rooms"][0]["id"], room["id"])

    def test_join_by_room_id_requires_and_completes_owner_approval(self):
        self.register(self.a, "alice")
        self.register(self.b, "bobby")
        room = self.create_room(self.a)
        request_response = self.b.post(
            "/api/rooms/request-access",
            json={"room_id": room["id"].lower()},
            headers=self.headers(self.b),
        )
        self.assertEqual(request_response.status_code, 200, request_response.text)
        self.assertEqual(self.b.get("/api/rooms").json()["rooms"], [])
        pending = self.a.get("/api/invitations/pending").json()["invitations"]
        self.assertEqual(pending[0]["kind"], "room_id")
        approved = self.a.post(
            f"/api/room-join-requests/{pending[0]['id']}/approve",
            headers=self.headers(self.a),
        )
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertEqual(self.b.get("/api/rooms").json()["rooms"][0]["id"], room["id"])

    def test_one_time_five_digit_code_joins_once(self):
        self.register(self.a, "alice")
        self.register(self.b, "bobby")
        self.register(self.c, "carol")
        room = self.create_room(self.a)
        issued = self.a.post(
            f"/api/rooms/{room['id']}/join-codes", headers=self.headers(self.a)
        )
        self.assertEqual(issued.status_code, 201, issued.text)
        code = issued.json()["code"]
        self.assertRegex(code, r"^[0-9]{5}$")
        joined = self.b.post(
            "/api/rooms/join-by-code",
            json={"code": code},
            headers=self.headers(self.b),
        )
        self.assertEqual(joined.status_code, 200, joined.text)
        self.assertEqual(joined.json()["room"]["id"], room["id"])
        self.assertEqual(
            self.c.post(
                "/api/rooms/join-by-code",
                json={"code": code},
                headers=self.headers(self.c),
            ).status_code,
            404,
        )

    def test_invitation_is_approved_by_owner_and_single_use(self):
        self.register(self.a, "alice")
        self.register(self.b, "bobby")
        self.register(self.c, "carol")
        room = self.create_room(self.a)
        invitation = self.a.post(
            f"/api/rooms/{room['id']}/invitations", headers=self.headers(self.a)
        ).json()
        token = invitation["url"].split("#invite=", 1)[1]
        self.assertEqual(
            self.b.post(
                "/api/invitations/request",
                json={"token": token},
                headers=self.headers(self.b),
            ).status_code,
            200,
        )
        pending_id = self.a.get("/api/invitations/pending").json()["invitations"][0][
            "id"
        ]
        self.assertEqual(
            self.c.post(
                f"/api/invitations/{pending_id}/approve", headers=self.headers(self.c)
            ).status_code,
            404,
        )
        self.assertEqual(
            self.a.post(
                f"/api/invitations/{pending_id}/approve", headers=self.headers(self.a)
            ).status_code,
            200,
        )
        self.assertEqual(
            self.b.post(
                "/api/invitations/request",
                json={"token": token},
                headers=self.headers(self.b),
            ).status_code,
            404,
        )
        self.assertEqual(len(self.b.get("/api/rooms").json()["rooms"]), 1)

    def test_database_trigger_rejects_third_active_member(self):
        self.register(self.a, "alice")
        self.register(self.b, "bobby")
        self.register(self.c, "carol")
        room = self.create_room(self.a)
        with database.SessionLocal() as db:
            db.add(RoomMember(room_id=room["id"], user_id=2, role="member"))
            db.commit()
            with self.assertRaises(IntegrityError):
                db.add(RoomMember(room_id=room["id"], user_id=3, role="member"))
                db.commit()
            db.rollback()
            self.assertEqual(
                db.query(RoomMember).filter_by(room_id=room["id"]).count(), 2
            )

    def test_authenticated_websocket_signalling_and_call_log(self):
        room = self.authorize_second_member()
        with self.connect_as(self.a, room["id"]) as owner:
            self.assertEqual(owner.receive_json(), {"type": "peer_waiting"})
            with self.connect_as(self.b, room["id"]) as member:
                self.assertEqual(
                    owner.receive_json(), {"type": "peer_joined", "should_call": False}
                )
                self.assertEqual(
                    member.receive_json(), {"type": "peer_joined", "should_call": True}
                )
                member.send_json({"type": "call_start"})
                self.assertEqual(owner.receive_json(), {"type": "call_started"})
                offer = {
                    "type": "offer",
                    "offer": {
                        "type": "offer",
                        "sdp": "v=0\r\nm=audio 9 UDP/TLS/RTP/SAVPF 111\r\n",
                    },
                }
                member.send_json(offer)
                self.assertEqual(owner.receive_json(), offer)
                member.send_json({"type": "call_end"})
                self.assertEqual(owner.receive_json(), {"type": "call_ended"})
        with database.SessionLocal() as db:
            call = db.scalar(select(Call).where(Call.room_id == room["id"]))
            self.assertEqual(call.call_status, "ended")

    def test_unauthorized_websocket_and_bad_message(self):
        self.register(self.a, "alice")
        self.register(self.b, "bobby")
        room = self.create_room(self.a)
        with self.assertRaises(Exception):
            with self.connect_as(self.b, room["id"]) as ws:
                ws.receive_json()
        with self.connect_as(self.a, room["id"]) as ws:
            self.assertEqual(ws.receive_json()["type"], "peer_waiting")
            ws.send_json({"type": "hello"})
            with self.assertRaises(Exception):
                ws.receive_json()

    def test_video_requires_explicit_request_acceptance(self):
        room = self.authorize_second_member()
        with self.connect_as(self.a, room["id"]) as first:
            first.receive_json()
            with self.connect_as(self.b, room["id"]) as second:
                first.receive_json()
                second.receive_json()
                second.send_json({"type": "video_request"})
                self.assertEqual(first.receive_json(), {"type": "video_request"})
                first.send_json({"type": "video_response", "accepted": False})
                self.assertEqual(
                    second.receive_json(), {"type": "video_response", "accepted": False}
                )

    def test_simultaneous_video_requests_count_as_mutual_consent(self):
        room = self.authorize_second_member()
        with self.connect_as(self.a, room["id"]) as first:
            first.receive_json()
            with self.connect_as(self.b, room["id"]) as second:
                first.receive_json()
                second.receive_json()
                first.send_json({"type": "video_request"})
                self.assertEqual(second.receive_json(), {"type": "video_request"})
                second.send_json({"type": "video_request"})
                accepted = {"type": "video_response", "accepted": True}
                self.assertEqual(first.receive_json(), accepted)
                self.assertEqual(second.receive_json(), accepted)


if __name__ == "__main__":
    unittest.main()
