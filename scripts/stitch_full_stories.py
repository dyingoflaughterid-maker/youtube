#!/usr/bin/env python3
"""Auto-stitch Parts 1-8 of each Comedy-Horror Roblox story into a 16:9 (1920x1080) Full Story compilation.

Zero extra pipeline setup:
  - Concatenates story_XXX_part_01.mp4 .. story_XXX_part_08.mp4 cleanly via FFmpeg.
  - Converts 9:16 (1080x1920) vertical frames to 16:9 (1920x1080) with a smooth darkened blurred
    background so it plays cleanly as a regular 5-7 minute long-form YouTube video.
  - Encodes with crisp VBR capped safely under 90 MB for 7-minute videos (GitHub Release + staging safe).
  - Writes/updates `compilations` entries in `batch_metadata.json` so `publish_batch_to_queue.py`
    uploads each `story_XXX_full.mp4` to the exact same GitHub Release and schedules it in `queue.json`
    1 day after Part 8 goes live — zero changes to GitHub Actions or Make.com.
"""
import argparse
import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET_W, TARGET_H = 1920, 1080
TARGET_FPS = 30
AUDIO_SR = 48000

DEFAULT_LONGFORM_TAGS = [
    "roblox",
    "roblox horror",
    "roblox stories",
    "comedy horror",
    "full story",
    "roblox animation",
]


def probe_video(mp4_path: Path) -> dict:
    raw = subprocess.check_output([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration,bit_rate,size",
        "-show_entries", "stream=codec_type,width,height,r_frame_rate",
        "-of", "json", str(mp4_path),
    ], text=True)
    info = json.loads(raw)
    v_stream = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), None)
    return {
        "duration": round(float(info["format"]["duration"]), 2),
        "size_mb": round(int(info["format"]["size"]) / (1024 * 1024), 2),
        "width": int(v_stream["width"]) if v_stream else 0,
        "height": int(v_stream["height"]) if v_stream else 0,
        "has_video": v_stream is not None,
        "has_audio": a_stream is not None,
    }


def validate_compilation(mp4_path: Path, min_duration: float = 150.0, max_duration: float = 540.0) -> tuple[bool, list[str], dict]:
    """Validate a stitched 16:9 Full Story compilation video."""
    errors = []
    if not mp4_path.exists() or mp4_path.stat().st_size < 500_000:
        return False, ["Compilation file missing or unexpectedly small"], {}
    metrics = probe_video(mp4_path)
    if not metrics["has_video"] or not metrics["has_audio"]:
        errors.append("Compilation missing video or audio stream")
    if (metrics["width"], metrics["height"]) != (TARGET_W, TARGET_H):
        errors.append(f"Compilation resolution {metrics['width']}x{metrics['height']} != {TARGET_W}x{TARGET_H}")
    if metrics["duration"] < min_duration or metrics["duration"] > max_duration:
        errors.append(f"Compilation duration {metrics['duration']}s outside [{min_duration}, {max_duration}]s")
    if metrics["size_mb"] > 98.0:
        errors.append(f"Compilation size {metrics['size_mb']} MB exceeds 98 MB staging safety threshold")
    return len(errors) == 0, errors, metrics


