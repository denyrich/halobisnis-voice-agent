# HaloBisnis — Bilingual Voice Receptionist for Indonesian SMBs

**Twilio Voice AI Hackathon — Track 1: The Voice AI Agent**

Millions of Indonesian small businesses — clinics, salons, workshops — still
take bookings by phone, and every missed call is a lost customer. HaloBisnis
answers the phone with **Sapa**, a voice agent that speaks **Bahasa Indonesia
and English** (including mid-call code-switching), books real appointments
against a live calendar with conflict checking, quotes prices, survives
callers who interrupt and change their minds, hands off to staff on request,
and sends the owner a WhatsApp-ready summary after every call.

## Why it's different

- **Bilingual by design**, not translated afterthought: Indonesian date/time
  speech ("besok jam 2 siang", "hari Jumat jam 9 pagi"), Rupiah pricing,
  Indonesian business hours — with instant switching when the caller does.
- **Tool-calling, not small talk**: service matching, slot availability,
  conflict → nearest alternatives, booking with reference code, owner summary.
- **Interruption-native**: change service, reschedule at confirmation, or
  ask price mid-flow — the state machine absorbs it without restarting.
- **Guardrails**: no medical advice ever; off-script questions go to an LLM
  with a strict receptionist system prompt, or a safe deterministic redirect.
- **Zero-dependency**: pure Python 3 stdlib — HTTP webhooks, a hand-rolled
  RFC 6455 WebSocket server for Conversation Relay, no pip installs.

## Architecture

```
Caller ──PSTN──▶ Twilio number ──▶ POST /voice (TwiML)
                                     │  PUBLIC_WSS_URL set?
                     ┌───────────────┴────────────────┐
              Conversation Relay (WSS)          <Gather speech> loop
              STT/TTS/interruptions by Twilio   (works on free trial)
                     └───────────────┬────────────────┘
                              Agent.handle(text)
                    ┌────────────────┼─────────────────┐
              dialogue state    calendar tool     LLM provider (optional)
              machine ID/EN     conflict check    OpenAI-compatible chain,
              slot extraction   + alternatives    deterministic fallback
                                     │
                        booking + owner summary (WhatsApp-ready)
```

| File | What |
|---|---|
| `src/agent.py` | Dialogue engine: stages, ID/EN parsing, calendar, guardrails |
| `src/server.py` | Webhooks: `/voice`, `/gather`, `/simulate`, `/bookings`, WS `/relay` |
| `src/llm.py` | LLM provider interface (jerouter chain default), key from env/file, never logged |
| `config/business.json` | Business profile: services, prices, hours (swap clinic → salon/workshop) |
| `scripts/demo.py` | Headless simulated calls — full transcripts, no Twilio account |
| `scripts/ws_smoke.py` | Live Conversation Relay WebSocket smoke test |
| `tests/test_agent.py` | 16 unit tests: flows, conflicts, interruptions, TwiML, WS frames |

## Run it (no Twilio account needed)

```bash
python3 -m unittest discover -s tests -v   # 16 tests
python3 scripts/demo.py                    # simulated call transcripts
python3 src/server.py                      # webhook service on :8080
curl -X POST localhost:8080/simulate -H 'Content-Type: application/json' \
  -d '{"turns":["Saya mau periksa gigi besok jam 2 siang, nama saya Budi","Ya"]}'
```

Optional LLM brain for off-script utterances (deterministic fallback always):

```bash
BRAIN=llm JEROUTER_API_KEY=... python3 src/server.py
# or point JEROUTER_KEY_FILE at a protected key file; LLM_BASE_URL / LLM_MODELS override
```

## Wire a real Twilio number

1. Create a free Twilio trial (no credit card): https://www.twilio.com/try-twilio
   — 30 days, 75 voice minutes. Conversation Relay is **not** on trial.
2. Register for the hackathon on Devpost, then request the **$25 promo code**
   via the credit request form linked from https://twilio.devpost.com/resources
   (deadline **22 Jan 2027 12:00 PT**, first-come first-served, no fulfillment
   23 Dec–4 Jan — request early). Redeem it to upgrade the account, which
   unlocks Conversation Relay.
3. Expose this server publicly (e.g. `ngrok http 8080`), then:
   `PUBLIC_WSS_URL=wss://<your-host>/relay python3 src/server.py`
4. In Twilio Console → Phone Numbers → your number → Voice webhook:
   `https://<your-host>/voice` (POST). Call the number and book in
   Indonesian or English. Without `PUBLIC_WSS_URL` the same webhook serves
   the `<Gather>` speech loop, which also works on a trial account.
5. Keep the number + server live and free for judges until judging ends
   (16 Feb 2027 PT), per the official rules.

## Demo

`python3 scripts/demo.py` prints three simulated calls (Indonesian conflict +
change-of-mind, English one-shot, price + human handoff). See `DEMO.md` for
the <3-minute video script. Live-call video is recorded once the Twilio
number is wired (step above).

## License

MIT — see `LICENSE`.
