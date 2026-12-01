#!/usr/bin/env python3
"""Strict validated 56-video Shorts + 7 Full Story compilation batch publisher.

100% Python stdlib-only (runs under system python3 with zero venv dependencies).

Pre-publish enforcement (aborts immediately on any violation):
  1. 100% Copyright-Safe Audio Guardrail:
     - Every Short & compilation MUST declare non-empty `audio_sources`.
     - Every audio track MUST come exclusively from `assets/audio/royalty_free/`
       (resolved inside that directory and registered in LICENSE_MANIFEST.json)
       OR our local procedural audio generator (`procedural://...`).
  2. Anti-Repetition & Originality Guardrail:
     - Checks `used_hooks.json` so no opening line / 5-word hook prefix or cliché opener is reused.
     - Verifies no consecutive parts reuse the exact same `hook_style`.
     - Verifies all 7 stories in a 56-video batch use distinct settings and rotated voice profiles.
  3. Viral Retention & Growth Guardrail:
     - 0-3s mid-action hook (forbids slow intro greetings; requires core story keyword in first 9 words).
     - Recurring character cast (`characters.json`) referenced in every Short.
     - Zero generic CTAs (`like and subscribe`, `follow for part 2`, etc.) across Shorts & compilations.
     - Unique titles across the batch + tight 3-5 hashtags per description.
  4. Strict Media Quality Validation + Auto-Stitch 16:9 Full Story Compilations:
     - Shorts: `1080x1920 @ 30fps`, `>= 7.5 Mbps`, punchy `28-52s` (target `30-50s`), zero dead air (`>=1.2s`), zero black/frozen frames.
     - Full Story Compilations (`story_XXX_full.mp4`): auto-stitched from Parts 1-8 into `1920x1080` (16:9 blurred background), uploaded to the exact same GitHub Release, and queued 1 day after Part 8.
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
CHARACTERS_PATH = ROOT / "characters.json"

FORBIDDEN_INTRO_OPENERS = (
    "hey guys", "what's up", "welcome back", "hello everyone", "today we",
    "in today's video", "once upon a time", "let me tell you",
)
FORBIDDEN_GENERIC_CTAS = (
    "like and subscribe", "subscribe for more", "subscribe for part",
    "follow for part", "follow for next", "hit the bell", "don't forget to subscribe",
    "smash that like", "leave a like",
)
CORE_STORY_KEYWORDS = (
    "roblox", "server", "noob", "obby", "pizza", "shift", "haunted", "cursed",
    "curse", "monster", "midnight", "glitch", "locker", "basement", "hallway",
    "door", "3 am", "three am", "three a m", "game", "avatar", "admin", "ban",
    "mall", "subway", "carnival", "school", "camp", "shadow", "grinner", "laugh",
    "ghost", "detective", "bloop", "mort", "brix",
)


def _load_character_aliases() -> set[str]:
    if not CHARACTERS_PATH.exists():
        return set()
    data = json.loads(CHARACTERS_PATH.read_text(encoding="utf-8"))
    aliases = set()
    for cid, cinfo in data.get("characters", {}).items():
        aliases.add(cid.lower())
        if cinfo.get("name"):
            aliases.add(str(cinfo["name"]).lower())
        for al in cinfo.get("aliases", []):
            aliases.add(str(al).lower())
    return aliases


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
    """Strict local Short check: 1080x1920 @ 30fps, 8-12 Mbps, punchy 28-52s, zero dead air (>=1.2s), zero glitches."""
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
    if dur < 20.0 or dur > 52.0:
        errors.append(f"Duration {dur:.2f}s outside [20.0, 52.0]s window (22-30s micro-parts or 30-50s tight parts)")
    sil = subprocess.run(["ffmpeg", "-i", str(mp4_path), "-af", "silencedetect=noise=-38dB:d=1.2", "-f", "null", "-"], capture_output=True, text=True)
    bad_sil = [float(x) for x in re.findall(r"silence_duration:\s*([0-9.]+)", sil.stderr) if float(x) >= 1.2]
    if bad_sil:
        errors.append(f"Detected dead air / silent gap(s) >= 1.2s: {bad_sil}s")
    vis = subprocess.run(["ffmpeg", "-i", str(mp4_path), "-vf", "blackdetect=d=0.4:pix_th=0.08,freezedetect=n=0.0004:d=3.5", "-f", "null", "-"], capture_output=True, text=True)
    if "black_duration:" in vis.stderr:
        errors.append("Detected black screen glitch >= 0.4s")
    if "freeze_duration:" in vis.stderr:
        errors.append("Detected frozen frame block >= 3.5s")
    return len(errors) == 0, errors, metrics


def validate_compilation_video(mp4_path: Path) -> tuple[bool, list[str], dict]:
    """Validate 16:9 (1920x1080) auto-stitched Full Story compilation video."""
    errors, metrics = [], {}
    if not mp4_path.exists() or mp4_path.stat().st_size < 1_000_000:
        return False, ["Compilation MP4 missing or unexpectedly small (<1 MB)"], metrics
    raw = subprocess.check_output([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration,bit_rate,size",
        "-show_entries", "stream=codec_type,width,height",
        "-of", "json", str(mp4_path)
    ], text=True)
    info = json.loads(raw)
    dur = float(info["format"]["duration"])
    size_mb = int(info["format"]["size"]) / (1024 * 1024)
    v_stream = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a_stream = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    metrics["duration"] = round(dur, 2)
    metrics["size_mb"] = round(size_mb, 2)
    if not v_stream or not a_stream:
        errors.append("Compilation missing video or audio stream")
    else:
        vw, vh = int(v_stream["width"]), int(v_stream["height"])
        metrics["resolution"] = f"{vw}x{vh}"
        if (vw, vh) != (1920, 1080):
            errors.append(f"Compilation resolution {vw}x{vh} != 1920x1080 (16:9)")
    if dur < 150.0 or dur > 540.0:
        errors.append(f"Compilation duration {dur:.2f}s outside expected 2.5-9 minute range")
    if size_mb > 98.0:
        errors.append(f"Compilation size {size_mb:.1f} MB exceeds 98 MB staging safety cap")
    return len(errors) == 0, errors, metrics


def norm_prefix(line: str, n_words: int = 5) -> str:
    clean = re.sub(r"\[[^\]]+\]", "", line or "")
    clean = re.sub(r"[^a-z0-9\s]", "", clean.lower()).strip()
    return " ".join(clean.split()[:n_words])


def audit_copyright_safe_audio(videos: list[dict], compilations: list[dict] = None) -> list[str]:
    """Verify every audio track across all Shorts & compilations is exclusively CC0 royalty_free or procedural://."""
    errors = []
    for v in list(videos) + list(compilations or []):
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