def stitch_parts_to_16x9(part_paths: list[Path], out_mp4: Path, preset: str = "medium") -> dict:
    """Concatenate vertical Shorts into one crisp 1920x1080 (16:9) blurred-background Full Story MP4."""
    if not part_paths:
        raise ValueError("No input part files provided for stitching.")
    for p in part_paths:
        if not p.exists():
            raise FileNotFoundError(f"Missing part MP4 for Full Story stitch: {p}")

    n = len(part_paths)
    inputs = []
    norm_chains = []
    concat_refs = []
    for idx, p in enumerate(part_paths):
        inputs += ["-i", str(p)]
        # Normalize timestamps, fps, SAR, and audio layout across all 8 parts before concat
        norm_chains.append(
            f"[{idx}:v]scale=1080:1920:force_original_aspect_ratio=decrease,"
            f"pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black,fps={TARGET_FPS},setsar=1,setpts=PTS-STARTPTS[v{idx}]"
        )
        norm_chains.append(
            f"[{idx}:a]aresample={AUDIO_SR}:async=1,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS[a{idx}]"
        )
        concat_refs.append(f"[v{idx}][a{idx}]")

    filter_parts = norm_chains + [
        f"{''.join(concat_refs)}concat=n={n}:v=1:a=1[vc][ac]",
        "[vc]split=2[bg][fg]",
        f"[bg]scale={TARGET_W}:{TARGET_H}:force_original_aspect_ratio=increase,"
        f"crop={TARGET_W}:{TARGET_H},boxblur=28:4,eq=brightness=-0.12:saturation=0.90[bg_blur]",
        f"[fg]scale=-2:{TARGET_H}:flags=lanczos[fg_sharp]",
        "[bg_blur][fg_sharp]overlay=(W-w)/2:(H-h)/2,format=yuv420p[vout]",
    ]

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-loglevel", "error", "-y",
        *inputs,
        "-filter_complex", ";".join(filter_parts),
        "-map", "[vout]", "-map", "[ac]",
        "-r", str(TARGET_FPS),
        "-c:v", "libx264", "-profile:v", "high", "-preset", preset,
        "-crf", "22", "-maxrate", "1800k", "-bufsize", "3600k",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-ar", str(AUDIO_SR), "-ac", "2",
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    return probe_video(out_mp4)


def _derive_story_title(story_parts: list[dict], story_number: int) -> str:
    for p in story_parts:
        st = str(p.get("story_title", "")).strip()
        if st:
            return st
    # Fallback: strip Part X/8 and #Shorts from Part 1 title
    raw = str(story_parts[0].get("title", f"Roblox Horror Story #{story_number:03d}"))
    clean = re.sub(r"\(Part\s*\d+/\d+[^)]*\)", "", raw, flags=re.I)
    clean = re.sub(r"#[A-Za-z0-9_]+", "", clean).strip(" -!:")
    return clean or f"Roblox Comedy-Horror Story #{story_number:03d}"


def build_compilation_metadata(story_number: int, story_parts: list[dict], out_file_name: str, duration_sec: float = 0.0) -> dict:
    """Build standard queue-compatible metadata for a 16:9 Full Story compilation."""
    story_parts = sorted(story_parts, key=lambda x: int(x.get("part", 0)))
    story_title = _derive_story_title(story_parts, story_number)
    full_title = story_title if "(FULL STORY)" in story_title.upper() else f"{story_title} (FULL STORY)"

    setting = next((p.get("setting", "") for p in story_parts if p.get("setting")), "a haunted Roblox server")
    trigger_q = next(
        (p.get("comment_trigger", "").strip() for p in reversed(story_parts) if p.get("comment_trigger")),
        "Which part had the wildest twist?",
    )
    # Strip any hashtags from part descriptions and keep description tight with 4 long-form hashtags
    description = (
        f"Watch all 8 parts of {story_title} stitched together into one uninterrupted Roblox comedy-horror movie set in {setting}. "
        f"{trigger_q} #RobloxHorror #RobloxStories #RobloxAnimation #FullStory"
    )
    audio_sources = sorted({
        src
        for p in story_parts
        for src in (p.get("audio_sources") or [])
        if str(src).strip()
    })
    return {
        "file": out_file_name,
        "story_number": int(story_number),
        "story_title": story_title,
        "title": full_title,
        "description": description,
        "tags": list(DEFAULT_LONGFORM_TAGS),
        "comment_trigger": trigger_q,
        "part_count": len(story_parts),
        "duration_sec": round(duration_sec, 2),
        "audio_sources": audio_sources or ["procedural://ambient_horror_bed", "procedural://sfx_scene_impacts"],
    }


