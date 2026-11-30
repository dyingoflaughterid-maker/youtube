# Comedy-Horror Roblox YouTube Shorts Pipeline (Cinematic 56-Video Weekly Batch + Daily 8-Video Scheduler)

Automated YouTube Shorts pipeline generating **56 studio-grade vertical Shorts** per weekly batch (**7 complete Comedy-Horror Roblox stories × 8 connected parts each**), rendered unattended with smooth Ken Burns motion, expressive TTS, Whisper word-by-word captions, and strict automated QA, hosted on GitHub Releases (`batch-XXX`), queued in `queue.json`, and dripped **8 videos per day** to **Make.com**.

## Upgraded Cinematic Standards (`.agents/skills/roblox-comedy-horror-shorts/SKILL.md`)

- **Scripting:** Punchy `<120`-word dialogue with expressive acting markers (`[whispering]`, `[panicked]`, `[deadpan]`, `[laughing]`) and **5–6 fast scene cuts** per 45–58s Short (Parts 1–7 end on cliffhangers; Part 8 delivers the payoff).
- **Visuals (9:16 `1080×1920`):** Movie-grade 3D Roblox prompts with locked character seed sheets and exaggerated facial expressions (OpenAI `gpt-image-1` / `dall-e-3` when `OPENAI_API_KEY` is configured, plus 2×-supersampled volumetric-lit local 3-layer plates offline).
- **Voice & Captions:** Expressive TTS chain (**ElevenLabs** → **OpenAI `tts-1-hd`** → **Kokoro-82M**), aligned with **Whisper (`faster-whisper`)** for frame-accurate centered word-by-word active yellow/white ASS subtitles.
- **Motion, Transitions & Audio Mix:** 2×-supersampled smooth FFmpeg `zoompan` Ken Burns + handheld horror sway, `xfade` cross-fades & RGB-glitch scares, `1080×1920 @ 30fps` at `8–12 Mbps` H.264 / `192k` AAC, mastered at `-6 dB` voice / `-18 dB` ambient horror / `-9 dB` SFX.
- **Strict Validation + Auto-Retry:** Automatically checks `ffprobe` specs, `duration >= 40s`, bitrate, silent gaps (`silencedetect`), and blackout/freeze glitches (`blackdetect` / `freezedetect`), auto-retrying any failing part up to 3 times.

## Repository Layout

- `.agents/skills/roblox-comedy-horror-shorts/SKILL.md` — Locked production standards for all Shorts.
- `.agents/workflows/sunday-batch.md` — Reusable `/sunday-batch` weekly automation workflow.
- `scripts/cinematic_renderer.py` — End-to-end 1080×1920 30fps cinematic renderer, Whisper captioner, audio mixer, and strict validator.
- `scripts/publish_batch.py` / `scripts/publish_batch_to_queue.py` — Validates all 56 MP4s, uploads assets to GitHub Release `batch-XXX`, appends 56 daily slots to `queue.json`, advances `state.json`, and pushes to `main`.
- `state.json` & `queue.json` — Batch counter, daily publish schedule (`13:30:00Z` = 7:00 PM IST), and pending Make.com queue.
- `.github/workflows/daily-schedule.yml` — Runs daily at `06:00 UTC` (plus `workflow_dispatch`), sending 8 unsent videos/day to Make.com (3s delay) and marking `sent: true`.
- `.github/workflows/upload-release-batch.yml` — Automatically attaches staged batch assets to GitHub Releases and cleans up temporary staging branches.
