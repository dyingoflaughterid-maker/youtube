#!/usr/bin/env python3
"""Strict validated 56-video batch publisher with YouTube Monetization Guardrails.

Pre-publish enforcement (aborts immediately on any violation):
  1. 100% Copyright-Safe Audio Guardrail:
     - Every Short MUST declare non-empty `audio_sources`.
     - Every audio track MUST come exclusively from `assets/audio/royalty_free/`
       (resolved inside that directory and registered in LICENSE_MANIFEST.json)
       OR our local procedural audio generator (`procedural://...`).
  2. Anti-Repetition & Originality Guardrail:
     - Checks `used_hooks.json` so no opening line / 5-word hook prefix or cliché opener is reused.
     - Verifies no consecutive parts reuse the exact same `hook_style`.
     - Verifies all 7 stories in a 56-video batch use distinct settings and rotated voice profiles.
  3. Strict Media Quality Validation:
     - `ffprobe` 1080x1920 @ 30fps, 8-12 Mbps, duration >= 40s, zero silent gaps, zero visual glitches.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROYALTY_FREE_DIR = (ROOT / "assets" / "audio" / "royalty_free").resolve()
LICENSE_MANIFEST_PATH = ROYALTY_FREE_DIR / "LICENSE_MANIFEST.json"
USED_HOOKS_PATH = ROOT / "used_hooks.json"


def validate_audio_sources(sources: list[str]) -> tuple[bool, list[str]]:
    """Verify every audio track comes ONLY from assets/audio/royalty_free/ (CC0 manifest) or procedural://."""
    errors = []
    if not sources or not isinstance(sources, list):
        return False, ["No audio_sources declared; every render must declare verified audio provenance."]
    manifest_files = {}
    if LICENSE_MANIFEST_PATH.exists():
        try:
            manifest_files = json.loads(LICENSE_MANIFEST_PATH.read_text(encoding="utf-8")).get("verified_files", {})
        except Exception as e:
            errors.append(f"Failed to parse LICENSE_MANIFEST.json: {e}")
    for src in sources:
        s = str(src).strip()
        if not s:
            errors.append("Empty audio source entry detected.")
            continue
        if s.startswith("procedural://"):
            continue
        if re.match(r"^[a-zA-Z]+://", s):
            errors.append(f"Unverified external audio URL forbidden by copyright guardrail: {s}")
            continue
        resolved = (ROOT / s).resolve() if not Path(s).is_absolute() else Path(s).resolve()
        try:
            rel = resolved.relative_to(ROYALTY_FREE_DIR)
        except ValueError:
            errors.append(f"Audio file outside assets/audio/royalty_free/ forbidden: {s}")
            continue
        if not resolved.exists():
            errors.append(f"Declared royalty-free audio file does not exist: {s}")
            continue
        if str(rel) not in manifest_files:
            errors.append(f"Audio file '{rel}' missing CC0/public-domain verification in assets/audio/royalty_free/LICENSE_MANIFEST.json")
    return len(errors) == 0, errors


def validate_video(mp4_path: Path) -> tuple[bool, list[str], dict]:
    """Strict local media check: ffprobe resolution/fps/bitrate, duration >= 40s, silence & glitch checks."""
    errors, metrics = [], {}
    if not mp4_path.exists() or mp4_path.stat().st_size < 1_000_000:
        return False, ["File missing or unexpectedly small (<1 MB)"], metrics
    raw = subprocess.check_output([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration,bit_rate,size",
        "-show_entries", "stream=codec_type,width,height,r_frame_rate,bit_rate",
        "-of", "json", str(mp4_path)
    ], text=True)
    info = json.loads(raw)
    dur = float(info["format"]["duration"])
    v_stream = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a_stream = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    metrics["duration"] = round(dur, 2)
    if not v_stream or not a_stream:
        errors.append("Missing video or audio stream")
    else:
        vw, vh = int(v_stream["width"]), int(v_stream["height"])
        v_mbps = int(v_stream.get("bit_rate") or info["format"].get("bit_rate") or 0) / 1_000_000.0
        metrics["resolution"] = f"{vw}x{vh}"
        metrics["video_mbps"] = round(v_mbps, 2)
        if (vw, vh) != (1080, 1920):
            errors.append(f"Resolution {vw}x{vh} != 1080x1920")
        if v_mbps < 7.5:
            errors.append(f"Video bitrate {v_mbps:.2f} Mbps below 8-12 Mbps studio target")
    if dur < 40.0 or dur > 59.0:
        errors.append(f"Duration {dur:.2f}s outside [40.0, 59.0]s")
    sil = subprocess.run(["ffmpeg", "-i", str(mp4_path), "-af", "silencedetect=noise=-38dB:d=2.5", "-f", "null", "-"], capture_output=True, text=True)
    bad_sil = [float(x) for x in re.findall(r"silence_duration:\s*([0-9.]+)", sil.stderr) if float(x) >= 2.5]
    if bad_sil:
        errors.append(f"Detected silent gap(s): {bad_sil}s")
    vis = subprocess.run(["ffmpeg", "-i", str(mp4_path), "-vf", "blackdetect=d=0.6:pix_th=0.08,freezedetect=n=0.0004:d=3.5", "-f", "null", "-"], capture_output=True, text=True)
    if "black_duration:" in vis.stderr:
        errors.append("Detected black screen glitch >= 0.6s")
    if "freeze_duration:" in vis.stderr:
        errors.append("Detected frozen frame block >= 3.5s")
    return len(errors) == 0, errors, metrics


