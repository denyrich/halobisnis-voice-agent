# Demo — simulated call transcripts + video script

Run: `python3 scripts/demo.py` (headless, no Twilio account). Verified
2026-12-14: 3 calls, all booked/handoff as scripted. The Devpost video
(<3 min, public YouTube, live call in first 10–15 s) is recorded after the
real Twilio number is wired — script below.

## Call 1 — Bahasa Indonesia: slot conflict + change of mind

> 🤖 Halo, selamat datang di Klinik Sehat Palembang… Layanan apa yang Anda
> butuhkan: konsultasi umum, periksa gigi, atau fisioterapi?
> 📞 Halo, saya mau periksa gigi besok jam 10 pagi, nama saya Budi Santoso
> 🤖 Maaf, jam 10:00 sudah terisi. Slot kosong terdekat: 11:00, 12:00, 13:00…
> 📞 Eh tunggu, ganti fisioterapi saja
> 🤖 Baik, saya ganti ke fisioterapi. Kapan Anda ingin datang?
> 📞 Besok jam 2 siang saja
> 🤖 Saya konfirmasi: fisioterapi untuk Budi Santoso, besok jam 14:00, Rp250.000. Benar?
> 📞 Ya, benar
> 🤖 Selesai! …kode HB-0002. Kami kirim pengingat sebelum jadwal.
> 📲 Owner: `[HaloBisnis] Janji baru HB-0002: fisioterapi — Budi Santoso, 14:00, Rp250.000`

## Call 2 — English one-shot

> 📞 Hi, I want to book a dental check-up tomorrow at 3pm, my name is Sarah
> 🤖 Confirming: dental check-up for Sarah, tomorrow at 15:00, Rp200.000. Is that right?
> 📞 Yes, please confirm → 🤖 Done! …reference HB-0003.

## Call 3 — price + human handoff

> 📞 Berapa harga konsultasi umum? → 🤖 Rp150.000. Mau saya buatkan janji?
> 📞 Tolong sambungkan ke operator → 🤖 Baik, saya sambungkan ke staf kami…

## Video script (<3:00, record after number is live)

- 0:00–0:15 Live call on speaker: dial number, Sapa greets bilingually.
- 0:15–1:00 Indonesian booking with conflict + change of mind (Call 1).
- 1:00–1:30 English booking (Call 2) — code-switching point.
- 1:30–2:00 Owner summary + `/bookings` on screen; architecture diagram.
- 2:00–2:40 Problem/impact: missed calls = lost revenue for Indonesian SMBs;
  config-driven (clinic today, salon/workshop tomorrow).
- 2:40–3:00 Close: number on screen, invite judges to call.
