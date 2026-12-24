import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

from fastapi.testclient import TestClient

import app as bluehub
from security.identity import verification_code


class BlueHubTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        bluehub.DB_PATH = Path(self.temp_dir.name) / "rooms.db"
        bluehub.rate_buckets.clear()
        self.client = TestClient(bluehub.app)
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)
        self.temp_dir.cleanup()

    def create_room(self):
        response = self.client.post("/api/rooms")
        self.assertEqual(response.status_code, 201)
        return response.json()

    @contextmanager
    def connect(self, room, token):
        with self.client.websocket_connect(f"/ws/{room}") as socket:
            socket.send_json({"type": "auth", "token": token})
            yield socket

    def test_room_creation_returns_strong_invitation(self):
        room = self.create_room()
        self.assertRegex(room["room_id"], r"^[A-Z2-9]{10}$")
        self.assertGreaterEqual(len(room["token"]), 40)
        self.assertIn("expires_at", room)
        with bluehub.db_session() as connection:
            saved = connection.execute("SELECT token_hash FROM rooms WHERE room_id = ?", (room["room_id"],)).fetchone()
        self.assertNotEqual(saved["token_hash"], room["token"])

    def test_room_authentication_rejects_invalid_token(self):
        room = self.create_room()
        with self.assertRaises(Exception):
            with self.client.websocket_connect(f"/ws/{room['room_id']}") as socket:
                socket.send_json({"type": "auth", "token": "not-a-valid-token"})
                socket.receive_json()

    def test_expired_room_is_rejected_and_cleaned(self):
        room = self.create_room()
        with bluehub.db_session() as connection:
            connection.execute("UPDATE rooms SET expires_at = 1 WHERE room_id = ?", (room["room_id"],))
        with self.assertRaises(Exception):
            with self.client.websocket_connect(f"/ws/{room['room_id']}") as socket:
                socket.send_json({"type": "auth", "token": room["token"]})
                socket.receive_json()
        with bluehub.db_session() as connection:
            self.assertIsNone(connection.execute("SELECT room_id FROM rooms WHERE room_id = ?", (room["room_id"],)).fetchone())

    def test_room_allows_two_and_rejects_third_connection(self):
        room = self.create_room()
        with self.connect(room["room_id"], room["token"]) as first:
            with self.connect(room["room_id"], room["token"]) as second:
                self.assertEqual(first.receive_json(), {"type": "peer_joined", "should_call": True})
                self.assertEqual(second.receive_json(), {"type": "peer_joined", "should_call": False})
                with self.assertRaises(Exception):
                    with self.client.websocket_connect(f"/ws/{room['room_id']}") as third:
                        third.send_json({"type": "auth", "token": room["token"]})
                        third.receive_json()

    def test_signalling_is_relayed_and_invalid_message_disconnects(self):
        room = self.create_room()
        offer = {"type": "offer", "offer": {"type": "offer", "sdp": "v=0\r\na=fingerprint:sha-256 " + ":".join(["AA"] * 32)}}
        with self.connect(room["room_id"], room["token"]) as first:
            with self.connect(room["room_id"], room["token"]) as second:
                first.receive_json()
                second.receive_json()
                first.send_json(offer)
                self.assertEqual(second.receive_json(), offer)
                first.send_json({"type": "hello"})
                with self.assertRaises(Exception):
                    first.receive_json()

    def test_disconnect_removes_participant_and_empty_room(self):
        room = self.create_room()
        first_context = self.connect(room["room_id"], room["token"])
        second_context = self.connect(room["room_id"], room["token"])
        first = first_context.__enter__()
        second = second_context.__enter__()
        first.receive_json()
        second.receive_json()
        second_context.__exit__(None, None, None)
        self.assertEqual(first.receive_json(), {"type": "peer_left"})
        first_context.__exit__(None, None, None)
        with bluehub.db_session() as connection:
            self.assertIsNone(connection.execute("SELECT room_id FROM rooms WHERE room_id = ?", (room["room_id"],)).fetchone())

    def test_creation_rate_limit_and_security_headers(self):
        response = self.client.post("/api/rooms")
        self.assertEqual(response.headers["x-content-type-options"], "nosniff")
        for _ in range(4):
            self.client.post("/api/rooms")
        self.assertEqual(self.client.post("/api/rooms").status_code, 429)

    def test_fingerprint_code_is_order_independent_and_rejects_missing_sdp(self):
        left = "v=0\r\na=fingerprint:sha-256 " + ":".join(["AA"] * 32)
        right = "v=0\r\na=fingerprint:sha-256 " + ":".join(["BB"] * 32)
        self.assertEqual(verification_code(left, right), verification_code(right, left))
        self.assertRegex(verification_code(left, right), r"^(?:[0-9A-F]{4}-){7}[0-9A-F]{4}$")
        with self.assertRaises(ValueError):
            verification_code("", right)


if __name__ == "__main__":
    unittest.main()
