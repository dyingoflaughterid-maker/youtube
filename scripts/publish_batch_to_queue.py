#!/usr/bin/env python3
"""Upload 56 rendered Shorts + 7 auto-stitched 16:9 Full Story compilations to a GitHub Release,
append all entries to queue.json (exact same Make.com webhook schema), update state.json, and push to main.

Scheduling (zero changes to GitHub Actions or Make.com):
  - 56 Shorts (7 stories x 8 parts): 1 Short/day from `last_scheduled_date + 1` through `+ 56` at `publish_time_utc`.
  - 7 Full Story Compilations (`story_XXX_full.mp4`): uploaded to the exact same GitHub Release `batch-XXX`
    and scheduled in `queue.json` **1 day after Part 8 of that story goes live** (`part_8_date + 1 day`).
  - Newly queued items are sorted chronologically by `publish_at` so `daily-schedule.yml` dispatches them in order.
"""
import argparse
import datetime as dt
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE_PATH = ROOT / "state.json"
QUEUE_PATH = ROOT / "queue.json"
STORIES_PER_BATCH = 7
PARTS_PER_STORY = 8
VIDEOS_PER_BATCH = STORIES_PER_BATCH * PARTS_PER_STORY  # 56


def run(cmd, check=True, capture=False, cwd=ROOT):
    print("+", " ".join(cmd), flush=True)
    res = subprocess.run(cmd, cwd=cwd, text=True, capture_output=capture)
    if check and res.returncode != 0:
        if capture:
            sys.stderr.write(res.stderr or res.stdout)
        raise SystemExit(res.returncode)
    return res


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def upload_via_staging_branch(release_tag: str, mp4_paths: list[Path]):
    """Push MP4s in chunked commits onto an orphan staging/batch-XXX branch, triggering upload-release-batch.yml."""
    branch = f"staging/{release_tag}"
    origin_url = run(["git", "remote", "get-url", "origin"], capture=True).stdout.strip()
    wf_src = ROOT / ".github" / "workflows" / "upload-release-batch.yml"
    if not wf_src.exists():
        raise SystemExit(f"Missing {wf_src}")

    with tempfile.TemporaryDirectory(prefix="stage_release_") as td:
        stage_dir = Path(td)
        run(["git", "init", "-b", branch], cwd=stage_dir)
        run(["git", "remote", "add", "origin", origin_url], cwd=stage_dir)
        run(["git", "config", "user.name", "Antigravity"], cwd=stage_dir)
        run(["git", "config", "user.email", "agent@antigravity.local"], cwd=stage_dir)
        # Include the workflow file on the staging branch so GitHub Actions triggers cleanly
        wf_dst = stage_dir / ".github" / "workflows" / "upload-release-batch.yml"
        wf_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(wf_src, wf_dst)
        run(["git", "add", ".github/workflows/upload-release-batch.yml"], cwd=stage_dir)

        chunk_size = 14
        for idx in range(0, len(mp4_paths), chunk_size):
            chunk = mp4_paths[idx:idx + chunk_size]
            for fp in chunk:
                shutil.copy2(fp, stage_dir / fp.name)
            run(["git", "add"] + [fp.name for fp in chunk], cwd=stage_dir)
            run(["git", "commit", "-q", "-m", f"Stage {release_tag} assets {idx + 1}-{idx + len(chunk)}"], cwd=stage_dir)

        run(["git", "push", "-f", "origin", branch], cwd=stage_dir)

    print(f"Pushed {branch}; waiting for GitHub Actions to attach all {len(mp4_paths)} assets to Release {release_tag}...", flush=True)
    for attempt in range(45):
        time.sleep(10)
        res = run(["gh", "release", "view", release_tag, "--json", "assets"], check=False, capture=True)
        if res.returncode == 0:
            assets = json.loads(res.stdout).get("assets", [])
            print(f"  poll {attempt + 1}: {len(assets)}/{len(mp4_paths)} assets on {release_tag}", flush=True)
            if len(assets) >= len(mp4_paths):
                return {a["name"]: a["url"] for a in assets}
    raise SystemExit(f"Timed out waiting for all {len(mp4_paths)} assets on Release {release_tag}")


