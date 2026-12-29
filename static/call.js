"use strict";
const $ = (id) => document.getElementById(id);
const state = {
  mode: "login",
  user: null,
  inviteToken: null,
  rooms: [],
  currentRoom: null,
  socket: null,
  peer: null,
  localStream: null,
  remoteStream: null,
  shouldCall: false,
  polite: false,
  makingOffer: false,
  ignoreOffer: false,
  pendingCandidates: [],
  muted: false,
  pttMode: false,
  pttHeld: false,
  timer: 0,
  timerHandle: null,
  reconnects: 0,
  reconnectHandle: null,
  videoAllowed: false,
  cameraFacing: "user",
};
function status(text, mood = "") {
  $("status").textContent = text;
  $("statusDot").className = `status-dot ${mood}`;
}
function globalStatus(text) {
  $("globalStatus").textContent = text;
}
function csrf() {
  return (
    document.cookie
      .split(";")
      .map((x) => x.trim())
      .find((x) => x.startsWith("bluehub_csrf="))
      ?.slice(13) || ""
  );
}
async function api(path, options = {}) {
  const h = new Headers(options.headers || {});
  h.set("Accept", "application/json");
  if (options.body) h.set("Content-Type", "application/json");
  if (!["GET", "HEAD"].includes((options.method || "GET").toUpperCase()))
    h.set("X-CSRF-Token", csrf());
  const r = await fetch(path, {
    ...options,
    headers: h,
    credentials: "same-origin",
  });
  const b = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(b.detail || `Request failed (${r.status})`);
  return b;
}
function show(name) {
  $("authPanel").hidden = name !== "auth";
  $("dashboard").hidden = name !== "dashboard";
  $("callPanel").hidden = name !== "call";
}
function setMode(mode) {
  state.mode = mode;
  $("loginTab").classList.toggle("active", mode === "login");
  $("registerTab").classList.toggle("active", mode === "register");
  $("deviceNameField").hidden = mode !== "register";
  $("authSubmit").textContent =
    mode === "register" ? "Create account" : "Sign in";
  $("pin").autocomplete =
    mode === "register" ? "new-password" : "current-password";
}
function saveDevice(value) {
  if (value) localStorage.setItem("bluehub_device_credential", value);
}
async function authenticate(e) {
  e.preventDefault();
  globalStatus("");
  const p = {
    username: $("username").value,
    pin: $("pin").value,
    device_name: $("deviceName").value || "This browser",
    device_credential: localStorage.getItem("bluehub_device_credential"),
  };
  try {
    const d = await api(
      state.mode === "register" ? "/api/auth/register" : "/api/auth/login",
      { method: "POST", body: JSON.stringify(p) },
    );
    saveDevice(d.device_credential);
    await loadDashboard(d.user);
  } catch (x) {
    globalStatus(x.message);
  }
}
async function loadDashboard(user) {
  state.user = user || (await api("/api/me")).user;
  $("welcomeName").textContent = state.user.username;
  show("dashboard");
  await Promise.all([loadRooms(), loadPending(), loadDevices()]);
  await processInvitation();
}
function button(text, cls, fn) {
  const b = document.createElement("button");
  b.type = "button";
  b.className = cls;
  b.textContent = text;
  b.onclick = fn;
  return b;
}
async function loadRooms() {
  const d = await api("/api/rooms");
  state.rooms = d.rooms;
  const list = $("roomList");
  list.replaceChildren();
  $("emptyRooms").hidden = !!d.rooms.length;
  for (const r of d.rooms) {
    const card = document.createElement("article");
    card.className = "room-item";
    const info = document.createElement("div"),
      title = document.createElement("h4"),
      meta = document.createElement("p"),
      members = document.createElement("p");
    title.textContent = r.name;
    meta.textContent = `ID ${r.id} · ${r.online_count}/2 online`;
    members.textContent = r.members
      .map((m) => `${m.username} · ${m.online ? "online" : "offline"}`)
      .join(" and ");
    info.append(title, meta, members);
    const actions = document.createElement("div");
    actions.className = "room-actions";
    actions.append(button("Open", "button button-primary", () => openRoom(r)));
    if (r.owner && r.members.length < 2)
      actions.append(
        button("Invite", "button button-secondary", () => inviteMember(r)),
      );
    if (r.owner && r.members.length < 2)
      actions.append(
        button("Create one-time code", "button button-secondary", () => createRoomCode(r)),
      );
    if (r.owner)
      for (const m of r.members.filter((x) => x.role !== "owner"))
        actions.append(
          button(`Remove ${m.username}`, "text-button", async () => {
            try {
              await api(`/api/rooms/${r.id}/members/${m.id}`, {
                method: "DELETE",
              });
              await loadRooms();
            } catch (x) {
              globalStatus(x.message);
            }
          }),
        );
    if (r.owner)
      actions.append(
        button("Delete", "button button-danger", () => deleteRoom(r)),
      );
    const codeOutput = document.createElement("p");
    codeOutput.id = `join-code-${r.id}`;
    codeOutput.className = "microcopy room-code-output";
    codeOutput.hidden = true;
    card.append(info, actions, codeOutput);
    list.append(card);
  }
}
async function createRoomCode(room) {
  try {
    const result = await api(`/api/rooms/${room.id}/join-codes`, { method: "POST" });
    const output = document.getElementById(`join-code-${room.id}`);
    output.textContent = `Code: ${result.code} | expires in 10 minutes | one use`;
    output.hidden = false;
    await navigator.clipboard.writeText(result.code).catch(() => {});
    globalStatus("One-time room code created and copied.");
  } catch (error) {
    globalStatus(error.message);
  }
}
async function joinWithCode(event) {
  event.preventDefault();
  try {
    const result = await api("/api/rooms/join-by-code", {
      method: "POST",
      body: JSON.stringify({ code: $("joinCode").value }),
    });
    $("joinCode").value = "";
    await loadDashboard(state.user);
    globalStatus(`Joined ${result.room.name}.`);
  } catch (error) {
    globalStatus(error.message);
  }
}
async function loadPending() {
  const d = await api("/api/invitations/pending"),
    list = $("pendingList");
  list.replaceChildren();
  $("emptyPending").hidden = !!d.invitations.length;
  for (const i of d.invitations) {
    const c = document.createElement("article");
    c.className = "room-item";
    const p = document.createElement("p");
    p.textContent = `${i.username} requested access to ${i.room_name}`;
    const approvePath =
      i.kind === "room_id"
        ? `/api/room-join-requests/${i.id}/approve`
        : `/api/invitations/${i.id}/approve`;
    const rejectPath =
      i.kind === "room_id"
        ? `/api/room-join-requests/${i.id}/reject`
        : `/api/invitations/${i.id}/reject`;
    c.append(
      p,
      button("Approve", "button button-primary", async () => {
        try {
          await api(approvePath, { method: "POST" });
          await loadDashboard(state.user);
        } catch (x) {
          globalStatus(x.message);
        }
      }),
      button("Reject", "button button-secondary", async () => {
        try {
          await api(rejectPath, { method: "POST" });
          await loadPending();
        } catch (x) {
          globalStatus(x.message);
        }
      }),
    );
    list.append(c);
  }
}
async function requestRoomById(event) {
  event.preventDefault();
  try {
    const result = await api("/api/rooms/request-access", {
      method: "POST",
      body: JSON.stringify({ room_id: $("joinRoomId").value }),
    });
    globalStatus(`Access requested for ${result.room_name}. The owner must approve it.`);
    $("joinRoomId").value = "";
  } catch (error) {
    globalStatus(error.message);
  }
}
async function loadDevices() {
  const d = await api("/api/devices"),
    list = $("deviceList");
  list.replaceChildren();
  for (const x of d.devices) {
    const row = document.createElement("div");
    row.className = "device-row";
    const s = document.createElement("span");
    s.textContent = `${x.name}${x.current ? " · this device" : ""}${x.revoked ? " · revoked" : ""}`;
    row.append(s);
    if (!x.revoked && !x.current)
      row.append(
        button("Revoke", "text-button", async () => {
          try {
            await api(`/api/devices/${x.id}`, { method: "DELETE" });
            await loadDevices();
          } catch (e) {
            globalStatus(e.message);
          }
        }),
      );
    list.append(row);
  }
}
async function createRoom() {
  try {
    await api("/api/rooms", {
      method: "POST",
      body: JSON.stringify({ room_name: $("roomName").value }),
    });
    await loadRooms();
  } catch (e) {
    globalStatus(e.message);
  }
}
async function inviteMember(r) {
  try {
    const x = await api(`/api/rooms/${r.id}/invitations`, { method: "POST" });
    await navigator.clipboard.writeText(x.url).catch(() => {});
    globalStatus(
      `Invitation copied. Expires ${new Date(x.expires_at).toLocaleString()}.`,
    );
  } catch (e) {
    globalStatus(e.message);
  }
}
async function deleteRoom(r) {
  try {
    await api(`/api/rooms/${r.id}`, { method: "DELETE" });
    await loadRooms();
    globalStatus("Room deleted.");
  } catch (e) {
    globalStatus(e.message);
  }
}
async function processInvitation() {
  if (!state.inviteToken) return;
  try {
    const d = await api("/api/invitations/preview", {
      method: "POST",
      body: JSON.stringify({ token: state.inviteToken }),
    });
    if (d.status === "member") {
      const r = state.rooms.find((x) => x.id === d.room_id);
      if (r) return openRoom(r);
    }
    $("inviteBanner").hidden = false;
    $("inviteMessage").textContent =
      `Invitation to ${d.room_name}. Request access from the owner.`;
    $("requestInviteBtn").disabled = d.status === "pending";
  } catch (e) {
    globalStatus(e.message);
  }
}
async function requestInvite() {
  try {
    await api("/api/invitations/request", {
      method: "POST",
      body: JSON.stringify({ token: state.inviteToken }),
    });
    $("inviteMessage").textContent =
      "Request sent. The room owner must approve it.";
    $("requestInviteBtn").disabled = true;
  } catch (e) {
    globalStatus(e.message);
  }
}
function openRoom(r) {
  state.currentRoom = r;
  $("callRoomName").textContent = r.name;
  $("callRoomId").textContent = `Room ID · ${r.id}`;
  show("call");
  connectRoom();
}
function fingerprints(s) {
  const v = [
    ...new Set(
      [...s.matchAll(/^a=fingerprint:(sha-256)\s+([0-9A-F:]+)\s*$/gim)].map(
        (m) =>
          `${m[1].toLowerCase()}:${m[2].replaceAll(":", "").toUpperCase()}`,
      ),
    ),
  ].sort();
  if (!v.length) throw Error("Fingerprint unavailable");
  return v;
}
async function updateSafety() {
  if (!state.peer?.localDescription?.sdp || !state.peer?.remoteDescription?.sdp)
    return;
  try {
    const a = [
        ...fingerprints(state.peer.localDescription.sdp),
        ...fingerprints(state.peer.remoteDescription.sdp),
      ].sort(),
      h = await crypto.subtle.digest(
        "SHA-256",
        new TextEncoder().encode(`BlueHub-Safety-Code-v1|${a.join("|")}`),
      );
    $("verificationCode").textContent = [...new Uint8Array(h)]
      .slice(0, 16)
      .map((x) => x.toString(16).padStart(2, "0"))
      .join("")
      .toUpperCase()
      .match(/.{4}/g)
      .join("-");
    $("securityPanel").hidden = false;
    $("confirmBtn").disabled = false;
    $("verificationStatus").textContent = "Not confirmed";
  } catch (_) {
    $("verificationCode").textContent = "Unavailable";
  }
}
function send(m) {
  if (state.socket?.readyState === WebSocket.OPEN)
    state.socket.send(JSON.stringify(m));
}
function createPeer() {
  if (state.peer) return state.peer;
  const p = new RTCPeerConnection(
    window.rtcConfig || {
      iceServers: [{ urls: "stun:stun.l.google.com:19302" }],
    },
  );
  state.peer = p;
  p.onicecandidate = (e) =>
    send({ type: "candidate", candidate: e.candidate?.toJSON() ?? null });
  p.ontrack = (e) => {
    state.remoteStream ||= new MediaStream();
    if (!state.remoteStream.getTracks().some((t) => t.id === e.track.id))
      state.remoteStream.addTrack(e.track);
    $("remoteAudio").srcObject = state.remoteStream;
    $("remoteVideo").srcObject = state.remoteStream;
    $("remoteVideo").classList.toggle("visible", e.track.kind === "video");
  };
  p.onconnectionstatechange = () => {
    if (p.connectionState === "connected") {
      startTimer();
      status("Call connected.", "live");
    } else if (p.connectionState === "disconnected")
      status("Connection interrupted. Waiting for network…", "wait");
    else if (p.connectionState === "failed") {
      status("Trying to recover the call…", "error");
      try {
        p.restartIce();
      } catch (_) {}
    }
  };
  p.onnegotiationneeded = async () => {
    if (!state.shouldCall && !p.remoteDescription) return;
    try {
      state.makingOffer = true;
      await p.setLocalDescription();
      send({
        type: p.localDescription.type,
        [p.localDescription.type]: p.localDescription,
      });
      await updateSafety();
    } catch (e) {
      status(`Negotiation failed: ${e.message}`, "error");
    } finally {
      state.makingOffer = false;
    }
  };
  return p;
}
async function microphone() {
  const s = await navigator.mediaDevices.getUserMedia({
    audio: {
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true,
    },
    video: false,
  });
  state.localStream ||= new MediaStream();
  for (const t of s.getAudioTracks()) {
    state.localStream.addTrack(t);
    if (!state.peer.getSenders().some((x) => x.track?.kind === "audio"))
      state.peer.addTrack(t, state.localStream);
  }
  return state.localStream;
}
async function startCall() {
  if (state.peer || !state.shouldCall) return;
  $("callBtn").disabled = true;
  status("Requesting microphone access…", "wait");
  try {
    createPeer();
    await microphone();
    $("muteBtn").disabled =
      $("pttModeBtn").disabled =
      $("endBtn").disabled =
      $("videoBtn").disabled =
        false;
    send({ type: "call_start" });
  } catch (e) {
    cleanup(false);
    status(e.message, "error");
  }
}
async function handleMessage(m) {
  if (m.type === "peer_waiting") {
    status("Waiting for the other member…", "wait");
    return;
  }
  if (m.type === "peer_joined") {
    state.shouldCall = m.should_call === true;
    state.polite = !state.shouldCall;
    $("callBtn").disabled = !state.shouldCall;
    status(
      state.shouldCall
        ? "The other member is here. Start a voice call when ready."
        : "Connected. Waiting for the call to start…",
      "live",
    );
    return;
  }
  if (m.type === "call_started") {
    status("Incoming voice call. Connecting…", "wait");
    return;
  }
  if (m.type === "offer") {
    const p = createPeer();
    await microphone();
    $("muteBtn").disabled =
      $("pttModeBtn").disabled =
      $("endBtn").disabled =
      $("videoBtn").disabled =
        false;
    const collision = state.makingOffer || p.signalingState !== "stable";
    state.ignoreOffer = !state.polite && collision;
    if (state.ignoreOffer) return;
    await p.setRemoteDescription(m.offer);
    await flushCandidates();
    await p.setLocalDescription();
    send({ type: "answer", answer: p.localDescription });
    await updateSafety();
    return;
  }
  if (
    m.type === "answer" &&
    state.peer?.signalingState === "have-local-offer"
  ) {
    await state.peer.setRemoteDescription(m.answer);
    await flushCandidates();
    await updateSafety();
    return;
  }
  if (m.type === "candidate") {
    if (m.candidate) {
      if (!state.peer?.remoteDescription)
        state.pendingCandidates.push(m.candidate);
      else
        try {
          await state.peer.addIceCandidate(m.candidate);
        } catch (_) {}
    }
    return;
  }
  if (m.type === "video_request") {
    $("videoRequest").hidden = false;
    return;
  }
  if (m.type === "video_response") {
    if (m.accepted) {
      state.videoAllowed = true;
      await addCamera();
      status("Video accepted.", "live");
    } else status("Video declined. Voice continues.", "live");
    return;
  }
  if (m.type === "video_camera_off") {
    $("remoteVideo").classList.remove("visible");
    return;
  }
  if (m.type === "peer_left" || m.type === "call_ended") {
    cleanup(false);
    status("Other member left. Room remains available.", "wait");
  }
}
async function flushCandidates() {
  const q = state.pendingCandidates.splice(0);
  for (const c of q)
    try {
      await state.peer.addIceCandidate(c);
    } catch (_) {}
}
async function connectRoom() {
  try {
    const c = await api("/api/config");
    window.rtcConfig = { iceServers: c.ice_servers };
  } catch (_) {}
  const ws = new WebSocket(
    `${location.protocol === "https:" ? "wss:" : "ws:"}//${location.host}/ws/${encodeURIComponent(state.currentRoom.id)}`,
  );
  state.socket = ws;
  ws.onmessage = (e) => {
    try {
      Promise.resolve(handleMessage(JSON.parse(e.data))).catch((x) =>
        status(`Call error: ${x.message}`, "error"),
      );
    } catch (_) {
      status("Invalid server response.", "error");
    }
  };
  ws.onclose = (e) => {
    if (state.socket !== ws) return;
    state.shouldCall = false;
    cleanup(false);
    $("callBtn").disabled = true;
    if (e.code === 1008)
      status("Room access unavailable. Check membership.", "error");
    else if (state.reconnects < 8) {
      const d = Math.min(1000 * 2 ** state.reconnects++, 15000);
      status(`Reconnecting in ${Math.ceil(d / 1000)}s…`, "wait");
      state.reconnectHandle = setTimeout(connectRoom, d);
    } else status("Could not reconnect. Reopen the room.", "error");
  };
  ws.onerror = () => status("Connection interrupted…", "wait");
}
function startTimer() {
  if (state.timerHandle) return;
  state.timer = Date.now();
  $("duration").hidden = false;
  state.timerHandle = setInterval(() => {
    const n = Math.floor((Date.now() - state.timer) / 1000);
    $("duration").textContent =
      `${String(Math.floor(n / 60)).padStart(2, "0")}:${String(n % 60).padStart(2, "0")}`;
  }, 1000);
}
function cleanup(sendEnd = true) {
  if (sendEnd) send({ type: "call_end" });
  if (state.peer) {
    state.peer.ontrack =
      state.peer.onicecandidate =
      state.peer.onnegotiationneeded =
        null;
    state.peer.close();
  }
  state.peer = null;
  state.localStream?.getTracks().forEach((x) => x.stop());
  state.localStream = state.remoteStream = null;
  $("localVideo").srcObject =
    $("remoteVideo").srcObject =
    $("remoteAudio").srcObject =
      null;
  $("localVideo").classList.remove("visible");
  $("remoteVideo").classList.remove("visible");
  state.pendingCandidates = [];
  state.videoAllowed = state.muted = false;
  state.pttMode = state.pttHeld = false;
  if (state.timerHandle) clearInterval(state.timerHandle);
  state.timerHandle = null;
  $("duration").hidden = true;
  $("muteBtn").disabled = $("pttModeBtn").disabled = $("pttBtn").disabled = true;
  $("endBtn").disabled = $("videoBtn").disabled = true;
  $("muteBtn").textContent = "Mute microphone";
  $("muteBtn").hidden = false;
  $("pttModeBtn").textContent = "Turn on walkie-talkie";
  $("pttBtn").hidden = true;
  $("pttBtn").classList.remove("ptt-active");
  $("videoBtn").textContent = "Request video";
  $("cameraSwitchBtn").hidden = true;
  $("videoRequest").hidden = true;
  $("callBtn").disabled = !state.shouldCall;
  $("securityPanel").hidden = true;
}
async function addCamera() {
  try {
    const s = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: state.cameraFacing },
        audio: false,
      }),
      t = s.getVideoTracks()[0];
    state.localStream ||= new MediaStream();
    const oldTrack = state.localStream.getVideoTracks()[0];
    if (oldTrack) {
      state.localStream.removeTrack(oldTrack);
      oldTrack.stop();
    }
    state.localStream.addTrack(t);
    const videoTransceiver = state.peer
      .getTransceivers()
      .find((item) => item.receiver.track.kind === "video");
    const sender = videoTransceiver?.sender;
    if (sender) await sender.replaceTrack(t);
    else state.peer.addTrack(t, state.localStream);
    $("localVideo").srcObject = state.localStream;
    $("localVideo").classList.add("visible");
    $("videoBtn").textContent = "Turn camera off";
    $("cameraSwitchBtn").hidden = false;
  } catch (e) {
    status(
      e.name === "NotAllowedError"
        ? "Camera permission denied. Voice remains active."
        : `Camera unavailable: ${e.message}`,
      "wait",
    );
  }
}
async function videoAction() {
  if (!state.videoAllowed) {
    send({ type: "video_request" });
    status("Video request sent. Voice continues.", "wait");
    return;
  }
  const videoTrack = state.localStream?.getVideoTracks()[0];
  if (!videoTrack) {
    await addCamera();
    return;
  }
  state.localStream?.getVideoTracks().forEach((t) => t.stop());
  for (const s of state.peer?.getSenders() || [])
    if (s.track?.kind === "video") await s.replaceTrack(null);
  $("localVideo").srcObject = null;
  $("localVideo").classList.remove("visible");
  $("videoBtn").textContent = "Turn camera on";
  $("cameraSwitchBtn").hidden = true;
  send({ type: "video_camera_off" });
}
async function switchCamera() {
  state.cameraFacing = state.cameraFacing === "user" ? "environment" : "user";
  await addCamera();
}
async function videoResponse(accepted) {
  $("videoRequest").hidden = true;
  send({ type: "video_response", accepted });
  if (accepted) {
    state.videoAllowed = true;
    await addCamera();
  }
}
$("loginTab").onclick = () => setMode("login");
$("registerTab").onclick = () => setMode("register");
$("authForm").onsubmit = authenticate;
$("createRoomBtn").onclick = createRoom;
$("joinRoomForm").onsubmit = requestRoomById;
$("joinCodeForm").onsubmit = joinWithCode;
$("refreshBtn").onclick = () =>
  loadDashboard(state.user).catch((e) => globalStatus(e.message));
