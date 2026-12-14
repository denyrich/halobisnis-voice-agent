"""HaloBisnis webhook service — stdlib only, zero dependencies.

Endpoints
  GET  /health     liveness + config summary
  POST /voice      TwiML for an incoming Twilio call. Uses Conversation
                   Relay when PUBLIC_WSS_URL is set (upgraded account),
                   otherwise a <Gather input="speech"> loop that also
                   works on a free trial account.
  POST /gather     <Gather> speech-result handler (trial-compatible path)
  POST /simulate   {"turns": [...]} -> transcript + booking (headless demo)
  GET  /bookings   bookings made so far (owner view)
  WS   /relay      Conversation Relay WebSocket (setup/prompt/interrupt/
                   dtmf/error in, text/end tokens out)

Run:  python3 src/server.py            # PORT env, default 8080
"""
import base64
import hashlib
import json
import os
import struct
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent import Agent, Calendar, load_config, simulate  # noqa: E402
from llm import get_provider  # noqa: E402

CONFIG = load_config()
CALENDAR = Calendar(CONFIG)
CALLS = {}  # CallSid -> Agent (Gather path session state)


def twiml_relay(wss_url):
    return ('<?xml version="1.0" encoding="UTF-8"?><Response><Connect>'
            f'<ConversationRelay url="{escape(wss_url)}" '
            'welcomeGreeting="Halo, selamat datang. Saya Sapa, asisten suara '
            'kami. Saya bisa membantu membuat janji temu." '
            'language="id-ID" ttsProvider="Google" voice="id-ID-Standard-A" '
            'transcriptionProvider="Deepgram" speechModel="nova-2-general"/>'
            '</Connect></Response>')


def twiml_gather(say_text, done=False):
    if done:
        return ('<?xml version="1.0" encoding="UTF-8"?><Response>'
                f'<Say language="id-ID">{escape(say_text)}</Say><Hangup/></Response>')
    return ('<?xml version="1.0" encoding="UTF-8"?><Response>'
            '<Gather input="speech" action="/gather" method="POST" '
            'language="id-ID" speechTimeout="auto" timeout="6">'
            f'<Say language="id-ID">{escape(say_text)}</Say></Gather>'
            '<Say language="id-ID">Maaf, tidak ada suara. Sampai jumpa.</Say>'
            '<Hangup/></Response>')


def handle_relay_message(agent, msg):
    """Pure Conversation Relay protocol handler (unit-testable).

    Returns a list of protocol messages to send back."""
    kind = msg.get("type")
    if kind == "setup":
        agent.caller_phone = msg.get("from") or agent.caller_phone
        return []  # welcomeGreeting in TwiML already spoke
    if kind == "prompt":
        if not msg.get("last", True):
            return []  # wait for final transcript chunk
        reply = agent.handle(msg.get("voicePrompt", ""))
        out = [{"type": "text", "token": reply.text, "last": True}]
        if reply.done:
            out.append({"type": "end", "handoffData": json.dumps(
                {"action": reply.action, "booking": reply.booking})})
        return out
    if kind == "interrupt":
        agent.interruptions += 1
        return []  # next prompt carries the caller's new utterance
    if kind == "dtmf":
        digit = msg.get("digit", "")
        if digit == "0":
            reply = agent.handle("operator")
            return [{"type": "text", "token": reply.text, "last": True},
                    {"type": "end", "handoffData": json.dumps({"action": "handoff"})}]
        return [{"type": "text", "last": True,
                 "token": "Tekan 0 untuk bicara dengan staf, atau sebutkan "
                          "layanan yang Anda butuhkan."}]
    if kind == "error":
        return [{"type": "text", "last": True,
                 "token": "Maaf, ada gangguan teknis. Silakan coba lagi."}]
    return []


# -- minimal RFC 6455 WebSocket (text frames) ----------------------------
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def ws_accept_key(key):
    digest = hashlib.sha1((key + WS_GUID).encode()).digest()
    return base64.b64encode(digest).decode()


def ws_encode(text):
    payload = text.encode()
    header = bytearray([0x81])
    if len(payload) < 126:
        header.append(len(payload))
    elif len(payload) < 65536:
        header.append(126)
        header += struct.pack(">H", len(payload))
    else:
        header.append(127)
        header += struct.pack(">Q", len(payload))
    return bytes(header) + payload


