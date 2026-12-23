
const createBtn = document.getElementById("createBtn");
const callBtn = document.getElementById("callBtn");
const muteBtn = document.getElementById("muteBtn");
const endBtn = document.getElementById("endBtn");
const copyBtn = document.getElementById("copyBtn");

const statusText = document.getElementById("status");
const inviteLink = document.getElementById("inviteLink");
const remoteAudio = document.getElementById("remoteAudio");

const securityPanel = document.getElementById("securityPanel");
const verificationCode = document.getElementById("verificationCode");
const verificationStatus = document.getElementById("verificationStatus");

let verificationStarted = false;


let roomId = null;
let token = null;
let socket = null;
let peer = null;
let localStream = null;
let peerReady = false;
let muted = false;
let pendingCandidates = [];

const rtcConfig = {
    iceServers: [
        {
            urls: "stun:stun.l.google.com:19302"
        }
    ]
};

function setStatus(message) {
    statusText.textContent = message;

    function getFingerprints(sdp) {
        if (!sdp) {
            throw new Error("SDP description unavailable.");
        }

        const matches = [
            ...sdp.matchAll(/^a=fingerprint:(sha-256)\s+([A-F0-9:]+)$/gim)
        ];

        const fingerprints = [
            ...new Set(
                matches.map(match =>
                    match[1].toLowerCase() + ":" +
                    match[2].replace(/:/g, "").toLowerCase()
                )
            )
        ].sort();

        if (fingerprints.length === 0) {
            throw new Error("No SHA-256 DTLS fingerprint found.");
        }

        return fingerprints;
    }

    async function generateVerificationCode() {
        if (!peer ||
            !peer.localDescription ||
            !peer.remoteDescription) {
            return;
        }

        if (verificationStarted) return;

        verificationStarted = true;

        try {
            const local = getFingerprints(peer.localDescription.sdp);
            const remote = getFingerprints(peer.remoteDescription.sdp);

            const combined = [...local, ...remote].sort();

            const data = new TextEncoder().encode(
                "BlueHub-Security-V1|" + combined.join("|")
            );

            const digest = await crypto.subtle.digest("SHA-256", data);

            const hex = Array.from(new Uint8Array(digest))
                .slice(0, 16)
                .map(byte => byte.toString(16).padStart(2, "0"))
                .join("")
                .toUpperCase();

            const formatted = hex.match(/.{1,4}/g).join("-");

            verificationCode.textContent = formatted;

            verificationStatus.textContent =
                "Code generated. Compare it with the other participant.";

            securityPanel.hidden = false;

        } catch (error) {
            verificationStarted = false;

            verificationCode.textContent = "Unavailable";

            verificationStatus.textContent =
                "Verification error: " + error.message;

            securityPanel.hidden = false;

            console.error("Verification error:", error);
        }
    }

    function resetVerification() {
        verificationStarted = false;

        securityPanel.hidden = true;

        verificationCode.textContent = "Waiting for connection...";

        verificationStatus.textContent =
            "Waiting for WebRTC negotiation...";
    }

}

function sendSignal(message) {
    if (socket && socket.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify(message));
    }
}

async function getMicrophone() {
    if (localStream) return localStream;

    localStream = await navigator.mediaDevices.getUserMedia({
        audio: {
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true
        },
        video: false
    });

    return localStream;
}

function createPeer() {
    if (peer) return peer;

    peer = new RTCPeerConnection(rtcConfig);

    peer.onicecandidate = event => {
        if (event.candidate) {
            sendSignal({
                type: "candidate",
                candidate: event.candidate
            });
        }
    };

    peer.ontrack = event => {
        remoteAudio.srcObject = event.streams[0];

        remoteAudio.play().catch(() => {
            setStatus("Tap the page to enable audio playback.");
        });
    };

    peer.onconnectionstatechange = () => {
        if (!peer) return;

        if (peer.connectionState === "connected") {
            setStatus("Voice call connected!");
        }

        if (peer.connectionState === "failed") {
            setStatus("Connection failed. Check network settings.");
        }

        if (peer.connectionState === "disconnected") {
            setStatus("Call connection interrupted.");
        }
    };

    return peer;
}

async function startOffer() {
    try {
        callBtn.disabled = true;
        setStatus("Starting microphone...");

        const stream = await getMicrophone();
        const connection = createPeer();

        stream.getTracks().forEach(track => {
            connection.addTrack(track, stream);
        });

        const offer = await connection.createOffer();

        await connection.setLocalDescription(offer);

        sendSignal({
            type: "offer",
            offer: connection.localDescription
        });

        endBtn.disabled = false;
        muteBtn.disabled = false;

        setStatus("Calling the other participant...");

    } catch (error) {
        setStatus("Microphone error: " + error.message);
        callBtn.disabled = false;
    }
}

