---
description: Run the unattended weekly 56-video Shorts + 7 auto-stitched 16:9 Full Story compilations batch enforcing YouTube Monetization Guardrails, Viral Retention Rules, recurring characters.json cast, burned-in PART X/8 pill badge + animated bottom progress bar, Frame-1 cover shot (3 frames), dynamic horror->comedy audio mood-flipping (assets/audio/royalty_free/{horror,comedy}/), 0.8s auto-freeze-frame twist punch-zoom + record-scratch/impact SFX (assets/audio/royalty_free/sfx/), 4-formula Title Formula Rotation across 7 stories, 3s visual pattern interrupts + 0.3s pre-punchline mute beat, hidden visual easter eggs, GitHub Release batch-XXX, queue.json + state.json, and auto-cleanup of old GitHub Releases (>30 days, confirmed sent=true).
---

# `/sunday-batch` — Viral Retention, Polish & Full-Story 63-Video Weekly Pipeline

Read and strictly enforce `.agents/skills/roblox-comedy-horror-shorts/SKILL.md`, `characters.json`, and `assets/audio/royalty_free/LICENSE_MANIFEST.json` for every Short and Full Story compilation.
Repository root: `/home/antigravity/dyingoflaughterid-maker/youtube`.

## Step 1: Read `state.json`, `used_hooks.json` & `characters.json`
1. Read `state.json` at repository root:
   - `batch_num = (last_story_number // 7) + 1`, `batch_id = batch_{batch_num:03d}`, `release_tag = batch-{batch_num:03d}`
   - Stories: `last_story_number + 1` .. `last_story_number + 7` (7 stories × 8 parts = **56 vertical Shorts** + **7 auto-stitched 16:9 Full Story compilations** = **63 videos** on Release `batch-XXX`).
   - Shorts daily schedule: `last_scheduled_date + 1 day` .. `+ 56 days` at `publish_time_utc` (`13:30:00Z` = 7:00 PM IST).
   - Full Story schedule: each `story_XXX_full.mp4` automatically publishes **1 day after Part 8 of that story goes live**.
2. Read `used_hooks.json` (forbid reusing hooks/prefixes/clichés) and `characters.json` (anchor every story with recurring cast **Bloop**, **Mort**, **Inspector Brix** while rotating 7 distinct Roblox settings & side characters).
3. Ensure `assets/audio/royalty_free/{horror,comedy,sfx}/` CC0 assets exist (run `~/.roblox-shorts-venv/bin/python3 scripts/generate_royalty_free_audio.py` if missing).
4. Create `output/<batch_id>/`.

## Step 2: Script 7 Distinct Original 8-Part Stories (56 Shorts + 7 Full Story Arcs)
For every Short across all 7 stories:
- **Title Formula Rotation (`title_formula`):** Rotate all **4 viral title formulas** across the 7 stories (all 4 used, max 2 stories per formula, never consecutive):
  - `rule_warning`: e.g., `Never Enter Door 99 in Roblox... Part X/8 #Shorts`
  - `absurd_contrast`: e.g., `The Roblox Ghost Who Refused to Work Overtime Part X/8 #Shorts`
  - `survival`: e.g., `I Survived 5 Minutes in a Cursed Pizza Shop Part X/8 #Shorts`
  - `mystery`: e.g., `Why Nobody Logs Into Server #404 Part X/8 #Shorts`
- **Recurring Cast (`characters.json`) + Fresh Worlds:** Include `recurring_cast` referencing >=1 character from `characters.json` (`Bloop`, `Mort`, `Inspector Brix`) + `part` (`1..8`) and `total_parts: 8` (rendered as `PART X/8` badge), rotating 7 distinct Roblox settings, fresh side characters, varied camera angles, and rotated expressive voices.
- **0–3s Mid-Action Hook (No Intros):** Start word 1 mid-action/mid-panic with `hook_keyword` spoken in first 3 seconds. Rotate unique `hook_style`s checked against `used_hooks.json`.
- **Punchy Length (`30–50s`, `<120` words):** Write **75–115 crisp spoken words** with expressive `[acting cues]` and **5–6 fast cuts**. Mark the peak expressive frame (`is_cover_shot: true` for Frame-1 cover) and the exact twist cut (`is_twist: true`, optional `twist_focus: "reaction" | "easter_egg"`, optional `twist_sfx`).
- **Delayed Payoff & Seamless Loop:** Escalate horror-comedy tension through the middle, drop the twist/cliffhanger on the twist beat, and end the final line so it loops seamlessly back into the opening word. Parts 1–7 end on cliffhangers; Part 8 delivers the payoff.
- **Hidden Visual Easter Egg + Comment Trigger (No Generic CTAs):** Include a specific viewer `comment_trigger` question AND >=1 absurd hidden `background_easter_egg` in a scene prompt (NEVER mentioned in VO). **Strictly forbid** `"like and subscribe"`, `"follow for part 2"`, etc.
- **Tight Metadata & Copyright-Safe Audio:** Unique rotated-formula title, tight description with **3–5 hashtags**, `story_title`, and verified `audio_sources` referencing `assets/audio/royalty_free/{horror,comedy,sfx}/` + `procedural://`.
- Save `output/<batch_id>/batch_bible.md`, `output/<batch_id>/batch_specs.json`, and `output/<batch_id>/batch_metadata.json`.

