import json
import os
import struct
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from agent import Agent, Calendar, load_config, parse_datetime, simulate  # noqa: E402
import server  # noqa: E402

CONFIG = load_config()
TODAY = date(2026, 12, 14)  # Monday; tomorrow = Tuesday (open)


def fresh():
    return Calendar(CONFIG)


class TestBookingFlows(unittest.TestCase):
    def test_indonesian_happy_path_books(self):
        r = simulate(["Saya mau periksa gigi",
                      "Nama saya Budi Santoso",
                      "Besok jam 2 siang",
                      "Ya, benar"], CONFIG, fresh(), today=TODAY,
                     caller_phone="+6281200000000")
        self.assertEqual(r["action"], "booked")
        self.assertEqual(r["booking"]["service"], "periksa-gigi")
        self.assertEqual(r["booking"]["time"], "14:00")
        self.assertEqual(r["booking"]["name"], "Budi Santoso")
        self.assertIn("HB-", r["booking"]["owner_summary"])

    def test_english_happy_path_books(self):
        r = simulate(["Hi, I want to book a dental check-up tomorrow at 3pm, "
                      "my name is Sarah",
                      "Yes, please confirm"], CONFIG, fresh(), today=TODAY)
        self.assertEqual(r["action"], "booked")
        self.assertEqual(r["booking"]["service"], "periksa-gigi")
        self.assertEqual(r["lang"], "en")
        self.assertEqual(r["booking"]["time"], "15:00")

    def test_one_shot_utterance(self):
        r = simulate(["Saya Budi, mau konsultasi umum besok jam 9 pagi", "Ya"],
                     CONFIG, fresh(), today=TODAY)
        self.assertEqual(r["action"], "booked")
        self.assertEqual(r["booking"]["time"], "09:00")

    def test_conflict_offers_alternative_then_books(self):
        # Seed booking occupies tomorrow 10:00 (periksa gigi).
        r = simulate(["Saya mau periksa gigi besok jam 10 pagi, nama saya Ani",
                      "Ya, ambil yang pertama"], CONFIG, fresh(), today=TODAY)
        texts = " ".join(t["text"] for t in r["transcript"])
        self.assertIn("sudah terisi", texts)
        self.assertEqual(r["action"], "booked")
        self.assertEqual(r["booking"]["time"], "11:00")

    def test_change_of_mind_interruption(self):
        r = simulate(["Saya mau periksa gigi", "Nama saya Rina",
                      "Eh, ganti fisioterapi saja",
                      "Besok jam 1 siang", "Ya benar"],
                     CONFIG, fresh(), today=TODAY)
        self.assertGreaterEqual(r["interruptions"], 1)
        self.assertEqual(r["booking"]["service"], "fisioterapi")
        self.assertEqual(r["booking"]["time"], "13:00")

    def test_reschedule_at_confirmation(self):
        r = simulate(["Mau konsultasi umum, nama saya Dedi, besok jam 9 pagi",
                      "Tidak, jam 4 sore saja", "Ya"],
                     CONFIG, fresh(), today=TODAY)
        self.assertEqual(r["action"], "booked")
        self.assertEqual(r["booking"]["time"], "16:00")

    def test_price_question_mid_flow(self):
        agent = Agent(CONFIG, fresh(), today=TODAY)
        reply = agent.handle("Berapa harga periksa gigi?")
        self.assertIn("Rp200.000", reply.text)

    def test_human_handoff(self):
        r = simulate(["Tolong sambungkan ke operator"], CONFIG, fresh(),
                     today=TODAY)
        self.assertEqual(r["action"], "handoff")

    def test_off_script_no_medical_advice(self):
        agent = Agent(CONFIG, fresh(), today=TODAY)
        reply = agent.handle("Kepala saya pusing, obat apa yang bagus?")
        self.assertIn("dokter", reply.text.lower())
        self.assertFalse(reply.done)

    def test_sunday_closed_offers_monday(self):
        sunday = TODAY + timedelta(days=6)
        self.assertEqual(sunday.weekday(), 6)
        r = simulate([f"Mau konsultasi umum, nama saya Eko, "
                      f"{sunday.isoformat()} jam 10", "Ya"],
                     CONFIG, fresh(), today=TODAY)
        self.assertEqual(r["action"], "booked")
        self.assertNotEqual(r["booking"]["date"], sunday.isoformat())


class TestParsing(unittest.TestCase):
    def test_parse_variants(self):
        self.assertEqual(parse_datetime("besok jam 10 pagi", TODAY),
                         (TODAY + timedelta(days=1), 10))
        self.assertEqual(parse_datetime("tomorrow at 2pm", TODAY),
                         (TODAY + timedelta(days=1), 14))
        self.assertEqual(parse_datetime("hari jumat jam 9", TODAY)[1], 9)
        self.assertEqual(parse_datetime("20 desember jam 11", TODAY),
                         (date(2026, 12, 20), 11))


class TestTwilioSurface(unittest.TestCase):
    def test_twiml_relay(self):
        xml = server.twiml_relay("wss://example.test/relay")
        self.assertIn("<ConversationRelay", xml)
        self.assertIn("wss://example.test/relay", xml)

    def test_twiml_gather_escapes(self):
        xml = server.twiml_gather("Halo <b> & bye")
        self.assertIn("<Gather", xml)
        self.assertNotIn("<b>", xml)

    def test_relay_protocol_prompt_and_end(self):
        agent = Agent(CONFIG, fresh(), today=TODAY)
        out = server.handle_relay_message(
            agent, {"type": "setup", "from": "+6281200000000"})
        self.assertEqual(out, [])
        out = server.handle_relay_message(agent, {
            "type": "prompt", "last": True,
            "voicePrompt": "Saya Budi, mau periksa gigi besok jam 2 siang"})
        self.assertEqual(out[0]["type"], "text")
        out = server.handle_relay_message(agent, {
            "type": "prompt", "last": True, "voicePrompt": "Ya benar"})
        self.assertEqual(out[-1]["type"], "end")
        self.assertIn("booked", out[-1]["handoffData"])

    def test_relay_partial_prompt_ignored_and_dtmf_handoff(self):
        agent = Agent(CONFIG, fresh(), today=TODAY)
        self.assertEqual(server.handle_relay_message(
            agent, {"type": "prompt", "last": False, "voicePrompt": "halo"}), [])
        out = server.handle_relay_message(agent, {"type": "dtmf", "digit": "0"})
        self.assertEqual(out[-1]["type"], "end")

    def test_ws_frame_roundtrip_masked(self):
        payload = json.dumps({"type": "prompt"}).encode()
        mask = b"\x01\x02\x03\x04"
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        frame = bytes([0x81, 0x80 | len(payload)]) + mask + masked
        opcode, decoded, consumed = server.ws_decode_frame(frame)
        self.assertEqual((opcode, decoded, consumed), (1, payload, len(frame)))
        encoded = server.ws_encode("halo")
        self.assertEqual(server.ws_decode_frame(encoded)[1], b"halo")
        long_payload = b"x" * 300
        frame = bytes([0x81, 0x7E]) + struct.pack(">H", 300) + long_payload
        self.assertEqual(server.ws_decode_frame(frame)[1], long_payload)


if __name__ == "__main__":
    unittest.main(verbosity=2)
