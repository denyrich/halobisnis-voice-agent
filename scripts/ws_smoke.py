"""Live Conversation Relay WebSocket smoke test against a running server.
Usage: PORT=8080 python3 src/server.py &  python3 scripts/ws_smoke.py 8080
"""
import base64
import json
import os
import socket
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from server import ws_decode_frame  # noqa: E402

port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
sock = socket.create_connection(("127.0.0.1", port), timeout=10)
key = base64.b64encode(os.urandom(16)).decode()
sock.sendall((f"GET /relay HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\n"
              f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
              "Sec-WebSocket-Version: 13\r\n\r\n").encode())
print(sock.recv(4096).split(b"\r\n")[0].decode())


def send(obj):
    payload = json.dumps(obj).encode()
    mask = b"\x01\x02\x03\x04"
    sock.sendall(bytes([0x81, 0x80 | len(payload)]) + mask
                 + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))


def recv():
    frame = ws_decode_frame(sock.recv(65536))
    return frame[1].decode()


send({"type": "setup", "from": "+6281200000002"})
send({"type": "prompt", "last": True,
      "voicePrompt": "Saya mau konsultasi umum besok jam 9 pagi, nama saya Lia"})
print("RELAY>", recv()[:220])
send({"type": "prompt", "last": True, "voicePrompt": "Ya benar"})
print("RELAY>", recv()[:320])
sock.close()
