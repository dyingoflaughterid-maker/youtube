---
description: Run the unattended weekly 56-video Comedy-Horror Roblox YouTube Shorts batch using the upgraded cinematic roblox-comedy-horror-shorts pipeline (1080x1920 @ 30fps, 8-12 Mbps, ElevenLabs/OpenAI/Kokoro TTS, Whisper word-by-word captions, smooth Ken Burns + glitch transitions, strict validation + auto-retry, GitHub Release batch-XXX, queue.json + state.json).
---

# `/sunday-batch` — Upgraded Cinematic 56-Video Comedy-Horror Roblox Shorts Pipeline

Read and strictly enforce `.agents/skills/roblox-comedy-horror-shorts/SKILL.md` for every single video.
Repository root: `/home/antigravity/dyingoflaughterid-maker/youtube`.

## Step 1: Read `state.json` & Compute Batch Identity
1. Read `state.json` at repository root:
   - `batch_num = (last_story_number // 7) + 1`
   - `batch_id = batch_{batch_num:03d}`
   - `release_tag = batch-{batch_num:03d}`
   - Stories: `last_story_number + 1` through `last_story_number + 7` (7 stories × 8 parts = **56 Shorts**).
   - Daily schedule: `last_scheduled_date + 1 day` through `last_scheduled_date + 56 days` at `publish_time_utc` (`13:30:00Z` = 7:00 PM IST).
2. Create `output/<batch_id>/`.

## Step 2: Script 7 Connected 8-Part Stories (56 Punchy `<120`-Word Scripts)
For each of the 7 stories:
- Define a locked **character seed sheet** (consistent visual descriptions reused verbatim across every scene prompt) and a unique Roblox Comedy-Horror world rule.
- Write 8 connected Shorts (**Parts 1–7 end on sharp cliffhangers; Part 8 delivers the payoff**).
- Strictly enforce **under 120 spoken words per Short** (target 95–115 words), include expressive acting cues (`[whispering]`, `[panicked]`, `[deadpan]`, `[laughing]`), and structure **5–6 fast scene cuts** per Short with movie-grade 9:16 3D Roblox prompts specifying exaggerated facial expressions and volumetric horror-comedy lighting.
- Save `output/<batch_id>/batch_bible.md` and `output/<batch_id>/batch_specs.json` (input spec for `scripts/cinematic_renderer.py`) + `output/<batch_id>/batch_metadata.json`.

## Step 3: Render All 56 Cinematic Shorts Unattended + Strict Validation
Run `scripts/cinematic_renderer.py` (which reads `OpenMontage/.env` + environment keys automatically):
```bash
~/.roblox-shorts-venv/bin/python3 scripts/cinematic_renderer.py --batch-spec output/<batch_id>/batch_specs.json --out-dir output/<batch_id>
```
For every part, `cinematic_renderer.py` automatically executes:
1. **Cinematic 9:16 Scene Plates (`1080×1920`):** Generates movie-grade 3D Roblox visuals via OpenAI image API when `OPENAI_API_KEY` is configured, or high-precision 2×-supersampled volumetric-lit local 9:16 plates when offline.
2. **Expressive TTS:** Uses ElevenLabs (`ELEVENLABS_API_KEY`) → OpenAI `tts-1-hd` (`OPENAI_API_KEY`, `onyx`/`alloy`) → Kokoro-82M neural TTS (expressive local fallback).
3. **Whisper Word-by-Word Active Subtitles:** Aligns every spoken word with `faster-whisper` (`word_timestamps=True`) and generates centered multi-colored (bold white + active bright yellow `#FFE14D`) `.ass` karaoke subtitles burned cleanly at 30 fps.
4. **Smooth Motion, Transitions & Audio Mix (FFmpeg):**
   - 2×-supersampled smooth `zoompan` Ken Burns motion & subtle handheld horror sway (`1080×1920 @ 30fps`, `8–12 Mbps` H.264 High Profile, `192k` AAC).
   - Smooth `xfade` cross-fades + sudden cinematic RGB-glitch scare cuts on horror beats.
   - Clean audio mix: voice at `-6 dB`, ambient comedy-horror score at `-18 dB`, impact/jumpscare SFX at `-9 dB`, soft-limited against clipping.
5. **Strict Local Validation + Auto-Retry (up to 3×):** Validates `duration >= 40s` (`45–58s` target), `1080×1920 @ 30fps`, bitrate `>= 7.5 Mbps`, zero silent gaps (`silencedetect`), and zero black/frozen visual glitches (`blackdetect`/`freezedetect`). Automatically re-renders any failing part.

## Step 4: Validate, Upload Release, Queue 56 Videos, Update `state.json` & Push
Run:
```bash
python3 scripts/publish_batch.py
```
`publish_batch.py` runs strict `ffprobe` + silence/glitch validation across all 56 `.mp4` files before uploading them to GitHub Release `batch-XXX` (directly via `gh release upload` or automatically via `staging/batch-XXX` + `.github/workflows/upload-release-batch.yml`), appends all 56 public `download_url` records (`sent: false`, spaced 1 day apart) to `queue.json`, advances `state.json` (`+7` stories, `+56` days), commits `state.json` + `queue.json`, and pushes to `main`.

## Step 5: Report Summary
Output the GitHub Release URL, validation metrics (min/max/avg duration & bitrate), updated `state.json`, and the 7-story schedule table.