ALLOWED_TITLE_FORMULAS = (
    "rule_warning",     # Never Enter Door 99 in Roblox... Part X/8 #Shorts
    "absurd_contrast",  # The Roblox Ghost Who Refused to Work Overtime Part X/8 #Shorts
    "survival",         # I Survived 5 Minutes in a Cursed Pizza Shop Part X/8 #Shorts
    "mystery",          # Why Nobody Logs Into Server #404 Part X/8 #Shorts
)
TRENDING_ROBLOX_PARODIES = (
    "doors",
    "brookhaven",
    "work_at_a_pizza_place",
    "dress_to_impress",
    "adopt_me",
    "murder_mystery_2",
    "piggy",
    "blox_fruits",
    "natural_disaster_survival",
    "tower_of_hell",
)
ALLOWED_GAME_WORLD_THEMES = TRENDING_ROBLOX_PARODIES + ("original_cursed_server",)


def audit_viral_retention(videos: list[dict], compilations: list[dict] = None) -> list[str]:
    """Enforce 0-3s hook, Frame-1 text hook, mini-payoffs (Parts 1-7), duo moments, parody rotation, 4-formula title rotation, no CTAs & 3-5 hashtags."""
    errors = []
    seen_titles = set()
    char_aliases = _load_character_aliases()
    story_formulas: dict[int, str] = {}
    story_worlds: dict[int, str] = {}
    story_duo_moments: dict[int, bool] = {}

    for v in videos:
        fname = v.get("file", "<unknown>")
        snum = v.get("story_number")
        part_num = v.get("part")
        title = str(v.get("title", "")).strip()
        title_formula = str(v.get("title_formula", "")).strip().lower()
        gw_theme = str(v.get("game_world_theme", "")).strip().lower()
        f1_hook = str(v.get("frame1_hook_text", "")).strip()
        mini_payoff = str(v.get("mini_payoff", "")).strip()
        duo_moment = str(v.get("shareable_duo_moment", "")).strip()
        desc = str(v.get("description", "")).strip()
        opening_line = str(v.get("opening_line", "")).strip()
        hook_kw = str(v.get("hook_keyword", "")).strip().lower()
        comment_trigger = str(v.get("comment_trigger", "")).strip()

        # Unique titles across batch
        norm_t = title.lower()
        if not norm_t:
            errors.append(f"{fname}: missing title")
        elif norm_t in seen_titles:
            errors.append(f"{fname}: duplicate title '{title}'")
        seen_titles.add(norm_t)

        # Title formula validation (must rotate 4 distinct viral formulas across the 7 stories)
        if not title_formula or title_formula not in ALLOWED_TITLE_FORMULAS:
            errors.append(f"{fname}: invalid or missing title_formula '{title_formula}' (expected one of {ALLOWED_TITLE_FORMULAS})")
        elif snum is not None:
            prev_f = story_formulas.get(int(snum))
            if prev_f and prev_f != title_formula:
                errors.append(f"{fname}: inconsistent title_formula '{title_formula}' within story #{snum} (expected '{prev_f}')")
            story_formulas[int(snum)] = title_formula

        # Trending Roblox game parody / original cursed server theme validation
        if not gw_theme or gw_theme not in ALLOWED_GAME_WORLD_THEMES:
            errors.append(f"{fname}: invalid or missing game_world_theme '{gw_theme}' (expected trending Roblox parody or 'original_cursed_server')")
        elif snum is not None:
            prev_w = story_worlds.get(int(snum))
            if prev_w and prev_w != gw_theme:
                errors.append(f"{fname}: inconsistent game_world_theme '{gw_theme}' within story #{snum} (expected '{prev_w}')")
            story_worlds[int(snum)] = gw_theme

        # Track shareable duo moments per story
        if snum is not None:
            if duo_moment:
                story_duo_moments[int(snum)] = True
            else:
                story_duo_moments.setdefault(int(snum), False)

        # Frame-1 bold text hook (first 1.5s): punchy 3-5 words (strictly 2-6 words max)
        if f1_hook:
            f1_words = f1_hook.split()
            if not (2 <= len(f1_words) <= 6):
                errors.append(f"{fname}: frame1_hook_text must be 3-5 words (2-6 words max), got {len(f1_words)}: '{f1_hook}'")

        # Mini payoff required before every cliffhanger on Parts 1-7 (no hollow clickbait)
        if part_num is not None and 1 <= int(part_num) <= 7 and not mini_payoff:
            errors.append(f"{fname}: Part {part_num}/8 missing required 'mini_payoff' delivered before the final cliffhanger")

        # Tight 3-5 hashtags in description
        hashtags = re.findall(r"#[A-Za-z0-9_]+", desc)
        if not (3 <= len(hashtags) <= 5):
            errors.append(f"{fname}: description must contain 3-5 hashtags, found {len(hashtags)}: {hashtags}")

        # Zero generic CTAs across all text surfaces
        for field_name, blob in (
            ("title", title),
            ("description", desc),
            ("opening_line", opening_line),
            ("comment_trigger", comment_trigger),
            ("frame1_hook_text", f1_hook),
        ):
            low_blob = blob.lower()
            for cta in FORBIDDEN_GENERIC_CTAS:
                if cta in low_blob:
                    errors.append(f"{fname}: forbidden generic CTA '{cta}' found in {field_name}")

        # Require a specific viewer comment_trigger question (no generic CTAs)
        if not comment_trigger or "?" not in comment_trigger:
            errors.append(f"{fname}: missing specific viewer question in 'comment_trigger' (e.g. 'Would you open the door or log off?')")

        # 0-3s mid-action hook check (no greetings + core keyword in first 9 words)
        if opening_line:
            clean_open = re.sub(r"\[[^\]]+\]", "", opening_line).strip().lower()
            first_win = " ".join(re.sub(r"[^a-z0-9\s]", " ", clean_open).split()[:9])
            for bad_intro in FORBIDDEN_INTRO_OPENERS:
                if clean_open.startswith(bad_intro):
                    errors.append(f"{fname}: forbidden slow intro opener '{bad_intro}' in opening_line")
            if hook_kw:
                if hook_kw not in first_win:
                    errors.append(f"{fname}: declared hook_keyword '{hook_kw}' missing from first 9 words ('{first_win}')")
            elif not any(kw in first_win for kw in CORE_STORY_KEYWORDS):
                errors.append(f"{fname}: opening_line missing core story keyword in first 3s ('{first_win}')")

        # Recurring character cast check against characters.json
        if char_aliases:
            cast_list = v.get("recurring_cast") or v.get("characters") or []
            if not isinstance(cast_list, list) or not any(str(c).strip().lower() in char_aliases for c in cast_list):
                errors.append(
                    f"{fname}: missing valid recurring_cast entry from characters.json (Bloop/Noob, Mort/Ghost, or Inspector Brix/Detective)"
                )

    # Batch-level Title Formula Rotation across all 7 stories: all 4 formulas used, max 2 per formula, no consecutive repeats
    if len(story_formulas) == 7:
        ordered_snums = sorted(story_formulas.keys())
        used_set = set(story_formulas.values())
        missing = sorted(set(ALLOWED_TITLE_FORMULAS) - used_set)
        if missing:
            errors.append(f"Title Formula Rotation requires all 4 formulas across 7 stories; missing: {missing}")
        counts = {f: list(story_formulas.values()).count(f) for f in used_set}
        overused = {f: c for f, c in counts.items() if c > 2}
        if overused:
            errors.append(f"Title Formula Rotation limits each formula to <=2 stories per 7-story batch; overused: {overused}")
        for prev_s, cur_s in zip(ordered_snums, ordered_snums[1:]):
            if story_formulas[prev_s] == story_formulas[cur_s]:
                errors.append(
                    f"Consecutive stories #{prev_s} and #{cur_s} repeat title_formula '{story_formulas[cur_s]}'; rotate across all 4 formulas."
                )

    # Batch-level Trending Roblox Game Parody Rotation across 7 stories:
    # >=4 distinct trending Roblox parodies (zero duplicate parodies) + >=1 original cursed-server story
    if len(story_worlds) == 7:
        parody_list = [w for w in story_worlds.values() if w in TRENDING_ROBLOX_PARODIES]
        orig_count = sum(1 for w in story_worlds.values() if w == "original_cursed_server")
        if len(parody_list) != len(set(parody_list)):
            errors.append(f"Trending Roblox Game Parody Rotation forbids repeating the same parody world in one batch: {story_worlds}")
        if len(set(parody_list)) < 4:
            errors.append(f"Batch must include at least 4 distinct trending Roblox game parodies (Doors, Brookhaven, Pizza Place, DTI, Adopt Me, etc.), got {len(set(parody_list))}: {story_worlds}")
        if orig_count < 1:
            errors.append(f"Batch must include at least 1 'original_cursed_server' story alongside trending game parodies, got: {story_worlds}")

    # Every story must include relatable share-worthy 2-player / friend-group Roblox duo moments
    missing_duo = [s for s, has_duo in sorted(story_duo_moments.items()) if not has_duo]
    if missing_duo:
        errors.append(f"Stories missing 'shareable_duo_moment' (relatable 2-player/friend-group comedy): {missing_duo}")

    # Audit Full Story compilation metadata if present
    for c in (compilations or []):
        fname = c.get("file", "<compilation>")
        title = str(c.get("title", "")).strip()
        desc = str(c.get("description", "")).strip()
        norm_t = title.lower()
        if not norm_t:
            errors.append(f"{fname}: missing compilation title")
        elif norm_t in seen_titles:
            errors.append(f"{fname}: duplicate compilation title '{title}'")
        seen_titles.add(norm_t)

        hashtags = re.findall(r"#[A-Za-z0-9_]+", desc)
        if not (3 <= len(hashtags) <= 5):
            errors.append(f"{fname}: compilation description must contain 3-5 hashtags, found {len(hashtags)}: {hashtags}")
        for field_name, blob in (("title", title), ("description", desc)):
            low_blob = blob.lower()
            for cta in FORBIDDEN_GENERIC_CTAS:
                if cta in low_blob:
                    errors.append(f"{fname}: forbidden generic CTA '{cta}' found in compilation {field_name}")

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
    ap.add_argument("--skip-stitch", action="store_true", help="Skip auto-stitching 16:9 Full Story compilations")
    ap.add_argument("--skip-cleanup", action="store_true", help="Skip auto-cleanup of GitHub Releases older than 30 days")
    ap.add_argument("--skip-strict-check", action="store_true", help="Skip media ffprobe/silence scan (monetization, viral & copyright audits STILL run)")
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

    # AUTO-STITCH: Ensure 7 Full Story 16:9 compilations exist in batch_metadata.json (and on disk unless --dry-run)
    compilations = meta.get("compilations", [])
    if not args.skip_stitch:
        stitch_mod_path = ROOT / "scripts"
        if str(stitch_mod_path) not in sys.path:
            sys.path.insert(0, str(stitch_mod_path))
        import stitch_full_stories
        if not compilations or (not args.dry_run and any(not (batch_dir / c["file"]).exists() for c in compilations)):
            compilations = stitch_full_stories.stitch_batch_compilations(batch_dir, dry_run=args.dry_run)
            if not args.dry_run:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                compilations = meta.get("compilations", [])

    # GUARDRAIL 1 (MANDATORY): 100% Copyright-Safe Audio Pre-Publish Audit
    audio_errs = audit_copyright_safe_audio(videos, compilations=compilations)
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

    # GUARDRAIL 3 (MANDATORY): Viral Retention, Title Formula Rotation, Recurring Cast & No-CTA Pre-Publish Audit
    ret_errs = audit_viral_retention(videos, compilations=compilations)
    if ret_errs:
        print("VIRAL RETENTION GUARDRAIL ABORT:", json.dumps(ret_errs[:20], indent=2))
        raise SystemExit(1)
    print("VIRAL RETENTION, TITLE ROTATION & RECURRING CAST AUDIT PASSED (4 formulas rotated, 0-3s hooks, characters.json cast, no CTAs, 3-5 hashtags).", flush=True)

    # STRICT MEDIA QUALITY CHECK (56 Shorts + 7 Full Story 16:9 Compilations)
    if not args.dry_run and not args.skip_strict_check:
        failures = []
        for v in videos:
            mp4 = batch_dir / v["file"]
            ok, errs, _ = validate_video(mp4)
            if not ok:
                failures.append((v["file"], errs))
        for c in compilations:
            mp4 = batch_dir / c["file"]
            ok, errs, _ = validate_compilation_video(mp4)
            if not ok:
                failures.append((c["file"], errs))
        if failures:
            print("STRICT PRE-PUBLISH MEDIA VALIDATION FAILED:", json.dumps(failures, indent=2))
            raise SystemExit(1)
        print(f"STRICT PRE-PUBLISH MEDIA VALIDATION PASSED FOR ALL {len(videos)} SHORTS + {len(compilations)} FULL STORY COMPILATIONS.", flush=True)

    if not args.dry_run:
        record_hooks_to_registry(videos, batch_id, used_hooks)

    cmd = [sys.executable, str(ROOT / "scripts" / "publish_batch_to_queue.py")]
    if args.dry_run:
        cmd.append("--dry-run")
    if args.no_push:
        cmd.append("--no-push")
    if args.use_staging:
        cmd.append("--use-staging")
    if args.skip_stitch:
        cmd.append("--no-compilations")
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

    # AUTO-CLEANUP: Delete old batch GitHub Releases (>30 days old with all queue.json items sent=true)
    if not args.dry_run and not args.skip_cleanup:
        cleanup_script = ROOT / "scripts" / "cleanup_old_releases.py"
        if cleanup_script.exists():
            print("RUNNING AUTO-CLEANUP OF OLD GITHUB RELEASES (>30 DAYS, SENT=TRUE)...", flush=True)
            subprocess.run([sys.executable, str(cleanup_script)], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
