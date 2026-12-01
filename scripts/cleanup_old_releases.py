#!/usr/bin/env python3
"""Auto-cleanup of old batch GitHub Releases (>30 days old with all queue.json items confirmed sent=true).

Uses `gh release list` and `gh release delete --yes` so the repository stays clean and never hits
GitHub Releases storage limits, while NEVER deleting any release that still has unsent items in `queue.json`.
"""
import argparse
import datetime as dt
import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUEUE_PATH = ROOT / "queue.json"
RELEASE_TAG_RE = re.compile(r"/releases/download/([^/]+)/")


def summarize_queue_by_release(queue: list[dict]) -> dict[str, dict[str, int]]:
    """Map each GitHub Release tag referenced in queue.json to {'total': N, 'sent': S, 'unsent': U}."""
    summary: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "sent": 0, "unsent": 0})
    for item in queue:
        url = str(item.get("download_url", ""))
        m = RELEASE_TAG_RE.search(url)
        if not m:
            continue
        tag = m.group(1)
        summary[tag]["total"] += 1
        if item.get("sent") is True:
            summary[tag]["sent"] += 1
        else:
            summary[tag]["unsent"] += 1
    return dict(summary)


def parse_iso_utc(ts: str) -> dt.datetime:
    s = (ts or "").strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    parsed = dt.datetime.fromisoformat(s)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def select_releases_to_delete(
    releases: list[dict],
    queue: list[dict],
    max_age_days: int = 30,
    tag_prefix: str = "batch-",
    now_utc: dt.datetime = None,
) -> tuple[list[dict], list[str]]:
    """Evaluate GitHub Releases and return (deletable_releases, skip_reasons)."""
    now = now_utc or dt.datetime.now(dt.timezone.utc)
    q_summary = summarize_queue_by_release(queue)
    deletable = []
    skipped = []

    for rel in releases:
        tag = str(rel.get("tagName", "")).strip()
        if not tag or (tag_prefix and not tag.startswith(tag_prefix)):
            continue
        if rel.get("isDraft"):
            skipped.append(f"SKIP {tag}: draft release")
            continue

        ts_raw = rel.get("publishedAt") or rel.get("createdAt")
        if not ts_raw:
            skipped.append(f"SKIP {tag}: missing createdAt/publishedAt timestamp")
            continue
        rel_dt = parse_iso_utc(ts_raw)
        age_days = (now - rel_dt).total_seconds() / 86400.0
        if age_days <= max_age_days:
            skipped.append(f"KEEP {tag}: age={age_days:.1f}d <= {max_age_days}d")
            continue

        q_info = q_summary.get(tag, {"total": 0, "sent": 0, "unsent": 0})
        if q_info["unsent"] > 0:
            skipped.append(
                f"KEEP {tag}: age={age_days:.1f}d > {max_age_days}d BUT {q_info['unsent']}/{q_info['total']} queue.json items still have sent=false"
            )
            continue
        if q_info["total"] == 0:
            skipped.append(
                f"KEEP {tag}: age={age_days:.1f}d > {max_age_days}d but no matching sent=true records found in queue.json (manual review)"
            )
            continue

        deletable.append({
            "tagName": tag,
            "age_days": round(age_days, 1),
            "sent_confirmed": q_info["sent"],
            "total_in_queue": q_info["total"],
        })

    return deletable, skipped


def fetch_github_releases(limit: int = 100) -> list[dict]:
    out = subprocess.check_output(
        ["gh", "release", "list", "--limit", str(limit), "--json", "tagName,createdAt,publishedAt,isDraft"],
        cwd=ROOT,
        text=True,
    )
    return json.loads(out or "[]")


def main():
    ap = argparse.ArgumentParser(description="Delete batch GitHub Releases older than 30 days once all queue.json items are sent=true.")
    ap.add_argument("--max-age-days", type=int, default=30, help="Delete releases strictly older than this many days (default: 30)")
    ap.add_argument("--tag-prefix", default="batch-", help="Only consider releases matching this tag prefix (default: batch-)")
    ap.add_argument("--dry-run", action="store_true", help="List releases eligible for deletion without deleting anything")
    args = ap.parse_args()

    queue = json.loads(QUEUE_PATH.read_text(encoding="utf-8")) if QUEUE_PATH.exists() else []
    releases = fetch_github_releases()
    deletable, skipped = select_releases_to_delete(
        releases, queue, max_age_days=args.max_age_days, tag_prefix=args.tag_prefix
    )

    for msg in skipped:
        print(msg, flush=True)

    if not deletable:
        print(f"CLEANUP OK: 0 releases eligible for deletion (threshold >{args.max_age_days}d + all queue.json items sent=true).", flush=True)
        return

    deleted = 0
    for item in deletable:
        tag = item["tagName"]
        info_str = f"{tag} (age={item['age_days']}d, queue_sent={item['sent_confirmed']}/{item['total_in_queue']})"
        if args.dry_run:
            print(f"DRY-RUN DELETE: {info_str}", flush=True)
            continue
        print(f"DELETING old release: {info_str}...", flush=True)
        subprocess.run(["gh", "release", "delete", tag, "--yes"], cwd=ROOT, check=True)
        deleted += 1

    if not args.dry_run:
        print(f"CLEANUP COMPLETE: deleted {deleted} old GitHub Release(s).", flush=True)


if __name__ == "__main__":
    main()
