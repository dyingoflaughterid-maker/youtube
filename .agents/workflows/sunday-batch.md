---
description: Run the unattended weekly 56-video Shorts + 7 auto-stitched 16:9 Full Story compilations batch enforcing YouTube Monetization Guardrails, Viral Retention Rules, AND all Algorithm Growth & Polish Features: Share-Worthy Duo Moments, 22-30s high-energy micro-parts & 30-50s tight parts, Frame-1 Bold Text Hook (0-1.5s), Strict Shorts UI Safe-Zone Framing (avoiding top 12%, bottom 25%, right 18%), Mini Payoffs Before Every Cliffhanger (Parts 1-7), Trending Roblox Game Parody Rotation (Doors, Brookhaven, Pizza Place, Dress to Impress, Adopt Me + original cursed servers), recurring characters.json cast, PART X/8 badge + animated progress bar, Frame-1 cover shot, horror->comedy audio mood-flipping, 0.8s twist freeze-zoom + CC0 SFX, 4-formula Title Rotation, 3s pattern interrupts, hidden easter eggs, GitHub Release batch-XXX, queue.json + state.json, and >30d release auto-cleanup.
---

# `/sunday-batch` — Algorithm-Optimized 63-Video Weekly Shorts + Full Story Pipeline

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
Plan all 7 stories with:
- **Trending Roblox Game Parody Rotation (`game_world_theme`):** Include **>=4 distinct recognizable Roblox game parodies** (e.g., `doors`, `brookhaven`, `work_at_a_pizza_place`, `dress_to_impress`, `adopt_me`, `murder_mystery_2`, `piggy`, `blox_fruits`, `natural_disaster_survival`, `tower_of_hell` — zero duplicate parodies in one batch) + **>=1 `original_cursed_server`** story.
- **Title Formula Rotation (`title_formula`):** Rotate all **4 viral title formulas** across the 7 stories (`rule_warning`, `absurd_contrast`, `survival`, `mystery` — all 4 used, max 2 per formula, never consecutive).
- **Share-Worthy Duo Moments (`shareable_duo_moment`):** Weave relatable 2-player / friend-group Roblox comedy moments into every story (e.g., the friend who dies first in *Doors*, steals the loot, or panics and locks everyone else outside) using our `characters.json` cast (**Bloop**, **Mort**, **Inspector Brix**) so viewers tag and share with gaming friends.

For every Short across all 7 stories:
- **22–30s Micro-Parts OR 30–50s Tight Story Parts:** Use brisk **`22–30s` micro-parts** (`pacing_mode: "micro"`, 4–5 fast scenes, ~55–80 words) for high-energy action, jumpscare, or comedy-twist beats so completion & replay rates stay >90%. Keep standard parts tightly paced at `30–50s` (`<120` words, 5–6 fast cuts). Never pad scripts to hit 58 seconds.
- **Frame-1 Bold Text Hook (`frame1_hook_text`, 0–1.5s) + 0–3s Mid-Action Audio Hook:** Supply a punchy **3–5 word** `frame1_hook_text` (e.g., `"Never open Door 99..."`, `"Worst Roblox shift ever"`) for mute scroll-stopping, and speak `hook_keyword` in the first 3 seconds (zero intros/greetings, rotated `hook_style` checked against `used_hooks.json`).
- **Mini Payoff Before Every Cliffhanger (`mini_payoff`):** In Parts 1–7, ALWAYS deliver one genuine mini comedic payoff or reveal *before* dropping the final cliffhanger (strictly enforced — zero hollow clickbait). Part 8 delivers the full finale payoff.
- **Seamless Loop, Hidden Easter Egg & Comment Trigger (No Generic CTAs):** End the final line so it loops straight back into word 1; mark peak expressive `is_cover_shot: true` and `is_twist: true`; include >=1 unmentioned absurd `background_easter_egg` and a specific viewer `comment_trigger` question (strictly forbid `"like and subscribe"`, `"follow for part 2"`, etc.).
- **Tight Metadata & Copyright-Safe Audio:** Unique rotated-formula title, tight description with **3–5 hashtags**, `story_title`, `part` (`1..8`), `total_parts: 8`, `recurring_cast`, and verified CC0 `audio_sources` (`assets/audio/royalty_free/{horror,comedy,sfx}/` + `procedural://`).
- Save `output/<batch_id>/batch_bible.md`, `output/<batch_id>/batch_specs.json`, and `output/<batch_id>/batch_metadata.json`.

