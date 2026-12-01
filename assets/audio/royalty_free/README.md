# Verified Royalty-Free / CC0 Audio Library (`assets/audio/royalty_free/`)

**Copyright-Safe Guardrail:** Every non-procedural music track or sound effect used in this pipeline MUST live inside this directory and carry a verified **CC0 / Public Domain** license recorded in `LICENSE_MANIFEST.json`.

## Folder Structure (Used by Dynamic Audio Mood-Flipping & Twist SFX)
- `horror/` — Tense low horror drones played during buildup (`0.00s → twist_ts`).
- `comedy/` — Upbeat/goofy royalty-free comedy tracks cut in instantly at `twist_ts`.
- `sfx/` — Record-scratch & comedic impact SFX layered at `twist_ts` during the 0.8s auto-freeze-frame punch-zoom.

Regenerate or refresh the built-in CC0 pack anytime via:
```bash
~/.roblox-shorts-venv/bin/python3 scripts/generate_royalty_free_audio.py
```

- **Allowed:**
  1. Verified CC0 / Public Domain `.wav` / `.mp3` / `.ogg` files stored in `assets/audio/royalty_free/{horror,comedy,sfx}/` and listed in `LICENSE_MANIFEST.json`.
  2. Procedurally synthesized local audio (`procedural://...`).
- **Strictly Forbidden:**
  - Copyrighted songs, trending TikTok/YouTube Shorts audio, commercial game rips, or any unverified external audio URLs.
  - `scripts/cinematic_renderer.py` and `scripts/publish_batch.py` automatically abort if any unverified audio source is detected.
