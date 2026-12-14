"""Headless simulated-call demo (no Twilio account needed).

Usage: python3 scripts/demo.py [--llm-check]
Prints two full call transcripts (Bahasa Indonesia with a slot conflict
+ change of mind, then English) and the owner summaries.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from agent import Calendar, load_config, simulate  # noqa: E402


def show(title, turns, calendar, phone):
    print(f"\n=== {title} ===")
    result = simulate(turns, load_config(), calendar, caller_phone=phone)
    for line in result["transcript"]:
        who = "📞 Caller" if line["speaker"] == "caller" else "🤖 Sapa  "
        print(f"{who}: {line['text']}")
    if result["booking"]:
        print("📲 Owner summary:", result["booking"]["owner_summary"])
    print(f"action={result['action']} interruptions={result['interruptions']}")
    return result


def main():
    calendar = Calendar(load_config())
    show("Call 1 — Bahasa Indonesia: conflict + change of mind", [
        "Halo, saya mau periksa gigi besok jam 10 pagi, nama saya Budi Santoso",
        "Eh tunggu, ganti fisioterapi saja",
        "Besok jam 2 siang saja",
        "Ya, benar",
    ], calendar, "+6281200000000")
    show("Call 2 — English: one-shot booking", [
        "Hi, I want to book a dental check-up tomorrow at 3pm, my name is Sarah",
        "Yes, please confirm",
    ], calendar, "+14155550123")
    show("Call 3 — price + human handoff", [
        "Berapa harga konsultasi umum?",
        "Tolong sambungkan ke operator",
    ], calendar, "+6281300000000")

    if "--llm-check" in sys.argv:
        os.environ["BRAIN"] = "llm"
        from llm import get_provider
        provider = get_provider()
        if provider is None:
            print("\nLLM check: no key available, deterministic brain only.")
        else:
            answer = provider.complete(
                "You are a clinic voice receptionist. One short sentence.",
                "Apakah klinik buka hari Minggu?")
            print("\nLLM check (jerouter chain):",
                  answer if answer else "provider unreachable, fallback OK")


if __name__ == "__main__":
    main()
