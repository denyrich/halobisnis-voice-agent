"""HaloBisnis dialogue engine: bilingual appointment + lead-qualification
voice agent for an Indonesian SMB (clinic by default, config-driven).

Pure, transport-agnostic: Twilio Conversation Relay (WebSocket), TwiML
<Gather> speech fallback, and the headless simulator all call
``Agent.handle(text) -> Reply``. Deterministic by default; an optional
LLM provider answers off-script utterances (see llm.py).
"""
import json
import os
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "..", "config", "business.json")

ID_WORDS = {"saya", "mau", "besok", "jam", "dengan", "untuk", "tolong", "nama",
            "hari", "pagi", "siang", "sore", "tidak", "bisa", "daftar", "buat"}
EN_WORDS = {"i", "want", "tomorrow", "at", "with", "for", "please", "name",
            "morning", "afternoon", "book", "appointment", "the", "my"}
HUMAN_WORDS = ["operator", "manusia", "human", "agent manusia", "staf", "staff",
               "bicara dengan orang", "talk to a person", "real person"]
YES_WORDS = {"ya", "iya", "yes", "betul", "benar", "ok", "oke", "setuju",
             "confirm", "yep", "sure", "gas", "lanjut"}
NO_WORDS = {"tidak", "nggak", "no", "batal", "cancel", "salah", "ubah", "ganti"}
WEEKDAYS = {  # name -> python weekday (Mon=0)
    "senin": 0, "monday": 0, "selasa": 1, "tuesday": 1, "rabu": 2,
    "wednesday": 2, "kamis": 3, "thursday": 3, "jumat": 4, "friday": 4,
    "sabtu": 5, "saturday": 5, "minggu": 6, "sunday": 6,
}
MONTHS = {m: i + 1 for i, m in enumerate(
    ["januari", "februari", "maret", "april", "mei", "juni", "juli",
     "agustus", "september", "oktober", "november", "desember"])}
