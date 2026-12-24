"use strict";

const byId = id => document.getElementById(id);
const createBtn = byId("createBtn");
const callBtn = byId("callBtn");
const muteBtn = byId("muteBtn");
const endBtn = byId("endBtn");
const copyBtn = byId("copyBtn");
const shareBtn = byId("shareBtn");
const confirmBtn = byId("confirmBtn");
const statusText = byId("status");
const statusDot = byId("statusDot");
const inviteLink = byId("inviteLink");
const remoteAudio = byId("remoteAudio");
const securityPanel = byId("securityPanel");
const verificationCode = byId("verificationCode");
const verificationStatus = byId("verificationStatus");
const durationText = byId("duration");

let roomId = null;
let token = null;
let socket = null;
let peer = null;
let localStream = null;
let peerReady = false;
let shouldCall = false;
let polite = false;
let makingOffer = false;
let ignoreOffer = false;
let muted = false;
let pendingCandidates = [];
let callStartedAt = 0;
let durationTimer = null;
let localConfirmed = false;
let verificationGeneration = 0;
let currentVerificationCode = "";
let rtcConfiguration = { iceServers: [{ urls: "stun:stun.l.google.com:19302" }] };
let reconnectAttempts = 0;
let reconnectTimer = null;

function setStatus(message, mood = "") {
    statusText.textContent = message;
    statusDot.className = `status-dot ${mood}`;
}

function getFingerprints(sdp) {
    if (typeof sdp !== "string" || !sdp) throw new Error("The negotiated SDP is not ready yet.");
    const matches = [...sdp.matchAll(/^a=fingerprint:(sha-256)\s+([0-9A-F:]+)\s*$/gim)];
    const values = [...new Set(matches.map(match => {
        const hex = match[2].replace(/:/g, "").toUpperCase();
        if (!/^(?:[0-9A-F]{2}){32}$/.test(hex)) throw new Error("A DTLS fingerprint has an unexpected format.");
        return `${match[1].toLowerCase()}:${hex}`;
    }))].sort();
    if (!values.length) throw new Error("No SHA-256 DTLS fingerprint was found.");
    return values;
}

function resetVerification() {
    verificationGeneration++;
    currentVerificationCode = "";
    localConfirmed = false;
    securityPanel.hidden = true;
    verificationCode.textContent = "Waiting for connection…";
    verificationStatus.textContent = "Not verified. Compare the codes before confirming.";
    verificationStatus.classList.remove("confirmed");
    confirmBtn.disabled = true;
    confirmBtn.textContent = "I confirmed the codes match";
}

async function updateVerification() {
    if (!peer?.localDescription?.sdp || !peer?.remoteDescription?.sdp) return;
    const generation = ++verificationGeneration;
    localConfirmed = false;
    currentVerificationCode = "";
    verificationStatus.classList.remove("confirmed");
    verificationStatus.textContent = "Not verified. Compare the codes before confirming.";
    confirmBtn.disabled = true;
    confirmBtn.textContent = "I confirmed the codes match";
    securityPanel.hidden = false;
    try {
        const all = [...getFingerprints(peer.localDescription.sdp), ...getFingerprints(peer.remoteDescription.sdp)].sort();
        const bytes = new TextEncoder().encode(`BlueHub-Safety-Code-v1|${all.join("|")}`);
        const digest = await crypto.subtle.digest("SHA-256", bytes);
        if (generation !== verificationGeneration) return;
        currentVerificationCode = [...new Uint8Array(digest)].slice(0, 16).map(byte => byte.toString(16).padStart(2, "0")).join("").toUpperCase().match(/.{1,4}/g).join("-");
        verificationCode.textContent = currentVerificationCode;
        confirmBtn.disabled = false;
    } catch (error) {
        if (generation !== verificationGeneration) return;
        verificationCode.textContent = "Unavailable";
        verificationStatus.textContent = error.message;
        confirmBtn.disabled = true;
    }
}

function sendSignal(message) {
    if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(message));
}

