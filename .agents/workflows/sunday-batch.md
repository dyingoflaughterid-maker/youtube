---
description: Run the unattended weekly 56-video Comedy-Horror Roblox YouTube Shorts batch enforcing both YouTube Monetization Guardrails (Anti-Repetition via used_hooks.json + 100% Copyright-Safe Audio via assets/audio/royalty_free/ or procedural synthesis), cinematic 1080x1920 @ 30fps 8-12 Mbps rendering, Whisper captions, strict validation + auto-retry, GitHub Release batch-XXX, queue.json + state.json.
---

# `/sunday-batch` — Cinematic 56-Video Pipeline (With Monetization Guardrails)

Read and strictly enforce `.agents/skills/roblox-comedy-horror-shorts/SKILL.md` for every single Short.
Repository root: `/home/antigravity/dyingoflaughterid-maker/youtube`.

## Step 1: Read `state.json` & `used_hooks.json`
1. Read `state.json` at repository root:
   - `batch_num = (last_story_number // 7) + 1`
   - `batch_id = batch_{batch_num:03d}` · `release_tag = batch-{batch_num:03d}`
   - Stories: `last_story_number + 1` .. `last_story_number + 7` (7 stories × 8 parts = **56 Shorts**).
   - Daily schedule: `last_scheduled_date + 1 day` .. `+ 56 days` at `publish_time_utc` (`13:30:00Z` = 7:00 PM IST).
2. Read `used_hooks.json` to load every previously used opening line, hook style, and forbidden cliché opener.
3. Create `output/<batch_id>/`.

## Step 2: Script 7 Distinct Original Stories (Anti-Repetition Guardrail)
Design **7 completely distinct Comedy-Horror Roblox stories × 8 parts (56 Shorts)**:
- **Unique Hooks (Mandatory):** Rotate hook styles (`cold_open_dialogue`, `mid_action_panic`, `bizarre_discovery`, `ironic_narrator_joke`, `sudden_sound_cue`, `character_confession`, `countdown_tension`, `absurd_bet`) so **no two parts in a row and no two stories reuse an opening structure, cliché phrase, or hook** already in `used_hooks.json`.
- **Distinct Worlds, Casts & Camera Angles:** All 7 stories MUST have different Roblox settings, distinct character seed outfits/silhouettes, rotated expressive voice profiles, and varied camera angles (`wide_establishing`, `low_angle_closeup`, `ots_pov`, `dutch_tilt`, `handheld_horror`) across their 5–6 scenes.
- **Word Budget & Acting Markers:** Strictly **under 120 spoken words per Short** (target 95–115 words) with expressive voice-acting markers (`[whispering]`, `[panicked]`, `[deadpan]`, `[laughing]`, `[screaming]`). Parts 1–7 end on sharp cliffhangers; Part 8 delivers the payoff.
- **Copyright-Safe Audio Manifest:** For every Short in `batch_metadata.json`, explicitly record `audio_sources` referencing **ONLY** verified CC0 files in `assets/audio/royalty_free/` or locally synthesized `procedural://...` tracks.
- Save `output/<batch_id>/batch_bible.md`, `output/<batch_id>/batch_specs.json`, and `output/<batch_id>/batch_metadata.json`.

## Step 3: Render All 56 Cinematic Shorts + Strict Validation & Auto-Retry
Run:
```bash
~/.roblox-shorts-venv/bin/python3 scripts/cinematic_renderer.py --batch-spec output/<batch_id>/batch_specs.json --out-dir output/<batch_id>
```
`cinematic_renderer.py` enforces on every single Short:
- Anti-repetition hook check against `used_hooks.json` (aborts on duplicate/cliché hooks and logs new hooks).
- Copyright-safe audio check (aborts immediately if any audio track is outside `assets/audio/royalty_free/` and not `procedural://`).
- Movie-grade 9:16 `1080×1920` plates + varied camera angles (including Dutch tilt, low-angle horror, OTS POV, wide establishing).
- Expressive rotated TTS (ElevenLabs → OpenAI `tts-1-hd` → Kokoro-82M) + Whisper word-by-word yellow/white ASS subtitles.
- Smooth 2×-supersampled 30fps `8–12 Mbps` FFmpeg Ken Burns + `xfade` & RGB glitch-scare transitions + `-6 dB` voice / `-18 dB` ambient / `-9 dB` SFX audio mix.
- Strict `ffprobe`, `duration >= 40s`, `silencedetect`, `blackdetect`, and `freezedetect` validation with automatic retry (up to 3×).

## Step 4: Pre-Publish Monetization & Copyright Audit, Release, Queue & Push
Run:
```bash
python3 scripts/publish_batch.py
```
`publish_batch.py` blocks publishing unless ALL 56 Shorts pass:
1. **100% Copyright-Safe Audio Audit:** Verifies every audio track in every Short comes exclusively from `assets/audio/royalty_free/` (verified in `LICENSE_MANIFEST.json`) or `procedural://` — aborts immediately if any unverified audio source is detected.
2. **Anti-Repetition & Diversity Audit:** Verifies unique opening hooks (no duplicates inside the batch or against `used_hooks.json`), 7 distinct settings across the 7 stories, and rotated expressive voice profiles.
3. **Strict Media Quality Audit:** `1080×1920 @ 30fps`, `8–12 Mbps`, `duration >= 40s`, zero silent gaps, zero visual glitches.

Once all audits pass, `publish_batch.py` uploads all 56 `.mp4` assets to GitHub Release `batch-XXX`, appends all 56 daily slots (`sent: false`) to `queue.json`, updates `state.json` (`+7` stories, `+56` days) and `used_hooks.json`, commits, and pushes to `main`.
