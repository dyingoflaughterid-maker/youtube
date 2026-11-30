#!/usr/bin/env python3
"""Upload 8 rendered Shorts to a GitHub Release, write manifest.json, update state.json, and push to main.

Expected directory structure for story N (formatted as story_001):
  output/story_001/
    part_01.mp4 ... part_08.mp4
    story_metadata.json   # {"story_title": "...", "parts": [{"part": 1, "file": "part_01.mp4", "title": "...", "description": "...", "tags": [...]}, ...]}

Usage:
  python3 scripts/publish_release_and_manifest.py [--dry-run] [--no-push]
"""
import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE_PATH = ROOT / "state.json"
MANIFEST_PATH = ROOT / "manifest.json"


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
    ap.add_argument("--dry-run", action="store_true", help="Validate metadata & compute schedule without calling gh/git")
    ap.add_argument("--no-push", action="store_true", help="Skip git commit/push after updating manifest.json and state.json")
    ap.add_argument("--story-dir", default=None, help="Override output/story_XXX directory")
    args = ap.parse_args()

    state = load_json(STATE_PATH)
    next_num = int(state["last_story_number"]) + 1
    story_id = f"story_{next_num:03d}"
    release_tag = f"story-{next_num:03d}"
    last_date = dt.date.fromisoformat(state["last_scheduled_date"])
    pub_time = state.get("publish_time_utc", "13:30:00Z")

    story_dir = Path(args.story_dir) if args.story_dir else (ROOT / "output" / story_id)
    meta_path = story_dir / "story_metadata.json"
    if not meta_path.exists():
        raise SystemExit(f"Missing {meta_path}")

    meta = load_json(meta_path)
    parts = sorted(meta["parts"], key=lambda p: int(p["part"]))
    if len(parts) != 8:
        raise SystemExit(f"Expected 8 parts in {meta_path}, found {len(parts)}")

    mp4_paths = []
    for p in parts:
        fp = story_dir / p["file"]
        if not args.dry_run and not fp.exists():
            raise SystemExit(f"Missing rendered video file: {fp}")
        mp4_paths.append(fp)

    asset_urls = {}
    if args.dry_run:
        for p in parts:
            asset_urls[p["file"]] = f"https://github.com/OWNER/REPO/releases/download/{release_tag}/{p['file']}"
    else:
        story_title = meta.get("story_title", f"Story #{next_num:03d}")
        release_notes = (
            f"Automated Comedy-Horror Roblox Shorts batch **{story_id}** — *{story_title}*.\n\n"
            f"8 connected 9:16 vertical Shorts scheduled 1/day starting {(last_date + dt.timedelta(days=1)).isoformat()} at {pub_time}."
        )
        run(
            ["gh", "release", "create", release_tag]
            + [str(p) for p in mp4_paths]
            + ["--title", f"{release_tag}: {story_title}", "--notes", release_notes]
        )
        res = run(["gh", "release", "view", release_tag, "--json", "assets"], capture=True)
        assets = json.loads(res.stdout).get("assets", [])
        for a in assets:
            asset_urls[a["name"]] = a["url"]

    videos = []
    for idx, p in enumerate(parts, start=1):
        fname = p["file"]
        url = asset_urls.get(fname)
        if not url:
            raise SystemExit(f"Release asset URL missing for {fname}")
        pub_date = last_date + dt.timedelta(days=idx)
        publish_at = f"{pub_date.isoformat()}T{pub_time}"
        tags = p.get("tags", [])
        if isinstance(tags, list):
            tags_str = ", ".join(str(t).strip() for t in tags if str(t).strip())
        else:
            tags_str = str(tags)
        videos.append({
            "download_url": url,
            "title": p["title"],
            "description": p["description"],
            "tags": tags_str,
            "publish_at": publish_at,
        })

    new_last_date = (last_date + dt.timedelta(days=8)).isoformat()
    manifest = {
        "story_number": next_num,
        "story_id": story_id,
        "story_title": meta.get("story_title", f"Story #{next_num:03d}"),
        "release_tag": release_tag,
        "created_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "videos": videos,
    }
    new_state = {
        "last_story_number": next_num,
        "last_scheduled_date": new_last_date,
        "publish_time_utc": pub_time,
    }

    if args.dry_run:
        print("DRY-RUN MANIFEST:")
        print(json.dumps(manifest, indent=2))
        print("DRY-RUN STATE:")
        print(json.dumps(new_state, indent=2))
        return

    save_json(MANIFEST_PATH, manifest)
    save_json(STATE_PATH, new_state)
    print(f"Wrote {MANIFEST_PATH} ({len(videos)} videos) and updated {STATE_PATH} -> {new_last_date}")

    if not args.no_push:
        first_day = (last_date + dt.timedelta(days=1)).isoformat()
        run(["git", "add", "state.json", "manifest.json"])
        run(["git", "commit", "-m", f"Schedule {release_tag} (8 Shorts: {first_day} to {new_last_date})"])
        run(["git", "push", "origin", "main"])
        print("Pushed to main — GitHub Action trigger-make.yml will dispatch all 8 videos to Make.com.")


if __name__ == "__main__":
    main()