async function getMicrophone() {
    if (localStream?.getAudioTracks().some(track => track.readyState === "live")) return localStream;
    if (!navigator.mediaDevices?.getUserMedia) throw new Error("Microphone access needs a secure HTTPS connection and a supported browser.");
    localStream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
        video: false
    });
    return localStream;
}

function addLocalTracks(connection, stream) {
    const existingTrackIds = new Set(connection.getSenders().map(sender => sender.track?.id).filter(Boolean));
    for (const track of stream.getAudioTracks()) {
        if (!existingTrackIds.has(track.id)) connection.addTrack(track, stream);
    }
}

function startDuration() {
    if (callStartedAt) return;
    callStartedAt = Date.now();
    durationText.hidden = false;
    const refresh = () => {
        const elapsed = Math.floor((Date.now() - callStartedAt) / 1000);
        durationText.textContent = `${String(Math.floor(elapsed / 60)).padStart(2, "0")}:${String(elapsed % 60).padStart(2, "0")}`;
    };
    refresh();
    durationTimer = setInterval(refresh, 1000);
}

function createPeer() {
    if (peer) return peer;
    peer = new RTCPeerConnection(rtcConfiguration);
    peer.onicecandidate = event => sendSignal({ type: "candidate", candidate: event.candidate?.toJSON() ?? null });
    peer.ontrack = event => {
        const stream = event.streams?.[0] || new MediaStream([event.track]);
        remoteAudio.srcObject = stream;
        remoteAudio.play().catch(() => setStatus("Tap the page once to allow call audio.", "wait"));
    };
    peer.onconnectionstatechange = () => {
        if (!peer) return;
        if (peer.connectionState === "connected") {
            startDuration();
            setStatus("Voice call connected.", "live");
        } else if (peer.connectionState === "failed") {
            setStatus("The network could not connect. Trying to recover…", "error");
            try { peer.restartIce(); } catch (_) { /* Browser may not support ICE restart. */ }
        } else if (peer.connectionState === "disconnected") {
            setStatus("Call connection interrupted. Waiting for the network…", "wait");
            window.setTimeout(() => {
                if (peer?.connectionState === "disconnected") {
                    try { peer.restartIce(); } catch (_) { /* Best effort on mobile browsers. */ }
                }
            }, 2500);
        }
    };
    peer.onnegotiationneeded = async () => {
        // The invited peer waits for the room creator's first offer. Track
        // attachment on that side must not accidentally create a competing one.
        if (!shouldCall && !peer.remoteDescription) return;
        try {
            makingOffer = true;
            await peer.setLocalDescription();
            sendSignal({ type: peer.localDescription.type, [peer.localDescription.type]: peer.localDescription });
            await updateVerification();
        } catch (error) {
            setStatus(`Could not start negotiation: ${error.message}`, "error");
        } finally {
            makingOffer = false;
        }
    };
    return peer;
}

async function ensureCallReady() {
    const stream = await getMicrophone();
    const connection = createPeer();
    addLocalTracks(connection, stream);
    muteBtn.disabled = false;
    endBtn.disabled = false;
    return connection;
}

async function startCall() {
    if (!peerReady || peer) return;
    callBtn.disabled = true;
    setStatus("Requesting microphone access…", "wait");
    try {
        await ensureCallReady();
        setStatus("Calling the other participant…", "wait");
    } catch (error) {
        setStatus(error.name === "NotAllowedError" ? "Microphone permission was blocked. Allow it in your browser settings, then try again." : `Could not access the microphone: ${error.message}`, "error");
        callBtn.disabled = !peerReady;
        cleanupCall(false);
    }
}