## Step 3: Render All 56 Shorts & Auto-Stitch 7 Full Story 16:9 Compilations
```bash
~/.roblox-shorts-venv/bin/python3 scripts/cinematic_renderer.py --batch-spec output/<batch_id>/batch_specs.json --out-dir output/<batch_id>
```
Automatically enforces per Short:
- Pre-render CC0 audio audit, `used_hooks.json` anti-repetition audit, `characters.json` recurring cast injection, 0–3s keyword check, hidden unmentioned easter egg check/auto-injection, valid `title_formula`, and forbidden generic CTA check.
- Expressive rotated TTS (`1.05x–1.10x`) + **FFmpeg `silenceremove`** (zero dead air) + post-trim **Whisper** alignment → **2–4 word** active yellow/white ASS captions + final 3.5s `comment_trigger`.
- **Burned-In `PART X/8` Pill Badge** (top-left safe zone) + **Animated `0% → 100%` Bottom Safe-Zone Progress Bar**.
- **Frame-1 Cover Shot** (3 frames / `0.10s` peak expressive high-contrast frame at `t = 0.00s` for clickable Shorts grid cover).
- **Dynamic Audio Mood-Flipping:** verified CC0 horror drone from `assets/audio/royalty_free/horror/` (with `0.30s` pre-scare & pre-twist music mute beats) cutting **instantly** at `twist_ts` to a verified CC0 upbeat/goofy comedy track from `assets/audio/royalty_free/comedy/`.
- **0.80s Auto-Freeze-Frame Twist Punch-Zoom + Twist SFX:** holds a sharp `0.80s` punch-zoom freeze-frame at `twist_ts` onto the character's reaction or hidden Easter egg, layered with a verified CC0 record-scratch or comedic impact SFX from `assets/audio/royalty_free/sfx/`.
- **3-second visual pattern interrupts** (`punch_zoom`, `camera_shake`, `red_flash`, `freeze_frame`) + strict local validation (`1080×1920 @ 30fps`, `>= 7.5 Mbps`, `28–52s`, zero dead air `>= 1.2s`, zero black/frozen frames) with auto-retry up to 3×.
- **Auto-Stitch 16:9 Full Story Compilations:** Automatically invokes `scripts/stitch_full_stories.py --batch-dir output/<batch_id>` to stitch Parts 1–8 into `story_XXX_full.mp4` (`1920×1080` blurred background, 5–7 minutes).

## Step 4: Pre-Publish Audits, Release, `queue.json`, `state.json` & `used_hooks.json`
```bash
python3 scripts/publish_batch.py
```
Runs full pre-publish audits across all **56 Shorts + 7 Full Story compilations** (including 4-formula Title Formula Rotation across the 7 stories), uploads all **63 MP4s** to GitHub Release `batch-XXX`, appends all 63 entries to `queue.json` using the **exact same Make.com 3-module webhook schema** (zero changes to `.github/workflows/daily-schedule.yml` or Make.com; each Full Story scheduled 1 day after Part 8), updates `state.json` + `used_hooks.json`, pushes to `main`, and automatically runs Step 5.

## Step 5: Auto-Cleanup of Old GitHub Releases (>30 Days, Confirmed `sent: true`)
Automatically executed at the end of `scripts/publish_batch.py` (or runnable standalone):
```bash
python3 scripts/cleanup_old_releases.py
```
Lists all `batch-*` releases via `gh release list`, confirms every item referencing each old release in `queue.json` is already marked `sent: true`, and deletes releases strictly older than **30 days** via `gh release delete <tag> --yes` so repository storage stays clean.
