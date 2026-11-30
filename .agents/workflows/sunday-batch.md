---
description: Run the unattended weekly Comedy-Horror Roblox YouTube Shorts batch (1 connected 8-part story, rendered with OpenMontage, uploaded to a GitHub Release, scheduled 1/day via manifest.json + Make.com).
---

# `/sunday-batch` — Weekly 8-Part Comedy-Horror Roblox Shorts Pipeline

Execute all steps below **unattended** (no mid-run approval pauses unless a required credential/tool is broken).

## Step 1: Read State & Compute Batch Identity
1. Read `state.json` at the repository root:
   - `next_story_number = last_story_number + 1`
   - `story_id = story_{next_story_number:03d}` (e.g. `story_001`)
   - `release_tag = story-{next_story_number:03d}` (e.g. `story-001`)
   - First publish date = `last_scheduled_date + 1 day`
   - Last publish date = `last_scheduled_date + 8 days`
   - Publish time = `publish_time_utc` (`13:30:00Z` = 7:00 PM IST)
2. Create output directory `output/<story_id>/`.

## Step 2: Write ONE Connected 8-Part Comedy-Horror Roblox Story
Design a fresh, original **"In this world..." / Roblox-style Comedy-Horror** overarching story (distinct from all previous stories) split into **8 tightly connected vertical Shorts (9:16, 45–58 seconds each)**:

- **Narrative arc across 8 parts:**
  - **Part 1:** Viral hook ("In this world..."), introduce the visible Roblox-style floating rule/device above characters' heads, comic misuse by friends, and a sudden eerie cliffhanger.
  - **Parts 2–7:** Escalate both the comedy (absurd Roblox antics, reactions, banter) and the creeping horror threat (monster/curse rules tightening, close calls, twists). **Every single one of Parts 1–7 MUST end on a sharp cliffhanger** that pulls viewers into the next day's Short.
  - **Part 8 (Finale):** High-stakes confrontation, clever comedic-horror twist/sacrifice, satisfying payoff, and a memorable one-line moral echoing Part 1's opening hook.
- **Per-part length:** ~115–135 spoken words per part so final rendered runtime lands strictly between **45 and 58 seconds**.
- **Continuity:** Keep the same recurring cast, outfits, floating device design, and world locations consistent across all 8 parts.
- Save the complete 8-part screenplay to `output/<story_id>/story_bible.md` and write `output/<story_id>/story_metadata.json` with:
  ```json
  {
    "story_title": "<Series Title>",
    "parts": [
      {
        "part": 1,
        "file": "part_01.mp4",
        "title": "<Catchy <=75 char Shorts Title> (Part 1/8) #shorts",
        "description": "<2-3 line hook + series teaser + hashtags>",
        "tags": ["roblox", "robloxshorts", "comedyhorror", "scarystories", "robloxstory", "shorts"]
      }
    ]
  }
  ```

## Step 3: Render All 8 Vertical Shorts via OpenMontage (Unattended)
1. Read `OpenMontage/AGENT_GUIDE.md` and `OpenMontage/PROJECT_CONTEXT.md`.
2. Run OpenMontage preflight (`make preflight` in `OpenMontage/`) to detect available local/cloud TTS, visuals, and composition runtimes (HyperFrames / Remotion / FFmpeg / Three.js).
3. For each part `01` through `08`:
   - Follow the selected OpenMontage pipeline manifest (`pipeline_defs/animation.yaml` or `pipeline_defs/animated-explainer.yaml` / `character-animation.yaml`) and its stage director skills in unattended batch mode.
   - Format: **9:16 vertical** (`1080x1920` or `720x1280`, H.264 + AAC, 24–30 fps), **45–58 seconds** duration.
   - Burn in bold, centered, word-synced Shorts captions (high-contrast white + yellow keyword highlights).
   - Mix narration cleanly with comedy-to-horror background score and synchronized SFX.
   - Verify each rendered file with `ffprobe` (confirm valid video+audio streams, 9:16 aspect ratio, and `45s <= duration <= 58s`).
   - Save final files to:
     - `output/<story_id>/part_01.mp4`
     - ...
     - `output/<story_id>/part_08.mp4`

## Step 4: Publish GitHub Release, Write `manifest.json`, Update `state.json`, and Push to `main`
Run the deterministic publisher script from the repository root:
```bash
python3 scripts/publish_release_and_manifest.py
```
This script will:
1. Validate all 8 `.mp4` files and `story_metadata.json`.
2. Upload all 8 `.mp4` files to a new GitHub Release (`gh release create story-XXX ...`) so `main` stays clean and each video gets a public `download_url`.
3. Write `manifest.json` at the repo root with all 8 videos scheduled 1 per day starting from `last_scheduled_date + 1 day` at `publish_time_utc` (`13:30:00Z`).
4. Update `state.json` (`last_story_number + 1`, `last_scheduled_date + 8 days`).
5. Commit `state.json` + `manifest.json` and push to `main`, automatically triggering `.github/workflows/trigger-make.yml` to send 8 separate POST payloads (3 seconds apart) to `MAKE_WEBHOOK_URL`.

## Step 5: Report Summary
Output a concise table listing the release URL, all 8 video titles, durations, download URLs, and scheduled publish dates/times (UTC & IST).
