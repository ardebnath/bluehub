# BlueHub — Troubleshooting Guide

This document covers common development and testing problems when running BlueHub on Windows.

## 1. Python Server Does Not Start

**Possible causes:**
- Python is not installed correctly.
- Required packages are missing.
- Incorrect Python environment.
- Port is already in use.
- Application code contains an error.

**Solutions:**

Check Python:

```bash
python --version
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Start the application using the command configured for your project.

Check the terminal for the actual error message.

For BlueHub, keep one room server on port `8000` and one admin server on port `8001`. If you see `[WinError 10048]`, that port already has a listener; do not launch a second copy. Check the listeners in PowerShell:

```powershell
netstat -ano | findstr ":8000"
netstat -ano | findstr ":8001"
```

If `http://127.0.0.1:8000/` or `http://127.0.0.1:8001/` already opens, that server is running. To restart it, stop the existing Uvicorn process with Ctrl+C in its terminal, then run its startup command once.

## 2. Website Does Not Open

**Possible causes:**
- The server is not running.
- Incorrect port.
- Incorrect URL.
- Firewall restrictions.

**Solutions:**

1. Confirm that the Python server started successfully.
2. Check the terminal for the local address.
3. Open the exact local URL displayed by the server.
4. Check whether another application is using the port.

## 3. Cloudflare Tunnel Does Not Work

**Possible causes:**
- Cloudflared is not installed correctly.
- Incorrect tunnel command.
- Local server is not running.
- Tunnel points to the wrong port.
- Network or DNS issue.

**Solutions:**

Check installation:

```bash
cloudflared --version
```

Start the Python server first.

Then start the tunnel using the actual local server address and port.

Keep both terminal processes running.

If Cloudflare generates a public URL, open that URL in a browser and inspect any error displayed.

**Important:** A tunnel URL does not guarantee that the application itself is working.

## 4. Cloudflared Works in Windows Terminal but Not VS Code

**Possible causes:**
- VS Code has an outdated PATH environment.
- VS Code was opened before cloudflared was installed.
- The executable is not available in the current terminal environment.

**Solutions:**

1. Close VS Code completely.
2. Reopen VS Code.
3. Open a new terminal.
4. Run:

```bash
cloudflared --version
```

If it still fails, check whether the executable's directory is included in the Windows PATH variable.

## 5. Microphone Is Not Working

**Possible causes:**
- Browser microphone permission is denied.
- Windows microphone access is disabled.
- Another application is using the microphone.
- The page is not using a secure context.

**Solutions:**

1. Allow microphone permission in the browser.
2. Check Windows microphone privacy settings.
3. Select the correct microphone in Windows.
4. Use HTTPS or localhost when testing WebRTC.
5. Reload the page and test again.

## 6. Two Devices Cannot Connect

**Possible causes:**
- Signalling messages are not being exchanged.
- Both users are not in the same room.
- WebRTC negotiation is failing.
- ICE candidates are not exchanged correctly.
- Network restrictions prevent direct connectivity.

**Solutions:**

1. Confirm both users joined the same room.
2. Check WebSocket connection status.
3. Inspect browser developer console errors.
4. Verify offer and answer exchange.
5. Verify ICE candidate exchange.
6. Test using different networks.
7. Configure a TURN server if direct connectivity fails.

## 7. Invitation Link Does Not Work

**Possible causes:**
- Invalid room ID.
- Expired token.
- Incorrect URL.
- Server-side validation failure.

**Solutions:**

1. Generate a new invitation.
2. Check the invitation URL.
3. Confirm the server validates the token.
4. Check whether the invitation has expired.
5. Inspect server logs for the rejection reason.

## 8. HTTP 429 Error

HTTP 429 means the server or service is applying rate limiting.

**Possible causes:**
- Too many requests.
- Repeated page refreshes.
- Tunnel or service limits.
- API rate limits.

**Solutions:**

1. Stop repeated requests.
2. Wait before trying again.
3. Check server and service logs.
4. Identify the endpoint returning the error.
5. Adjust application rate limits only when appropriate.

Do not disable rate limiting blindly.

## 9. Useful Debugging Tools

| Tool | Purpose |
|---|---|
| VS Code Terminal | Server output and errors |
| Browser Developer Tools | Frontend errors |
| Network tab | HTTP and WebSocket inspection |
| WebRTC Internals | WebRTC connection diagnostics |
| Windows Task Manager | CPU and memory usage |
| Cloudflare Tunnel logs | Tunnel connection problems |

## 10. Before Reporting a Bug

Collect the following:

- What were you trying to do?
- What happened?
- What did you expect?
- Which device and browser were used?
- What error appeared?
- Did the Python server show an error?
- Does the problem happen on localhost, public URL, or both?

Never share passwords, private invitation tokens, API keys, or other secrets in bug reports.

## 11. Development Principle

Fix the root cause instead of hiding the error.

Test the affected feature after every fix and document the solution if it may happen again.

## Join by room ID

Sign in, enter the 10-character ID under **Join by room ID**, and select **Request access**. The room owner must approve the request under **Requests to join**. Refresh the dashboard after approval. If the server says the room is unavailable, check the ID and whether the room already has two active members. A room ID alone does not open the room.

For call issues, confirm both users opened the same room, allow microphone access, use HTTPS on phones, inspect browser console/WebSocket errors, and configure TURN when direct ICE connectivity fails. Keep one Uvicorn worker.

## One-time room PIN

The owner generates the code from the room card and shares it privately. The other signed-in user enters it in the dashboard. It expires after ten minutes and works once. If it fails, the owner should generate a new code. The room ID request option remains available and requires approval.