def stitch_batch_compilations(batch_dir: Path, force: bool = False, dry_run: bool = False, preset: str = "medium") -> list[dict]:
    """Stitch all stories (8 parts each) in batch_dir into story_XXX_full.mp4 and update batch_metadata.json."""
    meta_path = batch_dir / "batch_metadata.json"
    if not meta_path.exists():
        raise FileNotFoundError(f"Missing {meta_path}")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    videos = meta.get("videos", [])
    by_story: dict[int, list[dict]] = defaultdict(list)
    for v in videos:
        by_story[int(v["story_number"])].append(v)

    existing_by_story = {
        int(c["story_number"]): c
        for c in meta.get("compilations", [])
        if "story_number" in c
    }

    compilations = []
    for snum in sorted(by_story.keys()):
        parts = sorted(by_story[snum], key=lambda x: int(x["part"]))
        if len(parts) != 8:
            raise ValueError(f"Story #{snum:03d} expected 8 parts for Full Story compilation, found {len(parts)}")
        out_name = f"story_{snum:03d}_full.mp4"
        out_mp4 = batch_dir / out_name
        part_paths = [batch_dir / p["file"] for p in parts]

        dur = 0.0
        if not dry_run:
            if out_mp4.exists() and not force:
                ok, errs, metrics = validate_compilation(out_mp4)
                if ok:
                    print(f"SKIP {out_name} (already stitched & valid: {metrics})", flush=True)
                    dur = metrics["duration"]
                else:
                    print(f"RE-STITCH {out_name} (existing invalid: {errs})", flush=True)
                    metrics = stitch_parts_to_16x9(part_paths, out_mp4, preset=preset)
                    dur = metrics["duration"]
            else:
                print(f"STITCHING {out_name} from {len(part_paths)} parts -> 1920x1080 (16:9 blurred bg)...", flush=True)
                metrics = stitch_parts_to_16x9(part_paths, out_mp4, preset=preset)
                ok, errs, metrics = validate_compilation(out_mp4)
                if not ok:
                    raise RuntimeError(f"Compilation validation failed for {out_name}: {errs}")
                dur = metrics["duration"]
                print(f"  STITCH_OK {out_name}: {metrics}", flush=True)

        entry = build_compilation_metadata(snum, parts, out_name, duration_sec=dur)
        # Preserve any hand-crafted custom title/description if already present in batch_metadata.json
        if snum in existing_by_story:
            prev = existing_by_story[snum]
            for k in ("title", "description", "tags", "story_title"):
                if prev.get(k):
                    entry[k] = prev[k]
        compilations.append(entry)

    meta["compilations"] = compilations
    if not dry_run:
        meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return compilations


def main():
    ap = argparse.ArgumentParser(description="Stitch 8-part vertical Shorts into 16:9 Full Story compilations.")
    ap.add_argument("--batch-dir", default=None, help="Batch directory containing batch_metadata.json and part MP4s")
    ap.add_argument("--inputs", nargs="+", default=None, help="Explicit list of part MP4 files to stitch")
    ap.add_argument("--output", default=None, help="Output MP4 path when using --inputs")
    ap.add_argument("--preset", default="medium", help="x264 preset (default: medium)")
    ap.add_argument("--force", action="store_true", help="Re-stitch even if story_XXX_full.mp4 exists")
    ap.add_argument("--dry-run", action="store_true", help="Compute compilation metadata without invoking FFmpeg")
    args = ap.parse_args()

    if args.inputs and args.output:
        metrics = stitch_parts_to_16x9([Path(p) for p in args.inputs], Path(args.output), preset=args.preset)
        print("STITCH_COMPLETE:", json.dumps(metrics))
        return

    if args.batch_dir:
        comps = stitch_batch_compilations(Path(args.batch_dir), force=args.force, dry_run=args.dry_run, preset=args.preset)
        print(f"STITCHED {len(comps)} FULL STORY COMPILATIONS.")
        return

    ap.error("Provide either --batch-dir or both --inputs and --output")


if __name__ == "__main__":
    main()