## Step 3: Render All 56 Shorts & Auto-Stitch 7 Full Story 16:9 Compilations
```bash
~/.roblox-shorts-venv/bin/python3 scripts/cinematic_renderer.py --batch-spec output/<batch_id>/batch_specs.json --out-dir output/<batch_id>
```
Automatically enforces per Short:
- Pre-render CC0 audio audit, `used_hooks.json` anti-repetition audit, `characters.json` cast injection, `mini_payoff` (Parts 1–7), `frame1_hook_text` (3–5 words), 0–3s keyword, hidden unmentioned easter egg, valid `title_formula` & `game_world_theme`, and zero generic CTAs.
- Expressive rotated TTS (`1.05x–1.10x`) + **FFmpeg `silenceremove`** (zero dead air, preserving brisk `22–30s` micro-parts without stretching) + post-trim **Whisper** alignment.
- **Strict YouTube Shorts UI Safe-Zone Framing (`x ∈ [56, 880] × y ∈ [240, 1440]` — avoids top 12%, bottom 25%, right 18%):**
  - Burned-in **`PART X/8`** pill badge (`x=56, y=248`)
  - **Frame-1 Bold Text Hook** (`0.00s–1.50s`, centered inside `[56..880]`, `y=345`)
  - **2–4 word active yellow/white ASS captions** (`MarginL=60, MarginR=210, MarginV=520`) + final `3.5s` `comment_trigger` (`MarginV=345`)
  - **Animated `0% → 100%` bottom safe-zone progress bar** (`x=56, y=1422`, `820×10px`)
  - Character faces and twist punch-zoom focal points kept strictly inside the center safe zone.
- **Frame-1 Cover Shot** (3 frames / `0.10s`), **Dynamic `horror/` → `comedy/` Audio Mood-Flipping** + `0.30s` pre-scare/pre-twist mute beats, **0.80s Auto-Freeze-Frame Twist Punch-Zoom + `sfx/` record-scratch/impact hit**, and **3-second visual pattern interrupts**.
- Strict local validation (`1080×1920 @ 30fps`, `>= 7.5 Mbps`, **`20–52s`**, zero dead air `>= 1.2s`, zero black/frozen frames) with auto-retry up to 3×, followed by auto-stitching `story_XXX_full.mp4` (`1920×1080` blurred background) via `scripts/stitch_full_stories.py`.

## Step 4: Pre-Publish Audits, Release, `queue.json`, `state.json` & `used_hooks.json`
```bash
python3 scripts/publish_batch.py
```
Audits all **56 Shorts + 7 Full Story compilations** (CC0 audio, anti-repetition, 4-formula Title Rotation, Trending Roblox Game Parody Rotation, Share-Worthy Duo Moments, `mini_payoff` on Parts 1–7, `characters.json` cast, no CTAs, 3–5 hashtags, strict media quality), uploads all **63 MP4s** to GitHub Release `batch-XXX`, appends all 63 entries to `queue.json` using the **exact same Make.com 3-module webhook schema** (zero changes to `.github/workflows/daily-schedule.yml` or Make.com; each Full Story scheduled 1 day after Part 8), updates `state.json` + `used_hooks.json`, pushes to `main`, and runs Step 5.

## Step 5: Auto-Cleanup of Old GitHub Releases (>30 Days, Confirmed `sent: true`)
```bash
python3 scripts/cleanup_old_releases.py
```
Uses `gh release list` and `gh release delete --yes` to delete any `batch-*` GitHub Releases strictly older than **30 days** once all their items in `queue.json` are confirmed `sent: true`.
