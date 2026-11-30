#!/usr/bin/env python3
"""Strict validated 56-video batch publisher for the upgraded roblox-comedy-horror-shorts pipeline.

Runs strict validation (`ffprobe`, duration >= 40s, bitrate check, silence/blackout/freeze glitch checks)
across all 56 rendered `.mp4` files before delegating release upload + queue.json + state.json push to
`scripts/publish_batch_to_queue.py`.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from cinematic_renderer import validate_video


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-push", action="store_true")
    ap.add_argument("--use-staging", action="store_true")
    ap.add_argument("--skip-strict-check", action="store_true", help="Skip silence/freeze scan (only ffprobe)")
    ap.add_argument("--batch-dir", default=None)
    args = ap.parse_args()

    state = json.loads((ROOT / "state.json").read_text(encoding="utf-8"))
    batch_num = (int(state["last_story_number"]) // 7) + 1
    batch_dir = Path(args.batch_dir) if args.batch_dir else (ROOT / "output" / f"batch_{batch_num:03d}")
    meta_path = batch_dir / "batch_metadata.json"
    if not meta_path.exists():
        raise SystemExit(f"Missing {meta_path}")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    videos = meta.get("videos", [])
    if len(videos) != 56:
        raise SystemExit(f"Expected 56 videos in {meta_path}, found {len(videos)}")

    if not args.dry_run and not args.skip_strict_check:
        failures = []
        for v in videos:
            mp4 = batch_dir / v["file"]
            ok, errs, metrics = validate_video(mp4)
            if not ok:
                failures.append((v["file"], errs))
        if failures:
            print("STRICT PRE-PUBLISH VALIDATION FAILED:", json.dumps(failures, indent=2))
            raise SystemExit(1)
        print("STRICT PRE-PUBLISH VALIDATION PASSED FOR ALL 56 SHORTS.", flush=True)

    cmd = [sys.executable, str(ROOT / "scripts" / "publish_batch_to_queue.py")]
    if args.dry_run:
        cmd.append("--dry-run")
    if args.no_push:
        cmd.append("--no-push")
    if args.use_staging:
        cmd.append("--use-staging")
    if args.batch_dir:
        cmd += ["--batch-dir", args.batch_dir]
    raise SystemExit(subprocess.run(cmd, cwd=ROOT).returncode)


if __name__ == "__main__":
    main()