MONTHS.update({m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"])})


def load_config(path=CONFIG_PATH):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


@dataclass
class Reply:
    text: str
    done: bool = False
    action: str = None          # booked | handoff | cancelled | None
    booking: dict = None


@dataclass
class Calendar:
    """In-memory booking store with conflict checking (swap for a real
    calendar/CRM API in production; interface stays the same)."""
    config: dict
    bookings: list = field(default_factory=list)

    def __post_init__(self):
        today = date.today()
        for seed in self.config.get("seed_bookings", []):
            d = today + timedelta(days=seed["date_offset_days"])
            self.bookings.append({**seed, "date": d.isoformat(),
                                  "time": f"{seed['hour']:02d}:00"})

    def is_open(self, d, hour):
        h = self.config["hours"]
        return d.weekday() not in h["closed_weekdays"] and h["open"] <= hour < h["close"]

    def is_free(self, d, hour):
        return self.is_open(d, hour) and not any(
            b["date"] == d.isoformat() and b["time"] == f"{hour:02d}:00"
            for b in self.bookings)

    def alternatives(self, d, hour, limit=3):
        out, cursor_d, cursor_h = [], d, hour
        for _ in range(24 * 7):
            cursor_h += 1
            if cursor_h >= self.config["hours"]["close"]:
                cursor_d, cursor_h = cursor_d + timedelta(days=1), self.config["hours"]["open"]
            if self.is_free(cursor_d, cursor_h):
                out.append((cursor_d, cursor_h))
                if len(out) >= limit:
                    break
        return out

    def book(self, service, d, hour, name, phone=None):
        booking = {"service": service, "date": d.isoformat(),
                   "time": f"{hour:02d}:00", "name": name, "phone": phone,
                   "status": "confirmed",
                   "reference": f"HB-{len(self.bookings) + 1:04d}"}
        self.bookings.append(booking)
        return booking


def detect_lang(text, current="id"):
    words = set(re.findall(r"[a-z']+", text.lower()))
    id_score, en_score = len(words & ID_WORDS), len(words & EN_WORDS)
    if en_score > id_score:
        return "en"
    if id_score > en_score:
        return "id"
    return current


def parse_datetime(text, today=None):
    """Extract (date, hour) from ID/EN speech text; either may be None."""
    today = today or date.today()
    t = " " + text.lower().strip() + " "
    found_date, found_hour = None, None

    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        try:
            found_date = date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            pass
    if found_date is None and ("besok" in t or "tomorrow" in t):
        found_date = today + timedelta(days=1)
    if found_date is None and ("lusa" in t or "day after tomorrow" in t):
        found_date = today + timedelta(days=2)
    if found_date is None and ("hari ini" in t or "today" in t):
        found_date = today
    if found_date is None:
        for name, wd in WEEKDAYS.items():
            if re.search(rf"\b{name}\b", t):
                delta = (wd - today.weekday()) % 7 or 7
                found_date = today + timedelta(days=delta)
                break
    if found_date is None:
        m = re.search(r"\b(\d{1,2})\s+([a-z]+)\b", t)
        if m and m[2] in MONTHS:
            year = today.year + (1 if (MONTHS[m[2]], int(m[1])) < (today.month, today.day) else 0)
            try:
                found_date = date(year, MONTHS[m[2]], int(m[1]))
            except ValueError:
                pass

    m = re.search(r"(?:jam|pukul|at)\s*(\d{1,2})(?:[.:](\d{2}))?\s*(pagi|siang|sore|malam|am|pm)?", t)
    if not m:
        m = re.search(r"\b(\d{1,2})\s*(am|pm)\b", t)
        if m:
            m = (m[1], None, m[2])
            hour, suffix = int(m[0]), m[2]
            found_hour = hour % 12 + (12 if suffix == "pm" else 0)
            return found_date, found_hour
    if m:
        hour, suffix = int(m[1]), m[3]
        if suffix in ("siang", "sore", "malam", "pm") and hour < 12:
            hour += 12
        if suffix in ("pagi", "am") and hour == 12:
            hour = 0
        found_hour = hour
    return found_date, found_hour


def parse_name(text):
    # Strong patterns first: "nama saya Ani" must win over an earlier
    # weak "saya mau ..." in the same utterance.
    for pattern in (r"(?:nama saya|atas nama|my name is)\s+([A-Za-z][A-Za-z ]{1,30})",
                    r"(?:i am|i'm|saya)\s+([A-Za-z][A-Za-z ]{1,30})"):
        for m in re.finditer(pattern, text, re.IGNORECASE):
            name = re.split(r"\b(?:mau|ingin|want|besok|tomorrow|jam|at|untuk|for)\b",
                            m[1], flags=re.IGNORECASE)[0].strip(" .,")
            if name and name.lower() not in ("mau", "ingin", "want"):
                return name.title()
    return None


class Agent:
    """One instance per call. Stages: service -> name -> when -> confirm."""

    def __init__(self, config=None, calendar=None, llm=None, today=None,
                 caller_phone=None):
        self.config = config or load_config()
        self.calendar = calendar or Calendar(self.config)
        self.llm = llm
        self.today = today or date.today()
        self.caller_phone = caller_phone
        self.lang = "id"
        self.stage = "service"
        self.service = None
        self.name = None
        self.when = None  # (date, hour)
        self.history = []
        self.interruptions = 0

    # -- helpers ---------------------------------------------------------
    def _svc(self):
        return next(s for s in self.config["services"] if s["id"] == self.service)

    def _fmt_when(self, d, hour):
        if self.lang == "en":
            return d.strftime("%A, %d %B %Y") + f" at {hour:02d}:00"
        days = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
        return f"{days[d.weekday()]}, {d.strftime('%d-%m-%Y')} jam {hour:02d}:00"

    def _price(self, svc):
        return f"Rp{svc['price_idr']:,}".replace(",", ".")

    def _say(self, id_text, en_text, **kw):
        return Reply(id_text if self.lang == "id" else en_text, **kw)

    def greeting(self):
        name = self.config["name"]
        return (f"Halo, selamat datang di {name}. Saya Sapa, asisten suara kami. "
                "Saya bisa membantu membuat janji temu. Layanan apa yang Anda "
                "butuhkan: konsultasi umum, periksa gigi, atau fisioterapi? "
                f"(Hello, welcome to {name}. I can book your appointment in "
                "Bahasa Indonesia or English.)")

    # -- main turn -------------------------------------------------------
    def handle(self, text):
        text = (text or "").strip()
        self.history.append({"caller": text})
        if not text:
            return self._say("Maaf, saya tidak mendengar. Bisa diulangi?",
                             "Sorry, I didn't catch that. Could you repeat?")
        self.lang = detect_lang(text, self.lang)
        low = text.lower()
        words = set(re.findall(r"[a-z']+", low))

        if any(w in low for w in HUMAN_WORDS):
            self.stage = "done"
            return self._say(
                "Baik, saya sambungkan ke staf kami. Ringkasan percakapan ini "
                "saya kirim ke tim. Mohon tunggu sebentar.",
                "Of course, I'll connect you to our staff and pass along a "
                "summary of this call. One moment please.",
                done=True, action="handoff")

        if any(w in low for w in ["harga", "berapa", "price", "cost", "how much"]):
            svc = self._match_service(low) or (self._svc() if self.service else None)
            if svc:
                return self._say(
                    f"Biaya {svc['name_id']} adalah {self._price(svc)}. "
                    "Mau saya buatkan janji?",
                    f"{svc['name_en'].title()} costs {self._price(svc)}. "
                    "Shall I book it for you?")
            listing = ", ".join(
                f"{s['name_id']} {self._price(s)}" for s in self.config["services"])
            return self._say(f"Daftar harga kami: {listing}. Layanan mana yang Anda mau?",
                             f"Our prices: {listing}. Which service would you like?")

        # Caller changes mind mid-flow (interruption / correction).
        new_service = self._match_service(low)
        if (new_service and self.service and new_service["id"] != self.service
                and self.stage in ("name", "when", "confirm")):
            self.interruptions += 1
            self.service, self.when = new_service["id"], None
            self.stage = "when" if self.name else "name"
            return self._say(
                f"Baik, saya ganti ke {new_service['name_id']}. " + self._next_question_id(),
                f"No problem, switching to {new_service['name_en']}. " + self._next_question_en())

        if self.stage == "service":
            if new_service:
                self.service = new_service["id"]
                self.name = self.name or parse_name(text)
                d, h = parse_datetime(text, self.today)
                if d and h is not None:
                    self.when = (d, h)
                self.stage = "name" if not self.name else ("when" if not self.when else "confirm")
                return self._advance()
            return self._off_script(text)

        if self.stage == "name":
            self.name = parse_name(text) or self._bare_name(text)
            if not self.name:
                return self._say("Boleh saya tahu nama Anda untuk janji ini?",
                                 "May I have your name for the booking?")
            d, h = parse_datetime(text, self.today)
            if d and h is not None:
                self.when = (d, h)
            self.stage = "when" if not self.when else "confirm"
            return self._advance()

        if self.stage == "when":
            d, h = parse_datetime(text, self.today)
            if d and h is None and self.when:
                d, h = d, self.when[1]
            if h is not None and d is None and self.when:
                d = self.when[0]
            if not d or h is None:
                return self._say(
                    "Kapan Anda ingin datang? Misalnya: besok jam 10 pagi. "
                    "Kami buka Senin sampai Sabtu jam 09:00 sampai 17:00.",
                    "When would you like to come? For example: tomorrow at 10am. "
                    "We are open Monday to Saturday, 9am to 5pm.")
            self.when = (d, h)
            self.stage = "confirm"
            return self._advance()

        if self.stage == "confirm":
            if words & YES_WORDS and not (words & {"tidak", "no", "batal", "cancel"}):
                return self._book()
            d, h = parse_datetime(text, self.today)
            if d or h is not None:  # caller reschedules instead of confirming
                self.interruptions += 1
                old_d, old_h = self.when
                self.when = (d or old_d, h if h is not None else old_h)
                return self._advance()
            if words & NO_WORDS:
                self.stage, self.when = "when", None
                return self._say("Baik, kita ubah. Kapan waktu yang lebih cocok?",
                                 "Okay, let's change it. What time works better?")
            return self._advance()

        return self._off_script(text)

    # -- stage machinery -------------------------------------------------
    def _match_service(self, low):
        # Longest keyword wins: "dental check-up" -> gigi, not konsultasi.
        best, best_len = None, 0
        for svc in self.config["services"]:
            for k in svc["keywords"]:
                if k in low and len(k) > best_len:
                    best, best_len = svc, len(k)
        return best

    def _bare_name(self, text):
        cleaned = re.sub(r"[^A-Za-z ]", "", text).strip()
        parts = cleaned.split()
        if 1 <= len(parts) <= 4 and not (set(p.lower() for p in parts) & (ID_WORDS | EN_WORDS)):
            return cleaned.title()
        return None

    def _next_question_id(self):
        return ("Boleh saya tahu nama Anda?" if not self.name else
                "Kapan Anda ingin datang? Misalnya besok jam 10 pagi.")

    def _next_question_en(self):
        return ("May I have your name?" if not self.name else
                "When would you like to come? For example, tomorrow at 10am.")

    def _advance(self):
        if self.stage == "name":
            return self._say(
                f"Baik, {self._svc()['name_id']}. Boleh saya tahu nama Anda?",
                f"Great, {self._svc()['name_en']}. May I have your name?")
        if self.stage == "when":
            return self._say(
                f"Terima kasih, {self.name}. Kapan Anda ingin datang? "
                "Misalnya: besok jam 10 pagi.",
                f"Thank you, {self.name}. When would you like to come? "
                "For example: tomorrow at 10am.")
        if self.stage == "confirm":
            d, h = self.when
            if d < self.today or (d == self.today and h <= datetime.now().hour
                                   and self.today == date.today()):
                self.stage, self.when = "when", None
                return self._say("Maaf, waktu itu sudah lewat. Pilih waktu lain ya?",
                                 "Sorry, that time has passed. Please pick another time.")
            if not self.calendar.is_open(d, h):
                alts = self.calendar.alternatives(d, h)
                self.when = alts[0] if alts else None
                offer = self._fmt_when(*alts[0]) if alts else "-"
                return self._say(
                    f"Maaf, kami tutup pada waktu itu. Slot terdekat: {offer}. Cocok?",
                    f"Sorry, we're closed then. Nearest slot: {offer}. Does that work?")
            if not self.calendar.is_free(d, h):
                alts = self.calendar.alternatives(d, h)
                self.when = alts[0]
                offer = ", ".join(self._fmt_when(a_d, a_h) for a_d, a_h in alts)
                return self._say(
                    f"Maaf, {self._fmt_when(d, h)} sudah terisi. "
                    f"Slot kosong terdekat: {offer}. Saya ambilkan yang pertama?",
                    f"Sorry, {self._fmt_when(d, h)} is taken. Nearest free "
                    f"slots: {offer}. Shall I take the first one?")
            svc = self._svc()
            return self._say(
                f"Saya konfirmasi: {svc['name_id']} untuk {self.name}, "
                f"{self._fmt_when(d, h)}, biaya {self._price(svc)}. Benar?",
                f"Confirming: {svc['name_en']} for {self.name}, "
                f"{self._fmt_when(d, h)}, {self._price(svc)}. Is that right?")
        return self._off_script("")

    def _book(self):
        d, h = self.when
        if not self.calendar.is_free(d, h):  # raced by another caller
            self.stage = "confirm"
            return self._advance()
        booking = self.calendar.book(self.service, d, h, self.name,
                                     self.caller_phone)
        self.stage = "done"
        svc = self._svc()
        summary = self.owner_summary(booking)
        return Reply(
            (f"Selesai! Janji {svc['name_id']} untuk {self.name} pada "
             f"{self._fmt_when(d, h)} sudah tercatat, kode {booking['reference']}. "
             "Kami kirim pengingat sebelum jadwal. Terima kasih sudah menelepon!"
             if self.lang == "id" else
             f"Done! Your {svc['name_en']} for {self.name} on "
             f"{self._fmt_when(d, h)} is booked, reference {booking['reference']}. "
             "We'll send a reminder before your visit. Thanks for calling!"),
            done=True, action="booked", booking={**booking, "owner_summary": summary})

    def owner_summary(self, booking):
        """WhatsApp-ready summary the owner receives after the call."""
        svc = next(s for s in self.config["services"] if s["id"] == booking["service"])
        return (f"[HaloBisnis] Janji baru {booking['reference']}: "
                f"{svc['name_id']} — {booking['name']}, {booking['date']} "
                f"{booking['time']}, {self._price(svc)}"
                + (f", telp {booking['phone']}" if booking.get("phone") else ""))

    def _off_script(self, text):
        if self.llm is not None and text:
            system = (
                f"You are Sapa, the friendly voice receptionist for "
                f"{self.config['name']}, an Indonesian clinic. Reply in the "
                f"caller's language (Bahasa Indonesia or English), max 2 short "
                f"spoken sentences. Services: "
                + ", ".join(s["name_id"] for s in self.config["services"])
                + ". Open Mon-Sat 09:00-17:00. Never give medical advice; "
                  "offer to book an appointment or connect staff instead.")
            answer = self.llm.complete(system, text)
            if answer:
                return Reply(answer)
        return self._say(
            "Saya bisa membantu membuat janji konsultasi umum, periksa gigi, "
            "atau fisioterapi, dan memberi info harga. Anda mau yang mana? "
            "Untuk keluhan medis, dokter kami yang akan memeriksa langsung.",
            "I can book a general consultation, dental check-up, or "
            "physiotherapy, and share prices. Which would you like? "
            "For medical concerns, our doctor will examine you in person.")


def simulate(turns, config=None, calendar=None, llm=None, today=None,
             caller_phone=None):
    """Run a scripted call headlessly; returns transcript + final state."""
    agent = Agent(config, calendar, llm, today, caller_phone)
    transcript = [{"speaker": "agent", "text": agent.greeting()}]
    last = None
    for turn in turns:
        transcript.append({"speaker": "caller", "text": turn})
        last = agent.handle(turn)
        transcript.append({"speaker": "agent", "text": last.text})
        if last.done:
            break
    return {"transcript": transcript,
            "action": last.action if last else None,
            "booking": last.booking if last else None,
            "interruptions": agent.interruptions,
            "lang": agent.lang}
