---
description: Run the unattended weekly 56-video Shorts + 7 auto-stitched 16:9 Full Story compilations batch enforcing YouTube Monetization Guardrails (used_hooks.json + 100% copyright-safe audio), Viral Retention Rules (0-3s mid-action hooks, silenceremove 1.05x-1.10x, 30-50s runtime, seamless loops, comment triggers with no generic CTAs, 2-4 word active captions, 3-5 hashtags), AND Automated Growth Features (recurring characters.json cast, 3s FFmpeg visual pattern interrupts + 0.3s pre-punchline music mute beat, hidden visual easter eggs, and auto-stitched 16:9 Full Story compilations queued 1 day after Part 8 without changing GitHub Actions or Make.com).
---

# `/sunday-batch` — Viral Retention, Growth & Full-Story 63-Video Weekly Pipeline

Read and strictly enforce `.agents/skills/roblox-comedy-horror-shorts/SKILL.md` and `characters.json` for every Short and Full Story compilation.
Repository root: `/home/antigravity/dyingoflaughterid-maker/youtube`.

## Step 1: Read `state.json`, `used_hooks.json` & `characters.json`
1. Read `state.json` at repository root:
   - `batch_num = (last_story_number // 7) + 1`, `batch_id = batch_{batch_num:03d}`, `release_tag = batch-{batch_num:03d}`
   - Stories: `last_story_number + 1` .. `last_story_number + 7` (7 stories × 8 parts = **56 vertical Shorts** + **7 auto-stitched 16:9 Full Story compilations** = **63 videos** on Release `batch-XXX`).
   - Shorts daily schedule: `last_scheduled_date + 1 day` .. `+ 56 days` at `publish_time_utc` (`13:30:00Z` = 7:00 PM IST).
   - Full Story schedule: each `story_XXX_full.mp4` automatically publishes **1 day after Part 8 of that story goes live**.
2. Read `used_hooks.json` to forbid repeating any past hook, opening structure, or cliché starter.
3. Read `characters.json` to anchor every story with our 3 recurring cast members (**Bloop** the clueless noob, **Mort** the sarcastic purple-glowing ghost, **Inspector Brix** the overly dramatic blocky detective) while rotating distinct Roblox settings and fresh side characters across all 7 stories.
4. Create `output/<batch_id>/`.

## Step 2: Script 7 Distinct Original 8-Part Stories (56 Shorts + 7 Full Story Arcs)
For every Short across all 7 stories:
- **Recurring Cast (`characters.json`) + Fresh Worlds:** Include `recurring_cast` referencing at least 1 character from `characters.json` (Bloop, Mort, Inspector Brix) in every Short so image prompts inherit their canonical `visual_seed`, while using 7 distinct Roblox settings, fresh side characters, varied camera angles, and rotated expressive voice profiles.
- **0–3s Mid-Action Hook (No Intros):** Start Frame 1 and word 1 mid-action or mid-panic, speaking `hook_keyword` in the first 3 seconds. Rotate unique `hook_style`s checked against `used_hooks.json`.
- **Punchy Length (`30–50s`, `<120` words):** Write **75–115 crisp spoken words** with expressive `[acting cues]` and **5–6 fast cuts**. Never pad scripts to reach 58 seconds.
- **Delayed Payoff & Seamless Loop:** Escalate horror-comedy tension through the middle, drop the twist/cliffhanger in the final 2–3 seconds, and end the final line so it loops seamlessly back into the opening word. Parts 1–7 end on cliffhangers; Part 8 delivers the payoff.
- **Hidden Visual Easter Egg + Comment Trigger (No Generic CTAs):** Include a specific viewer `comment_trigger` question AND at least 1 absurd hidden `background_easter_egg` in a scene prompt (NEVER mentioned in the voiceover!). **Strictly forbid** `"like and subscribe"`, `"follow for part 2"`, etc.
- **Tight Metadata & Copyright-Safe Audio:** Unique clicky title, tight description with **3–5 hashtags**, `story_title` (used to title `<Story Title> (FULL STORY)`), and verified `audio_sources` (`assets/audio/royalty_free/` CC0 or `procedural://` ONLY).
- Save `output/<batch_id>/batch_bible.md`, `output/<batch_id>/batch_specs.json`, and `output/<batch_id>/batch_metadata.json`.

## Step 3: Render All 56 Shorts & Auto-Stitch 7 Full Story 16:9 Compilations
```bash
~/.roblox-shorts-venv/bin/python3 scripts/cinematic_renderer.py --batch-spec output/<batch_id>/batch_specs.json --out-dir output/<batch_id>
```
Automatically enforces per Short:
- Pre-render copyright-safe audio check, `used_hooks.json` anti-repetition check, `characters.json` recurring cast injection, 0–3s keyword check, hidden unmentioned easter egg check/auto-injection, and forbidden generic CTA check.
- Expressive rotated TTS (`1.05x–1.10x`) + **FFmpeg `silenceremove`** (zero dead air) + post-trim **Whisper** alignment → **2–4 word** active yellow/white ASS captions + final 3.5s `comment_trigger` overlay.
- **3-second visual pattern interrupts** (`punch_zoom`, `camera_shake`, `red_flash`, `freeze_frame`) so no static shot or slow zoom runs >3–4s uninterrupted.
- **0.30-second pre-punchline / jumpscare music mute beat** (`volume=0` on ambient bed right before major scares and final twist).
- Zero black fade-in/out for instant Frame 1 hook & seamless loop; strict local validation (`1080×1920 @ 30fps`, `>= 7.5 Mbps`, `28–52s`, zero dead air `>= 1.2s`, zero black/frozen frames) with auto-retry up to 3×.
- **Auto-Stitch 16:9 Full Story Compilations:** Automatically invokes `scripts/stitch_full_stories.py --batch-dir output/<batch_id>` to stitch Parts 1–8 of each story into `story_XXX_full.mp4` (`1920×1080` 16:9 with blurred background, 5–7 minutes) and populate `compilations` in `batch_metadata.json`.

## Step 4: Pre-Publish Audits, Release, `queue.json`, `state.json` & `used_hooks.json`
```bash
python3 scripts/publish_batch.py
```
Runs full pre-publish audits across all **56 Shorts + 7 Full Story compilations** (100% copyright-safe audio, anti-repetition, `characters.json` recurring cast, no generic CTAs, unique titles, 3–5 hashtags, strict media validation), uploads all **63 MP4s** to the **exact same GitHub Release `batch-XXX`**, appends all 56 Shorts + 7 Full Story compilations (scheduled 1 day after each story's Part 8, using the exact same `queue.json` webhook schema — zero changes to `.github/workflows/daily-schedule.yml` or Make.com) in chronological order, updates `state.json` + `used_hooks.json`, and pushes to `main`.