async function handleOffer(message) {
    if (peer && !polite && (makingOffer || peer.signalingState !== "stable")) {
        ignoreOffer = true;
        return;
    }
    try {
        setStatus("Incoming call. Allow microphone access to join.", "wait");
        const connection = await ensureCallReady();
        const collision = makingOffer || connection.signalingState !== "stable";
        ignoreOffer = !polite && collision;
        if (ignoreOffer) return;
        await connection.setRemoteDescription(message.offer);
        await flushCandidates(connection);
        await connection.setLocalDescription();
        sendSignal({ type: "answer", answer: connection.localDescription });
        await updateVerification();
        setStatus("Connecting your voice call…", "wait");
    } catch (error) {
        setStatus(error.name === "NotAllowedError" ? "Microphone permission is needed to join the call." : `Call setup failed: ${error.message}`, "error");
    }
}

async function handleAnswer(message) {
    if (!peer || peer.signalingState !== "have-local-offer") return;
    await peer.setRemoteDescription(message.answer);
    await flushCandidates(peer);
    await updateVerification();
    setStatus("Connecting your voice call…", "wait");
}

async function flushCandidates(connection) {
    const candidates = pendingCandidates;
    pendingCandidates = [];
    for (const candidate of candidates) await connection.addIceCandidate(candidate);
}

async function handleCandidate(message) {
    if (!message.candidate) return;
    if (!peer?.remoteDescription) {
        pendingCandidates.push(message.candidate);
        return;
    }
    try { await peer.addIceCandidate(message.candidate); }
    catch (error) { if (!ignoreOffer) console.warn("ICE candidate could not be added.", error); }
}

async function connectRoom() {
    try {
        const configResponse = await fetch("/api/config", { headers: { "Accept": "application/json" } });
        if (configResponse.ok) {
            const config = await configResponse.json();
            if (Array.isArray(config.ice_servers) && config.ice_servers.length) rtcConfiguration = { iceServers: config.ice_servers };
        }
    } catch (_) {
        // The public STUN fallback still permits common network paths.
    }
    const roomSocket = new WebSocket(`${location.protocol === "https:" ? "wss:" : "ws:"}//${location.host}/ws/${encodeURIComponent(roomId)}`);
    socket = roomSocket;
    roomSocket.onopen = () => {
        reconnectAttempts = 0;
        roomSocket.send(JSON.stringify({ type: "auth", token }));
    };
    roomSocket.onmessage = async event => {
        let message;
        try { message = JSON.parse(event.data); }
        catch (_) { setStatus("The server sent an unreadable message.", "error"); return; }
        try {
            if (message.type === "peer_joined") {
                peerReady = true;
                // The room creator starts the first negotiation; the joining
                // browser is the polite peer and can recover from collisions.
                shouldCall = message.should_call === true;
                polite = !shouldCall;
                callBtn.disabled = !shouldCall || Boolean(peer);
                setStatus(shouldCall ? "Someone joined. Start your voice call when ready." : "You’re connected to the room. Waiting for the call to start…", "live");
            } else if (message.type === "offer") {
                await handleOffer(message);
            } else if (message.type === "answer") {
                await handleAnswer(message);
            } else if (message.type === "candidate") {
                await handleCandidate(message);
            } else if (message.type === "peer_left") {
                peerReady = false;
                cleanupCall(false);
                setStatus("The other participant left. The room is ready for them to reconnect.", "wait");
            }
        } catch (error) {
            setStatus(`Connection error: ${error.message}`, "error");
        }
    };
    roomSocket.onclose = event => {
        peerReady = false;
        callBtn.disabled = true;
        if (event.code === 1008) {
            setStatus("This invitation is invalid, expired, or already full.", "error");
        } else if (reconnectAttempts < 5) {
            const delay = Math.min(1000 * (2 ** reconnectAttempts), 16000);
            reconnectAttempts++;
            setStatus(`Connection interrupted. Reconnecting in ${Math.ceil(delay / 1000)} seconds…`, "wait");
            clearTimeout(reconnectTimer);
            reconnectTimer = setTimeout(() => connectRoom(), delay);
        } else {
            setStatus("Could not reconnect to BlueHub. Reopen the invitation to try again.", "error");
        }
    };
    roomSocket.onerror = () => setStatus("Could not reach BlueHub. Checking the connection…", "wait");
}

