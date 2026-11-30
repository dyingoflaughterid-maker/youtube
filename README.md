# Comedy-Horror Roblox YouTube Shorts Pipeline (56-Video Weekly Batch + Daily 8-Video Scheduler)

Automated YouTube Shorts pipeline that generates **56 vertical Shorts** per weekly batch (**7 complete Comedy-Horror Roblox stories × 8 connected parts each**), renders them unattended via **OpenMontage**, hosts the `.mp4` assets on GitHub Releases (`batch-XXX`), queues them in `queue.json`, and drips **8 videos per day** to **Make.com** via a scheduled GitHub Action.

## Repository Layout

- `state.json` — Tracks `last_story_number`, `last_scheduled_date` (each video increments `+1 day`), and `publish_time_utc` (`13:30:00Z` = 7:00 PM IST).
- `queue.json` — Array of queued video objects (`download_url`, `title`, `description`, `tags`, `publish_at`, `sent`).
- `.github/workflows/daily-schedule.yml` — Runs daily at `06:00 UTC` (plus manual `workflow_dispatch`). Reads `queue.json`, selects the first 8 items with `sent == false`, sends 8 separate flat JSON `POST` requests to `secrets.MAKE_WEBHOOK_URL` (3-second delay between each), marks them `sent: true`, and pushes updated `queue.json` to `main`.
- `.agents/workflows/sunday-batch.md` — Reusable `/sunday-batch` weekly workflow specification.
- `scripts/publish_batch_to_queue.py` — Uploads all 56 `.mp4` files from `output/batch_XXX/` to GitHub Release `batch-XXX`, appends 56 entries to `queue.json` (`publish_at` spaced 1 day apart), advances `state.json` (`+7` stories, `+56` days), and pushes to `main`.
- `OpenMontage/` *(git-ignored locally)* — Local checkout of `https://github.com/OpenMontageInc/OpenMontage` installed via `make setup`.

## Weekly Workflow

1. Run `/sunday-batch` to generate, render, and upload 56 captioned Shorts (`batch-XXX`), appending 56 daily slots to `queue.json` and updating `state.json`.
2. `.github/workflows/daily-schedule.yml` automatically sends 8 pending videos per day to Make.com until the queue is scheduled.