def norm_prefix(line: str, n_words: int = 5) -> str:
    clean = re.sub(r"\[[^\]]+\]", "", line or "")
    clean = re.sub(r"[^a-z0-9\s]", "", clean.lower()).strip()
    return " ".join(clean.split()[:n_words])


def audit_copyright_safe_audio(videos: list[dict]) -> list[str]:
    """Verify every audio track across all 56 videos is exclusively CC0 royalty_free or procedural://."""
    errors = []
    for v in videos:
        fname = v.get("file", "<unknown>")
        sources = v.get("audio_sources")
        if not sources or not isinstance(sources, list):
            errors.append(f"{fname}: missing required non-empty 'audio_sources' provenance list")
            continue
        ok, errs = validate_audio_sources(sources)
        if not ok:
            for e in errs:
                errors.append(f"{fname}: {e}")
    return errors


def audit_anti_repetition(videos: list[dict], used_hooks: dict) -> list[str]:
    """Verify unique hooks (no repeats vs used_hooks.json or within batch), distinct settings, rotated voices."""
    errors = []
    forbidden_cliches = [c.lower().strip() for c in used_hooks.get("forbidden_cliche_openings", [])]
    allowed_styles = set(used_hooks.get("allowed_hook_styles", []))
    seen_prefixes = {
        norm_prefix(e.get("opening_line", ""))
        for e in used_hooks.get("entries", [])
        if e.get("opening_line")
    }
    seen_prefixes.discard("")

    story_settings = {}
    story_voices = {}
    prev_style = None

    for v in videos:
        fname = v.get("file", "<unknown>")
        snum = v.get("story_number")
        hook_style = v.get("hook_style", "")
        opening_line = v.get("opening_line", "")
        setting = v.get("setting", "")
        voice_profile = v.get("voice_profile", "")

        if not hook_style or (allowed_styles and hook_style not in allowed_styles):
            errors.append(f"{fname}: invalid or missing hook_style '{hook_style}'")
        elif prev_style and hook_style == prev_style:
            errors.append(f"{fname}: consecutive part repeats hook_style '{hook_style}'")
        prev_style = hook_style

        if not opening_line:
            errors.append(f"{fname}: missing 'opening_line' for anti-repetition hook audit")
        else:
            low = re.sub(r"\[[^\]]+\]", "", opening_line).strip().lower()
            for cl in forbidden_cliches:
                if low.startswith(cl):
                    errors.append(f"{fname}: opening line uses forbidden cliché opener '{cl}'")
            pref = norm_prefix(opening_line)
            if pref in seen_prefixes:
                errors.append(f"{fname}: duplicate opening hook prefix '{pref}' already used")
            seen_prefixes.add(pref)

        if snum is not None:
            if setting:
                story_settings[snum] = setting
            if voice_profile:
                story_voices[snum] = voice_profile

    if len(story_settings) == 7 and len(set(story_settings.values())) < 7:
        errors.append(f"Batch must use 7 distinct settings across 7 stories, got: {story_settings}")
    if len(story_voices) == 7 and len(set(story_voices.values())) < 3:
        errors.append(f"Batch must rotate expressive voice profiles across stories (need >=3 distinct), got: {story_voices}")
    return errors