function cleanupCall(keepStatus = true) {
    if (peer) {
        peer.ontrack = null;
        peer.onicecandidate = null;
        peer.onnegotiationneeded = null;
        peer.close();
        peer = null;
    }
    if (localStream) localStream.getTracks().forEach(track => track.stop());
    localStream = null;
    remoteAudio.srcObject = null;
    pendingCandidates = [];
    muted = false;
    callStartedAt = 0;
    if (durationTimer) clearInterval(durationTimer);
    durationTimer = null;
    durationText.hidden = true;
    durationText.textContent = "00:00";
    muteBtn.textContent = "Mute microphone";
    muteBtn.disabled = true;
    endBtn.disabled = true;
    callBtn.disabled = !peerReady || !shouldCall;
    resetVerification();
    if (keepStatus) setStatus("Call ended. Your room is still open.", "");
}

async function createRoom() {
    createBtn.disabled = true;
    try {
        const response = await fetch("/api/rooms", { method: "POST", headers: { "Accept": "application/json" } });
        if (!response.ok) {
            const body = await response.json().catch(() => ({}));
            throw new Error(body.detail || "Could not create a room. Please try again.");
        }
        const data = await response.json();
        roomId = data.room_id;
        token = data.token;
        showRoom();
        await connectRoom();
    } catch (error) {
        createBtn.disabled = false;
        setStatus(error.message, "error");
    }
}

function showRoom() {
    const link = new URL(location.href);
    link.search = "";
    link.hash = "";
    link.hash = new URLSearchParams({ room: roomId, token }).toString();
    inviteLink.value = link.href;
    byId("home").hidden = true;
    byId("room").hidden = false;
    byId("roomId").textContent = `Room ID · ${roomId}`;
    shareBtn.hidden = !navigator.share;
    setStatus("Room created. Waiting for the other person…", "wait");
}

createBtn.addEventListener("click", createRoom);
callBtn.addEventListener("click", startCall);
copyBtn.addEventListener("click", async () => {
    try {
        await navigator.clipboard.writeText(inviteLink.value);
        copyBtn.textContent = "Copied";
        setTimeout(() => { copyBtn.textContent = "Copy"; }, 1800);
    } catch (_) {
        inviteLink.focus();
        inviteLink.select();
        setStatus("Select and copy the invitation link.", "wait");
    }
});
shareBtn.addEventListener("click", async () => {
    try { await navigator.share({ title: "Join my BlueHub voice room", text: "Tap to join my private voice room.", url: inviteLink.value }); }
    catch (error) { if (error.name !== "AbortError") setStatus("Sharing was unavailable. Copy the invitation link instead.", "wait"); }
});
muteBtn.addEventListener("click", () => {
    if (!localStream) return;
    muted = !muted;
    localStream.getAudioTracks().forEach(track => { track.enabled = !muted; });
    muteBtn.textContent = muted ? "Unmute microphone" : "Mute microphone";
    muteBtn.setAttribute("aria-pressed", String(muted));
});
endBtn.addEventListener("click", () => cleanupCall(true));
confirmBtn.addEventListener("click", () => {
    if (!currentVerificationCode) return;
    localConfirmed = true;
    verificationStatus.textContent = "You confirmed that your codes match. The other participant must confirm on their device too.";
    verificationStatus.classList.add("confirmed");
    confirmBtn.textContent = "You confirmed the match";
    confirmBtn.disabled = true;
});

const invite = new URLSearchParams(location.hash.slice(1) || location.search);
if (invite.has("room") && invite.has("token")) {
    roomId = invite.get("room");
    token = invite.get("token");
    if (/^[A-Z2-9]{10}$/.test(roomId || "") && /^[A-Za-z0-9_-]{40,64}$/.test(token || "")) {
        showRoom();
        // Remove credentials from the visible browser address after keeping
        // them in memory. The invitation remains in the room's share field.
        history.replaceState(null, "", location.pathname);
        connectRoom();
    } else {
        setStatus("This invitation link is malformed.", "error");
    }
}