async function handleOffer(message) {
    try {
        setStatus("Incoming call...");

        const stream = await getMicrophone();
        const connection = createPeer();

        stream.getTracks().forEach(track => {
            connection.addTrack(track, stream);
        });

        await connection.setRemoteDescription(message.offer);
        await generateVerificationCode();

        for (const candidate of pendingCandidates) {
            await connection.addIceCandidate(candidate);
        }

        pendingCandidates = [];

        const answer = await connection.createAnswer();

        await connection.setLocalDescription(answer);

        sendSignal({
            type: "answer",
            answer: connection.localDescription
        });

        endBtn.disabled = false;
        muteBtn.disabled = false;

        setStatus("Connecting voice call...");

    } catch (error) {
        setStatus("Call error: " + error.message);
    }
}

async function handleAnswer(message) {
    if (!peer) return;

    await peer.setRemoteDescription(message.answer);
    await generateVerificationCode();

    for (const candidate of pendingCandidates) {
        await peer.addIceCandidate(candidate);
    }

    pendingCandidates = [];

    setStatus("Connecting...");
}

async function handleCandidate(message) {
    if (!peer || !peer.remoteDescription) {
        pendingCandidates.push(message.candidate);
        return;
    }

    try {
        await peer.addIceCandidate(message.candidate);
    } catch (error) {
        console.error("ICE candidate error:", error);
    }
}

async function connectRoom() {
    socket = new WebSocket(
        `${location.protocol === "https:" ? "wss:" : "ws:"}//${location.host}/ws/${roomId}?token=${encodeURIComponent(token)}`
    );

    socket.onopen = () => {
        setStatus("Connected to BlueHub. Waiting for participant...");
    };

    socket.onmessage = async event => {
        const message = JSON.parse(event.data);

        try {
            switch (message.type) {

                case "peer_joined":
                    peerReady = true;
                    callBtn.disabled = false;
                    setStatus("Participant joined. Start your call!");
                    break;

                case "offer":
                    await handleOffer(message);
                    break;

                case "answer":
                    await handleAnswer(message);
                    break;

                case "candidate":
                    await handleCandidate(message);
                    break;

                case "peer_left":
                    peerReady = false;
                    setStatus("Other participant disconnected.");
                    callBtn.disabled = true;
                    break;
            }
        } catch (error) {
            console.error(error);
            setStatus("Connection error: " + error.message);
        }
    };

    socket.onclose = () => {
        setStatus("Server connection closed.");
    };

    socket.onerror = () => {
        setStatus("WebSocket connection error.");
    };
}

createBtn.onclick = async () => {
    try {
        createBtn.disabled = true;

        const response = await fetch("/api/rooms", {
            method: "POST"
        });

        if (!response.ok) {
            throw new Error("Could not create room.");
        }

        const data = await response.json();

        roomId = data.room_id;
        token = data.token;

        const link = new URL(location.href);

        link.searchParams.set("room", roomId);
        link.searchParams.set("token", token);

        inviteLink.value = link.href;

        document.getElementById("home").hidden = true;
        document.getElementById("room").hidden = false;

        document.getElementById("roomId").textContent =
            "Room ID: " + roomId;

        await connectRoom();

    } catch (error) {
        setStatus(error.message);
        createBtn.disabled = false;
    }
};

copyBtn.onclick = async () => {
    try {
        await navigator.clipboard.writeText(inviteLink.value);
        copyBtn.textContent = "Link Copied!";
    } catch {
        inviteLink.select();
        setStatus("Select and copy the invitation link.");
    }
};

callBtn.onclick = startOffer;

muteBtn.onclick = () => {
    if (!localStream) return;

    muted = !muted;

    localStream.getAudioTracks().forEach(track => {
        track.enabled = !muted;
    });

    muteBtn.textContent = muted ? "Unmute" : "Mute";
};

endBtn.onclick = () => {
    if (peer) {
        peer.close();
        peer = null;
    }

    if (localStream) {
        localStream.getTracks().forEach(track => track.stop());
        localStream = null;
    }

    remoteAudio.srcObject = null;
    pendingCandidates = [];
    muted = false;

    muteBtn.textContent = "Mute";
    muteBtn.disabled = true;
    endBtn.disabled = true;
    callBtn.disabled = !peerReady;

    setStatus("Call ended.");
    resetVerification();
};

// Join using an invitation link
const params = new URLSearchParams(location.search);

if (params.has("room") && params.has("token")) {
    roomId = params.get("room");
    token = params.get("token");

    document.getElementById("home").hidden = true;
    document.getElementById("room").hidden = false;

    document.getElementById("roomId").textContent =
        "Room ID: " + roomId;

    inviteLink.value = location.href;

    connectRoom();
}
