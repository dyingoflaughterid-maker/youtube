---
description: Run the unattended weekly 56-video Comedy-Horror Roblox YouTube Shorts batch (7 stories x 8 parts = 56 vertical Shorts rendered via OpenMontage, uploaded to a GitHub Release batch-XXX, appended to queue.json for the daily 8-video Make.com scheduler).
---

# `/sunday-batch` — Weekly 56-Video Comedy-Horror Roblox Shorts Pipeline

Execute all steps below **unattended** in `/home/antigravity/dyingoflaughterid-maker/youtube`.

## Step 1: Read `state.json` & Compute Batch Identity
1. Read `state.json` at the repository root:
   - `batch_num = (last_story_number // 7) + 1`
   - `batch_id = batch_{batch_num:03d}` (e.g. `batch_001`)
   - `release_tag = batch-{batch_num:03d}` (e.g. `batch-001`)
   - Story range: `last_story_number + 1` through `last_story_number + 7` (7 stories total)
   - Publish date range: `last_scheduled_date + 1 day` through `last_scheduled_date + 56 days` (1 public Short/day at `publish_time_utc` = `13:30:00Z` / 7:00 PM IST)
2. Create `output/<batch_id>/`.

## Step 2: Write 7 Complete Comedy-Horror Roblox Stories (56 Connected Shorts)
Design **7 fresh, original Comedy-Horror Roblox-style stories** (each with a distinct viral "In this world..." floating rule/device, cast, and setting), split into **8 connected vertical Shorts each** (7 × 8 = **56 videos total**):

- **Format per Short:** 9:16 vertical, **45–58 seconds** (~115–135 spoken words).
- **Arc per 8-part story:**
  - **Part 1:** Viral hook ("In this world..."), visible Roblox-style floating rule/device above heads, comedic misuse, sudden eerie twist.
  - **Parts 2–7:** Escalate both comedy and horror stakes; **every single Part 1–7 MUST end on a sharp cliffhanger**.
  - **Part 8:** High-stakes confrontation, clever comedic-horror twist/payoff, and a punchy one-line moral echoing Part 1.
- Save all 7 story scripts to `output/<batch_id>/batch_bible.md` and write `output/<batch_id>/batch_metadata.json` containing all 56 video entries in exact order (`story_number` ascending, `part` 1..8):
  ```json
  {
    "batch_title": "Weekly Batch #001 (Stories 001-007)",
    "videos": [
      {
        "story_number": 1,
        "part": 1,
        "file": "story_001_part_01.mp4",
        "title": "<Catchy <=75 char Title> (Part 1/8) #shorts",
        "description": "<2-3 line hook + series teaser + hashtags>",
        "tags": ["roblox", "robloxshorts", "comedyhorror", "scarystories", "robloxstory", "shorts"]
      }
    ]
  }
  ```

## Step 3: Render All 56 Captioned Vertical Shorts via OpenMontage (Unattended)
1. Read `OpenMontage/AGENT_GUIDE.md` and `OpenMontage/PROJECT_CONTEXT.md`.
2. Run `make preflight` in `OpenMontage/` to confirm available local/cloud TTS, visuals, and composition runtimes.
3. Render all 56 vertical Shorts unattended into `output/<batch_id>/`:
   - Filenames: `story_XXX_part_01.mp4` .. `story_XXX_part_08.mp4` for each of the 7 stories.
   - Specs: **9:16 vertical** (`1080x1920` or `720x1280`, H.264 + AAC, 24–30 fps), **45–58s** duration, bold word-synced captions (white + yellow keyword highlights), narration + comedy-horror score + SFX.
   - Verify all 56 `.mp4` files with `ffprobe` (valid video+audio streams, 9:16 aspect ratio, `45s <= duration <= 58s`).

## Step 4: Upload GitHub Release, Append to `queue.json`, Update `state.json`, and Push to `main`
Run from repository root:
```bash
python3 scripts/publish_batch_to_queue.py
```
This script will:
1. Validate all 56 `.mp4` files and `batch_metadata.json`.
2. Create GitHub Release `batch-XXX` and upload all 56 `.mp4` assets (`gh release create` + chunked `gh release upload`) so `main` stays lightweight and every video has a public `download_url`.
3. Append all 56 videos to `queue.json` with `sent: false` and `publish_at` dates spaced **1 day apart** starting from `last_scheduled_date + 1 day` (covering the next 56 days).
4. Update `state.json` (`last_story_number + 7`, `last_scheduled_date + 56 days`).
5. Commit `state.json` + `queue.json` and push to `main`.

> `.github/workflows/daily-schedule.yml` runs automatically every day at `06:00 UTC` (plus manual `workflow_dispatch`), selects the next 8 `sent == false` videos from `queue.json`, sends 8 separate flat JSON `POST` requests (3s apart) to `MAKE_WEBHOOK_URL`, marks them `sent: true`, and pushes the updated `queue.json` back to `main`.

## Step 5: Report Summary
Output the GitHub Release URL, total queued count, updated `state.json`, and a summary of all 7 stories with their scheduled date windows.
