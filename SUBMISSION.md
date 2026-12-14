# Devpost submission — copy-paste fields (Twilio Voice AI Hackathon)

Hackathon: https://twilio.devpost.com/ · Track 1: The Voice AI Agent
Deadline: **25 Jan 2027 17:00 PT = 26 Jan 2027 08:00 WIB**

## ⚠️ DO FIRST — $25 Conversation Relay promo code (time-critical)

Conversation Relay is NOT available on free trial accounts. The $25 promo
code upgrades the account and unlocks it. Rules (verified 2026-12-14 on
twilio.devpost.com/rules + /resources + the form itself):

- Request form: **https://forms.gle/ovVrkQKSnznaJCSC8**
- Hard deadline: **22 Jan 2027 12:00 PT = 23 Jan 2027 03:00 WIB**
- First-come, first-served, while supplies last; request ≠ guarantee
- **No fulfillment 23 Dec 2026 – 4 Jan 2027** (holiday pause) → request
  **this week, before 23 Dec**, or wait until January and risk stock-out
- Allow 3 business days; reply comes from credits@devpost.com (check spam)
- Must be registered on Devpost first; name on form must match Devpost
  profile + ID; one code per entrant; code expires 25 Jan 2027 17:00 PT
- Redeem: Twilio Console → Billing → Add funds → Redeem promo code
  (or apply while upgrading the trial)

## Deny-only steps, in order

1. **This week (before 23 Dec 2026):** Devpost account → open
   https://twilio.devpost.com/ → "Join Hackathon" (agree to Official Rules).
2. **Same day:** Twilio free trial at https://www.twilio.com/try-twilio
   (no credit card; 30 days; 75 voice minutes; Conversation Relay excluded).
3. **Same day, before 23 Dec:** submit promo form
   https://forms.gle/ovVrkQKSnznaJCSC8 (name = Devpost profile = ID).
4. **When code arrives (~3 business days, not 23 Dec–4 Jan):** redeem in
   Twilio Console Billing to upgrade → Conversation Relay unlocked.
   Watch balance: charges beyond $25 are yours; set a usage trigger.
5. **Get a Twilio phone number** in Console (covered by promo credit;
   confirm price in Console before buying — stop if it asks for a card
   charge beyond credit). Point its Voice webhook to the deployed
   `https://<host>/voice`. Muse wires/tests the server once the number exists.
6. **Record demo video** (<3 min, public YouTube, live call in first
   10–15 s; script in DEMO.md) and upload.
7. **Submit on Devpost before 26 Jan 2027 08:00 WIB** with fields below +
   phone number for judges. Keep number/server live & free until judging
   ends **16 Feb 2027 17:00 PT (17 Feb 08:00 WIB)**; winners announced
   19 Feb 2027 14:00 PT; claim within 10 business days if selected.

## Project name

HaloBisnis — Bilingual Voice Receptionist for Indonesian SMBs

## Tagline / elevator pitch

Sapa answers your business phone in Bahasa Indonesia and English, books real
appointments against a live calendar, and sends the owner a summary after
every call — so an Indonesian clinic, salon, or workshop never loses a
customer to a missed call again.

## About the project (description field)

Millions of Indonesian small businesses still take bookings by phone, and
every missed call is lost revenue. HaloBisnis is a voice AI receptionist —
"Sapa" — built on Twilio Conversation Relay (with a TwiML <Gather> fallback
that also runs on trial accounts) that picks up the phone and does real work:

- Books appointments end-to-end: service matching, name capture, Indonesian
  and English date/time understanding ("besok jam 2 siang", "tomorrow at
  3pm"), live-calendar conflict checking with nearest-alternative offers,
  confirmation, and a booking reference.
- Bilingual by design, including mid-call code-switching between Bahasa
  Indonesia and English, Rupiah pricing, and local business hours.
- Interruption-native: callers can change service, reschedule at the
  confirmation step, ask prices mid-flow, press 0, or ask for a human —
  the dialogue state machine absorbs it without restarting the call.
- Guardrails: Sapa never gives medical advice; off-script questions are
  handled by an LLM behind a strict receptionist prompt with a deterministic
  safe fallback, or handed to staff with a call summary.
- Owner loop: every booking produces a WhatsApp-ready summary for the
  business owner, closing the loop from phone call to action.

The whole service is zero-dependency Python (stdlib HTTP webhooks + a
hand-rolled RFC 6455 WebSocket server speaking the Conversation Relay
protocol), config-driven so the same agent serves a clinic today and a salon
or workshop tomorrow, and fully testable headlessly: 16 unit tests plus a
simulated-call demo run the complete conversation without any credentials.

## Built with

Twilio Conversation Relay, Twilio Voice (TwiML), Python 3 (stdlib only),
WebSockets (RFC 6455), OpenAI-compatible LLM API

## Try it out / testing instructions

- Call the project phone number (filled in at submission) and book in
  Bahasa Indonesia or English. Try: "Saya mau periksa gigi besok jam 2
  siang, nama saya Budi", then change your mind mid-call.
- No phone handy: clone the repo and run `python3 scripts/demo.py` for
  simulated call transcripts, or `python3 -m unittest discover -s tests`.
- Repo: https://github.com/denyrich/halobisnis-voice-agent (MIT)

## Architecture (optional field)

Caller → Twilio number → POST /voice TwiML → Conversation Relay WebSocket
(Twilio handles STT/TTS/turn-taking/interruptions) → transport-agnostic
dialogue engine (ID/EN slot extraction + state machine) → calendar tool
(conflict check, alternatives, booking) → spoken confirmation + owner
summary. A <Gather> speech loop serves the same engine on trial accounts;
an optional LLM provider answers off-script utterances with deterministic
fallback. Diagram in README.

## Placeholders to fill at submit time

- [ ] Phone number judges can dial: +1-___-___-____
- [ ] YouTube demo video URL (<3 min, public): ___
- [ ] Confirm repo license shows MIT at top of GitHub page