def ws_decode_frame(data):
    """Decode one client frame -> (opcode, payload bytes, bytes consumed)
    or None if incomplete."""
    if len(data) < 2:
        return None
    opcode = data[0] & 0x0F
    masked = data[1] & 0x80
    length = data[1] & 0x7F
    offset = 2
    if length == 126:
        if len(data) < 4:
            return None
        length = struct.unpack(">H", data[2:4])[0]
        offset = 4
    elif length == 127:
        if len(data) < 10:
            return None
        length = struct.unpack(">Q", data[2:10])[0]
        offset = 10
    mask = None
    if masked:
        if len(data) < offset + 4:
            return None
        mask = data[offset:offset + 4]
        offset += 4
    if len(data) < offset + length:
        return None
    payload = bytearray(data[offset:offset + length])
    if mask:
        for i in range(length):
            payload[i] ^= mask[i % 4]
    return opcode, bytes(payload), offset + length


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # keep logs lean, no caller PII
        sys.stderr.write("%s %s\n" % (self.command, self.path))

    def _send(self, code, body, content_type="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(length) if length else b""

    def do_GET(self):
        if self.path == "/health":
            self._send(200, json.dumps({
                "ok": True, "business": CONFIG["name"],
                "relay": bool(os.environ.get("PUBLIC_WSS_URL")),
                "brain": os.environ.get("BRAIN", "deterministic")}))
        elif self.path == "/bookings":
            self._send(200, json.dumps({"bookings": CALENDAR.bookings}))
        elif self.path == "/relay" and self.headers.get("Upgrade", "").lower() == "websocket":
            self._relay_ws()
        else:
            self._send(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        if self.path == "/voice":
            params = parse_qs(self._body().decode(errors="ignore"))
            wss = os.environ.get("PUBLIC_WSS_URL")
            if wss:
                self._send(200, twiml_relay(wss), "text/xml")
            else:
                agent = Agent(CONFIG, CALENDAR, get_provider(),
                              caller_phone=(params.get("From") or [None])[0])
                CALLS[(params.get("CallSid") or ["local"])[0]] = agent
                self._send(200, twiml_gather(agent.greeting()), "text/xml")
        elif self.path == "/gather":
            params = parse_qs(self._body().decode(errors="ignore"))
            sid = (params.get("CallSid") or ["local"])[0]
            agent = CALLS.setdefault(sid, Agent(CONFIG, CALENDAR, get_provider()))
            speech = (params.get("SpeechResult") or [""])[0]
            reply = agent.handle(speech)
            if reply.done:
                CALLS.pop(sid, None)
            self._send(200, twiml_gather(reply.text, done=reply.done), "text/xml")
        elif self.path == "/simulate":
            try:
                payload = json.loads(self._body() or b"{}")
                turns = payload.get("turns") or []
                result = simulate(turns, CONFIG, CALENDAR, get_provider(),
                                  caller_phone=payload.get("from"))
                self._send(200, json.dumps(result, ensure_ascii=False))
            except Exception as exc:  # never leak internals to callers
                self._send(400, json.dumps({"error": type(exc).__name__}))
        else:
            self._send(404, json.dumps({"error": "not found"}))

    def _relay_ws(self):
        key = self.headers.get("Sec-WebSocket-Key", "")
        self.send_response(101)
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", ws_accept_key(key))
        self.end_headers()
        agent = Agent(CONFIG, CALENDAR, get_provider())
        buffer = b""
        try:
            while True:
                chunk = self.connection.recv(65536)
                if not chunk:
                    break
                buffer += chunk
                while True:
                    frame = ws_decode_frame(buffer)
                    if frame is None:
                        break
                    opcode, payload, consumed = frame
                    buffer = buffer[consumed:]
                    if opcode == 0x8:  # close
                        return
                    if opcode == 0x9:  # ping -> pong
                        self.connection.sendall(b"\x8a" + bytes([len(payload)]) + payload)
                        continue
                    if opcode != 0x1:
                        continue
                    try:
                        msg = json.loads(payload.decode())
                    except (ValueError, UnicodeDecodeError):
                        continue
                    for out in handle_relay_message(agent, msg):
                        self.connection.sendall(ws_encode(json.dumps(out, ensure_ascii=False)))
        except (ConnectionError, OSError):
            pass


def main():
    port = int(os.environ.get("PORT", "8080"))
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"HaloBisnis listening on :{port} "
          f"(relay={'on' if os.environ.get('PUBLIC_WSS_URL') else 'gather-fallback'})")
    server.serve_forever()


if __name__ == "__main__":
    main()