$("requestInviteBtn").onclick = requestInvite;
$("logoutBtn").onclick = async () => {
  try {
    await api("/api/auth/logout", { method: "POST" });
  } catch (_) {}
  localStorage.removeItem("bluehub_device_credential");
  state.user = null;
  show("auth");
};
$("callBtn").onclick = startCall;
$("muteBtn").onclick = () => {
  state.muted = !state.muted;
  applyMicrophoneState();
  $("muteBtn").textContent = state.muted
    ? "Unmute microphone"
    : "Mute microphone";
};
function applyMicrophoneState() {
  const enabled = state.pttMode ? state.pttHeld : !state.muted;
  state.localStream?.getAudioTracks().forEach((track) => {
    track.enabled = enabled;
  });
}
function setWalkieTalkieMode(enabled) {
  state.pttMode = enabled;
  state.pttHeld = false;
  $("pttModeBtn").textContent = enabled
    ? "Turn off walkie-talkie"
    : "Turn on walkie-talkie";
  $("pttBtn").hidden = !enabled;
  $("muteBtn").hidden = enabled;
  $("pttBtn").classList.remove("ptt-active");
  applyMicrophoneState();
  status(
    enabled
      ? "Walkie-talkie on. Hold Push to talk to speak."
      : "Walkie-talkie off. Microphone is live.",
    enabled ? "wait" : "live",
  );
}
function setTalking(held) {
  if (!state.pttMode || $("pttBtn").disabled) return;
  state.pttHeld = held;
  $("pttBtn").classList.toggle("ptt-active", held);
  $("pttBtn").textContent = held ? "Talking — release to mute" : "Hold to talk";
  applyMicrophoneState();
}
$("pttModeBtn").onclick = () => setWalkieTalkieMode(!state.pttMode);
$("pttBtn").addEventListener("pointerdown", (event) => {
  event.preventDefault();
  $("pttBtn").setPointerCapture(event.pointerId);
  setTalking(true);
});
for (const eventName of ["pointerup", "pointercancel", "lostpointercapture"]) {
  $("pttBtn").addEventListener(eventName, () => setTalking(false));
}
$("pttBtn").addEventListener("keydown", (event) => {
  if (event.code === "Space" || event.code === "Enter") {
    event.preventDefault();
    setTalking(true);
  }
});
$("pttBtn").addEventListener("keyup", (event) => {
  if (event.code === "Space" || event.code === "Enter") {
    event.preventDefault();
    setTalking(false);
  }
});
$("pttBtn").addEventListener("contextmenu", (event) => event.preventDefault());
$("videoBtn").onclick = videoAction;
$("cameraSwitchBtn").onclick = switchCamera;
$("acceptVideoBtn").onclick = () => videoResponse(true);
$("declineVideoBtn").onclick = () => videoResponse(false);
$("endBtn").onclick = () => {
  cleanup(true);
  status("Call ended. Your room is still open.");
};
$("backBtn").onclick = () => {
  cleanup(true);
  state.socket?.close();
  state.socket = null;
  clearTimeout(state.reconnectHandle);
  show("dashboard");
  loadDashboard(state.user).catch((e) => globalStatus(e.message));
};
$("confirmBtn").onclick = () => {
  $("verificationStatus").textContent =
    "You confirmed the codes match on your screen.";
  $("confirmBtn").disabled = true;
};
const hash = new URLSearchParams(location.hash.slice(1));
state.inviteToken = hash.get("invite");
if (state.inviteToken) history.replaceState(null, "", location.pathname);
setMode("login");
api("/api/me")
  .then((d) => loadDashboard(d.user))
  .catch(() => show("auth"));