def _format_tags(tags) -> str:
    if isinstance(tags, list):
        return ", ".join(str(t).strip() for t in tags if str(t).strip())
    return str(tags or "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="Validate metadata & schedule without calling gh/git")
    ap.add_argument("--no-push", action="store_true", help="Skip git commit/push after updating queue.json and state.json")
    ap.add_argument("--use-staging", action="store_true", help="Upload assets via staging/batch-XXX GitHub Action")
    ap.add_argument("--no-compilations", action="store_true", help="Do not include 16:9 Full Story compilations")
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

    compilations = []
    if not args.no_compilations:
        compilations = sorted(meta.get("compilations", []), key=lambda c: int(c["story_number"]))

    mp4_paths = []
    for item in items:
        fp = batch_dir / item["file"]
        if not args.dry_run and not fp.exists():
            raise SystemExit(f"Missing rendered Short video file: {fp}")
        mp4_paths.append(fp)
    for comp in compilations:
        fp = batch_dir / comp["file"]
        if not args.dry_run and not fp.exists():
            raise SystemExit(f"Missing stitched Full Story compilation file: {fp}")
        mp4_paths.append(fp)

    first_story = last_story + 1
    last_story_new = last_story + STORIES_PER_BATCH
    first_day = (last_date + dt.timedelta(days=1)).isoformat()
    last_day = (last_date + dt.timedelta(days=VIDEOS_PER_BATCH)).isoformat()

    asset_urls = {}
    if args.dry_run:
        for item in items:
            asset_urls[item["file"]] = f"https://github.com/OWNER/REPO/releases/download/{release_tag}/{item['file']}"
        for comp in compilations:
            asset_urls[comp["file"]] = f"https://github.com/OWNER/REPO/releases/download/{release_tag}/{comp['file']}"
    else:
        batch_title = meta.get("batch_title", f"Stories #{first_story:03d}-#{last_story_new:03d}")
        comp_note = (
            f"\n- **Full Story 16:9 Compilations:** {len(compilations)} auto-stitched `story_XXX_full.mp4` long-form videos (scheduled 1 day after each story's Part 8)"
            if compilations else ""
        )
        notes = (
            f"Automated Comedy-Horror Roblox Shorts weekly batch **{batch_id}** ({batch_title}).\n\n"
            f"- **Stories:** #{first_story:03d} through #{last_story_new:03d} (7 stories x 8 parts = 56 vertical Shorts)\n"
            f"- **Shorts Schedule:** 1 public Short/day from `{first_day}` through `{last_day}` at `{pub_time}` (7:00 PM IST)"
            f"{comp_note}"
        )
        # Ensure release exists
        chk = run(["gh", "release", "view", release_tag, "--json", "assets"], check=False, capture=True)
        if chk.returncode != 0:
            run(["gh", "release", "create", release_tag, "--title", f"{release_tag}: {batch_title}", "--notes", notes])
            existing = []
        else:
            existing = json.loads(chk.stdout).get("assets", [])

        existing_names = {a["name"] for a in existing}
        needed_names = {p.name for p in mp4_paths}
        if needed_names.issubset(existing_names):
            asset_urls = {a["name"]: a["url"] for a in existing}
        elif args.use_staging:
            asset_urls = upload_via_staging_branch(release_tag, mp4_paths)
        else:
            # Try direct upload first; fall back automatically to staging branch workflow on 401
            test_up = run(["gh", "release", "upload", release_tag, "--clobber", str(mp4_paths[0])], check=False, capture=True)
            if test_up.returncode != 0:
                print("Direct gh release upload unavailable in this environment; switching to staging branch workflow...", flush=True)
                asset_urls = upload_via_staging_branch(release_tag, mp4_paths)
            else:
                chunk_size = 14
                for start in range(1, len(mp4_paths), chunk_size):
                    chunk = [str(p) for p in mp4_paths[start:start + chunk_size]]
                    run(["gh", "release", "upload", release_tag, "--clobber"] + chunk)
                res = run(["gh", "release", "view", release_tag, "--json", "assets"], capture=True)
                asset_urls = {a["name"]: a["url"] for a in json.loads(res.stdout).get("assets", [])}

    # Build chronological queue entries (Shorts + Full Story compilations using exact same 6-field schema)
    staged_entries: list[tuple[str, int, dict]] = []
    part8_dates: dict[int, dt.date] = {}

    for idx, item in enumerate(items, start=1):
        fname = item["file"]
        url = asset_urls.get(fname)
        if not url:
            raise SystemExit(f"Release asset URL missing for {fname}")
        pub_date = last_date + dt.timedelta(days=idx)
        if int(item["part"]) == PARTS_PER_STORY:
            part8_dates[int(item["story_number"])] = pub_date
        publish_at = f"{pub_date.isoformat()}T{pub_time}"
        staged_entries.append((
            publish_at,
            0,  # Short first when sharing a calendar date with prior story's Full Story
            {
                "download_url": url,
                "title": item["title"],
                "description": item["description"],
                "tags": _format_tags(item.get("tags", [])),
                "publish_at": publish_at,
                "sent": False,
            },
        ))

    for comp in compilations:
        fname = comp["file"]
        snum = int(comp["story_number"])
        url = asset_urls.get(fname)
        if not url:
            raise SystemExit(f"Release asset URL missing for compilation {fname}")
        p8_date = part8_dates.get(snum)
        if p8_date is None:
            raise SystemExit(f"Cannot schedule compilation {fname}: Part 8 date missing for story {snum}")
        # Scheduled exactly 1 day after Part 8 of that story goes live!
        comp_date = p8_date + dt.timedelta(days=1)
        publish_at = f"{comp_date.isoformat()}T{pub_time}"
        staged_entries.append((
            publish_at,
            1,
            {
                "download_url": url,
                "title": comp["title"],
                "description": comp["description"],
                "tags": _format_tags(comp.get("tags", [])),
                "publish_at": publish_at,
                "sent": False,
            },
        ))

    staged_entries.sort(key=lambda t: (t[0], t[1]))
    new_entries = [entry for _, _, entry in staged_entries]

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
        print(
            f"DRY-RUN OK: {release_tag}, {len(items)} Shorts + {len(compilations)} Full Story compilations "
            f"= {len(new_entries)} queue entries ({new_entries[0]['publish_at']} .. {new_entries[-1]['publish_at']})"
        )
        print("DRY-RUN STATE:", json.dumps(new_state))
        return

    save_json(QUEUE_PATH, queue)
    save_json(STATE_PATH, new_state)
    print(
        f"Appended {len(new_entries)} entries ({len(items)} Shorts + {len(compilations)} Full Story compilations) "
        f"to {QUEUE_PATH} (total={len(queue)}) and updated {STATE_PATH} -> {last_day}"
    )

    if not args.no_push:
        run(["git", "add", "state.json", "queue.json"])
        run(["git", "commit", "-m", f"Queue {release_tag} ({len(items)} Shorts + {len(compilations)} Full Story compilations: {first_day} to {last_day})"])
        run(["git", "push", "origin", "main"])
        print("Pushed to main — daily-schedule.yml will dispatch 8 videos/day to Make.com.")


if __name__ == "__main__":
    main()