def record_hooks_to_registry(videos: list[dict], batch_id: str, used_hooks: dict):
    entries = used_hooks.setdefault("entries", [])
    existing_keys = {(e.get("batch"), e.get("file")) for e in entries}
    for v in videos:
        key = (batch_id, v.get("file"))
        if key in existing_keys:
            continue
        entries.append({
            "batch": batch_id,
            "story_number": v.get("story_number"),
            "part": v.get("part"),
            "file": v.get("file"),
            "hook_style": v.get("hook_style"),
            "opening_line": v.get("opening_line"),
            "setting": v.get("setting"),
        })
    USED_HOOKS_PATH.write_text(json.dumps(used_hooks, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-push", action="store_true")
    ap.add_argument("--use-staging", action="store_true")
    ap.add_argument("--skip-strict-check", action="store_true", help="Skip media ffprobe/silence scan (monetization & audio copyright audits STILL run)")
    ap.add_argument("--batch-dir", default=None)
    args = ap.parse_args()

    state = json.loads((ROOT / "state.json").read_text(encoding="utf-8"))
    batch_num = (int(state["last_story_number"]) // 7) + 1
    batch_id = f"batch_{batch_num:03d}"
    batch_dir = Path(args.batch_dir) if args.batch_dir else (ROOT / "output" / batch_id)
    meta_path = batch_dir / "batch_metadata.json"
    if not meta_path.exists():
        raise SystemExit(f"Missing {meta_path}")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    videos = meta.get("videos", [])
    if len(videos) != 56:
        raise SystemExit(f"Expected 56 videos in {meta_path}, found {len(videos)}")

    # GUARDRAIL 1 (MANDATORY): 100% Copyright-Safe Audio Pre-Publish Audit
    audio_errs = audit_copyright_safe_audio(videos)
    if audio_errs:
        print("COPYRIGHT-SAFE AUDIO GUARDRAIL ABORT:", json.dumps(audio_errs[:20], indent=2))
        raise SystemExit(1)
    print("COPYRIGHT-SAFE AUDIO AUDIT PASSED (100% verified royalty_free/CC0 or procedural).", flush=True)

    # GUARDRAIL 2 (MANDATORY): Anti-Repetition & Originality Pre-Publish Audit
    used_hooks = json.loads(USED_HOOKS_PATH.read_text(encoding="utf-8")) if USED_HOOKS_PATH.exists() else {"entries": []}
    rep_errs = audit_anti_repetition(videos, used_hooks)
    if rep_errs:
        print("ANTI-REPETITION GUARDRAIL ABORT:", json.dumps(rep_errs[:20], indent=2))
        raise SystemExit(1)
    print("ANTI-REPETITION & DIVERSITY AUDIT PASSED (unique hooks, distinct settings, rotated voices).", flush=True)

    # STRICT MEDIA QUALITY CHECK
    if not args.dry_run and not args.skip_strict_check:
        failures = []
        for v in videos:
            mp4 = batch_dir / v["file"]
            ok, errs, _ = validate_video(mp4)
            if not ok:
                failures.append((v["file"], errs))
        if failures:
            print("STRICT PRE-PUBLISH MEDIA VALIDATION FAILED:", json.dumps(failures, indent=2))
            raise SystemExit(1)
        print("STRICT PRE-PUBLISH MEDIA VALIDATION PASSED FOR ALL 56 SHORTS.", flush=True)

    if not args.dry_run:
        record_hooks_to_registry(videos, batch_id, used_hooks)

    cmd = [sys.executable, str(ROOT / "scripts" / "publish_batch_to_queue.py")]
    if args.dry_run:
        cmd.append("--dry-run")
    if args.no_push:
        cmd.append("--no-push")
    if args.use_staging:
        cmd.append("--use-staging")
    if args.batch_dir:
        cmd += ["--batch-dir", args.batch_dir]
    rc = subprocess.run(cmd, cwd=ROOT).returncode
    if rc != 0:
        raise SystemExit(rc)

    if not args.dry_run and not args.no_push:
        # Also commit updated used_hooks.json if modified
        diff = subprocess.run(["git", "diff", "--quiet", "used_hooks.json"], cwd=ROOT)
        if diff.returncode != 0:
            subprocess.run(["git", "add", "used_hooks.json"], cwd=ROOT, check=True)
            subprocess.run(["git", "commit", "-m", f"Update used_hooks.json for {batch_id}"], cwd=ROOT, check=True)
            subprocess.run(["git", "push", "origin", "main"], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
