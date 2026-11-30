# Comedy-Horror Roblox YouTube Shorts Pipeline

Automated weekly pipeline that generates 1 connected 8-part Comedy-Horror Roblox story (9:16 vertical Shorts, 45–58s each), renders all 8 captioned `.mp4` videos via **OpenMontage**, uploads them to a GitHub Release (`story-XXX`), schedules 1/day via `manifest.json` + `state.json`, and triggers **Make.com** via GitHub Actions.

## Repository Layout

- `state.json` — Tracks `last_story_number`, `last_scheduled_date`, and `publish_time_utc` (`13:30:00Z` = 7:00 PM IST).
- `.github/workflows/trigger-make.yml` — Runs on pushes to `main` touching `manifest.json`. Loops through all 8 videos and sends 8 separate flat JSON `POST` requests (`download_url`, `title`, `description`, `tags`, `publish_at`) to `secrets.MAKE_WEBHOOK_URL` with a 3-second delay between calls.
- `.agents/workflows/sunday-batch.md` — Reusable `/sunday-batch` unattended workflow specification.
- `scripts/publish_release_and_manifest.py` — Uploads `output/story_XXX/part_01.mp4..part_08.mp4` to a GitHub Release (`gh release create story-XXX`), writes `manifest.json`, advances `state.json`, and pushes to `main`.
- `OpenMontage/` *(git-ignored locally)* — Local checkout of `https://github.com/OpenMontageInc/OpenMontage` set up with `make setup`.

## Weekly Usage

1. Run `/sunday-batch` in your agent session.
2. Parts 1–7 end on cliffhangers; Part 8 delivers the payoff.
3. All 8 MP4s publish to a GitHub Release (`story-XXX`), `manifest.json` + `state.json` push to `main`, and GitHub Actions dispatches all 8 scheduled items to Make.com.
