#!/usr/bin/env python3
"""Upload 56 rendered Shorts (7 stories x 8 parts) to a GitHub Release, append to queue.json, update state.json, and push to main.

Expected directory structure for batch N (formatted as batch_001):
  output/batch_001/
    story_001_part_01.mp4 ... story_007_part_08.mp4   (56 files)
    batch_metadata.json:
      {
        "batch_title": "...",
        "videos": [
          {
            "story_number": 1,
            "part": 1,
            "file": "story_001_part_01.mp4",
            "title": "...",
            "description": "...",
            "tags": ["roblox", "shorts", ...]
          },
          ... (56 total items in sequential publish order)
        ]
      }

Usage:
  python3 scripts/publish_batch_to_queue.py [--dry-run] [--no-push] [--batch-dir PATH]
"""
import argparse
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE_PATH = ROOT / "state.json"
QUEUE_PATH = ROOT / "queue.json"
STORIES_PER_BATCH = 7
PARTS_PER_STORY = 8
VIDEOS_PER_BATCH = STORIES_PER_BATCH * PARTS_PER_STORY  # 56


def run(cmd, check=True, capture=False):
    print("+", " ".join(cmd), flush=True)
    res = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=capture)
    if check and res.returncode != 0:
        if capture:
            sys.stderr.write(res.stderr or res.stdout)
        raise SystemExit(res.returncode)
    return res


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="Validate 56-video metadata & schedule without calling gh/git")
    ap.add_argument("--no-push", action="store_true", help="Skip git commit/push after updating queue.json and state.json")
    ap.add_argument("--batch-dir", default=None, help="Override output/batch_XXX directory")
    args = ap.parse_args()

    state = load_json(STATE_PATH)
    last_story = int(state["last_story_number"])
    batch_num = (last_story // STORIES_PER_BATCH) + 1
    batch_id = f"batch_{batch_num:03d}"
    release_tag = f"batch-{batch_num:03d}"
    last_date = dt.date.fromisoformat(state["last_scheduled_date"])
    pub_time = state.get("publish_time_utc", "13:30:00Z")

    batch_dir = Path(args.batch_dir) if args.batch_dir else (ROOT / "output" / batch_id)
    meta_path = batch_dir / "batch_metadata.json"
    if not meta_path.exists():
        raise SystemExit(f"Missing {meta_path}")

    meta = load_json(meta_path)
    items = sorted(meta["videos"], key=lambda v: (int(v["story_number"]), int(v["part"])))
    if len(items) != VIDEOS_PER_BATCH:
        raise SystemExit(f"Expected {VIDEOS_PER_BATCH} videos in {meta_path}, found {len(items)}")

    mp4_paths = []
    for item in items:
        fp = batch_dir / item["file"]
        if not args.dry_run and not fp.exists():
            raise SystemExit(f"Missing rendered video file: {fp}")
        mp4_paths.append(fp)

    first_story = last_story + 1
    last_story_new = last_story + STORIES_PER_BATCH
    first_day = (last_date + dt.timedelta(days=1)).isoformat()
    last_day = (last_date + dt.timedelta(days=VIDEOS_PER_BATCH)).isoformat()

    asset_urls = {}
    if args.dry_run:
        for item in items:
            asset_urls[item["file"]] = f"https://github.com/OWNER/REPO/releases/download/{release_tag}/{item['file']}"
    else:
        batch_title = meta.get("batch_title", f"Stories #{first_story:03d}-#{last_story_new:03d}")
        notes = (
            f"Automated Comedy-Horror Roblox Shorts weekly batch **{batch_id}** ({batch_title}).\n\n"
            f"- **Stories:** #{first_story:03d} through #{last_story_new:03d} (7 stories x 8 parts = 56 vertical Shorts)\n"
            f"- **Schedule:** 1 public Short/day from `{first_day}` through `{last_day}` at `{pub_time}` (7:00 PM IST)"
        )
        # Create release first, then upload assets in chunks of 14 to avoid argv/timeout limits
        run(["gh", "release", "create", release_tag, "--title", f"{release_tag}: {batch_title}", "--notes", notes])
        chunk_size = 14
        for start in range(0, len(mp4_paths), chunk_size):
            chunk = [str(p) for p in mp4_paths[start:start + chunk_size]]
            run(["gh", "release", "upload", release_tag, "--clobber"] + chunk)

        res = run(["gh", "release", "view", release_tag, "--json", "assets"], capture=True)
        for a in json.loads(res.stdout).get("assets", []):
            asset_urls[a["name"]] = a["url"]

    new_entries = []
    for idx, item in enumerate(items, start=1):
        fname = item["file"]
        url = asset_urls.get(fname)
        if not url:
            raise SystemExit(f"Release asset URL missing for {fname}")
        pub_date = last_date + dt.timedelta(days=idx)
        publish_at = f"{pub_date.isoformat()}T{pub_time}"
        tags = item.get("tags", [])
        tags_str = ", ".join(str(t).strip() for t in tags if str(t).strip()) if isinstance(tags, list) else str(tags)
        new_entries.append({
            "download_url": url,
            "title": item["title"],
            "description": item["description"],
            "tags": tags_str,
            "publish_at": publish_at,
            "sent": False,
        })

    queue = load_json(QUEUE_PATH) if QUEUE_PATH.exists() else []
    if not isinstance(queue, list):
        raise SystemExit("queue.json must be a JSON array")
    queue.extend(new_entries)

    new_state = {
        "last_story_number": last_story_new,
        "last_scheduled_date": last_day,
        "publish_time_utc": pub_time,
    }

    if args.dry_run:
        print(f"DRY-RUN OK: {release_tag}, {len(new_entries)} entries ({new_entries[0]['publish_at']} .. {new_entries[-1]['publish_at']})")
        print("DRY-RUN STATE:", json.dumps(new_state))
        return

    save_json(QUEUE_PATH, queue)
    save_json(STATE_PATH, new_state)
    print(f"Appended {len(new_entries)} videos to {QUEUE_PATH} (total={len(queue)}) and updated {STATE_PATH} -> {last_day}")

    if not args.no_push:
        run(["git", "add", "state.json", "queue.json"])
        run(["git", "commit", "-m", f"Queue {release_tag} (56 Shorts: {first_day} to {last_day})"])
        run(["git", "push", "origin", "main"])
        print("Pushed to main — daily-schedule.yml will dispatch 8 videos/day to Make.com.")


if __name__ == "__main__":
    main()
