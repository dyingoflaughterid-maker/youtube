---
name: roblox-comedy-horror-shorts
description: "Cinematic, retention-optimized Comedy-Horror Roblox YouTube Shorts + auto-stitched 16:9 Full Story pipeline. Enforces YouTube Monetization Guardrails (used_hooks.json + 100% copyright-safe CC0/procedural audio), Viral Retention Rules (0-3s mid-action hooks, silenceremove 1.05x-1.10x zero dead air, 30-50s runtime, seamless loops, comment triggers with no generic CTAs, 2-4 word active captions, 3-5 hashtags), AND Automated Growth Features: recurring characters.json cast (Bloop, Mort, Inspector Brix), 3s FFmpeg visual pattern interrupts + 0.3s pre-punchline music mute beat, hidden unmentioned visual easter eggs, and auto-stitched 16:9 Full Story compilations."
---

# `roblox-comedy-horror-shorts` — Cinematic Viral Retention, Growth & Monetization Skill

This skill defines the mandatory studio-quality, **YouTube Monetization Guardrails**, **Viral Retention Rules**, and **Automated Growth Features** for every Comedy-Horror Roblox YouTube Short and auto-stitched Full Story compilation rendered in `dyingoflaughterid-maker/youtube` (including every `/sunday-batch` run). **Never violate these rules.**

---

## MANDATORY YOUTUBE MONETIZATION GUARDRAILS (ZERO TOLERANCE)

### Guardrail A: Anti-Repetition & Originality
1. **Never Reuse Hooks (`used_hooks.json`):** Rotate unique hook styles (`cold_open_dialogue`, `mid_action_panic`, `bizarre_discovery`, `ironic_narrator_joke`, `sudden_sound_cue`, `character_confession`, `countdown_tension`, `absurd_bet`). Always check and update `used_hooks.json`; forbid repeating opening lines, 5-word prefixes, or cliché starters (`"In this world..."`).
2. **Distinct Worlds, Side Casts & Camera Angles:** Every 8-part story in a 56-video batch MUST use a distinct Roblox setting, fresh side characters/monsters, and varied camera angles (`wide_establishing`, `low_angle_closeup`, `ots_pov`, `dutch_tilt`, `handheld_horror`) while anchored by our recurring cast from `characters.json`.
3. **Expressive Narration Only:** Never use flat or robotic TTS. Modulate delivery per acting cue (`[whispering]`, `[panicked]`, `[deadpan]`, `[laughing]`, `[screaming]`) and rotate voice profiles across stories/characters.

### Guardrail B: 100% Copyright-Safe Audio Only
- **Zero copyrighted music, trending TikTok/YouTube songs, or unlicensed SFX.**
- Audio MUST come exclusively from verified CC0/public-domain files in `assets/audio/royalty_free/` (listed in `LICENSE_MANIFEST.json`) or local procedural synthesis (`procedural://...`).
- Enforced automatically before render (`scripts/cinematic_renderer.py`) and before publish (`scripts/publish_batch.py`) — immediate abort on any unverified source.

---

## MANDATORY AUTOMATED GROWTH FEATURES

### 1. Recurring Character Cast (`characters.json`)
- Maintain `characters.json` at the repo root defining our 3 consistent, instantly recognizable recurring Roblox-style characters:
  1. **Bloop (`bloop` / Clueless Noob):** Yellow blocky Roblox noob in a torn dark-green hoodie with frayed sleeves, purple lightning chest decal, mismatched sneakers, crooked cap, wide expressive eyes.
  2. **Mort (`mort` / Sarcastic Purple-Glowing Ghost):** Translucent purple-glowing blocky ghost with a crooked neon-violet necktie and haunting-shift employee lanyard who visibly hates his job.
  3. **Inspector Brix (`brix` / Overly Dramatic Blocky Detective):** Blocky detective in a rumpled tan trench coat, dark fedora, red tie, and oversized glowing magnifying glass who treats every Roblox glitch like a noir conspiracy.
- **Every Short MUST feature at least 1 recurring character** from `characters.json` (`recurring_cast` + scene `characters`). `scripts/cinematic_renderer.py` automatically merges each character's canonical `visual_seed` into every image prompt so viewers recognize our cast across episodes while settings and side characters rotate every story.

### 2. 3-Second Visual Pattern Interrupts & 0.3s Punchline Beat (FFmpeg)
- **Never let a static shot or slow zoom stay on screen >3–4 seconds.** `scripts/cinematic_renderer.py` automatically injects FFmpeg **visual pattern interrupts every ~3.2 seconds** inside any scene longer than `3.5s`, cycling across:
  - `punch_zoom` (abrupt `+0.13x` punch-in zoom snap),
  - `camera_shake` (high-energy handheld horror shake burst),
  - `red_flash` (brief `0.22s` crimson horror flash + RGB shift),
  - `freeze_frame` (punchy `0.45s` comedic freeze-frame beat with contrast/saturation pop).
- **0.3-Second Pre-Punchline / Jumpscare Music Mute Beat:** Right before every major jumpscare cut and right before the final 2–3s comedy twist/cliffhanger, FFmpeg automatically mutes the background music track (`volume=0:enable='between(t, ts-0.30, ts)'`) for **0.30 seconds** so the scare or punchline slams harder.

### 3. Hidden Visual Easter Eggs (Unmentioned Rewatch Triggers)
- In **at least 1 scene per Short**, inject one funny, absurd `background_easter_egg` into the image prompt (e.g., `"a tiny shadowy monster casually holding a slice of pepperoni pizza in the far background"` or `"a crooked yellow warning sign on the wall reading 'DO NOT FEED NOOBS AFTER 3AM'"`).
- **NEVER mention the easter egg in the voiceover** (enforced automatically by `validate_viral_retention()`). If a Short omits one, `ensure_hidden_easter_egg()` automatically injects a non-VO-colliding easter egg from `HIDDEN_EASTER_EGG_POOL`.

### 4. Auto-Stitched "Full Story" Long-Form Compilations (Zero Extra Setup)
- After rendering all 8 Shorts for each story, `scripts/stitch_full_stories.py` (invoked automatically by `scripts/cinematic_renderer.py` and `scripts/publish_batch.py`) stitches Parts 1–8 via FFmpeg into **ONE 5–7 minute `story_XXX_full.mp4`** converted to **16:9 (`1920x1080`) with a darkened Gaussian-blurred background** (`boxblur=28:4`) so it plays cleanly as a regular YouTube video (kept under 90 MB for GitHub Release + staging compatibility).
- Uploaded to the **exact same GitHub Release `batch-XXX`** as the Shorts and appended to `queue.json` using the **exact same 6-field schema** (`download_url`, `title` like `The Haunted Roblox Pizza Shop (FULL STORY)`, `description`, `tags`, `publish_at`, `sent: false`), scheduled **1 day after Part 8 of that story goes live**.
- Uses the exact same `queue.json` → `.github/workflows/daily-schedule.yml` → Make.com 3-module webhook pipeline (**zero changes** to GitHub Actions or Make.com).

---

## MANDATORY VIRAL RETENTION & LOOP RULES

1. **Mid-Action 0–3s Hooks (No Intros):** Strictly forbid title cards, black fade-ins, greetings (`"Hey guys"`, `"Welcome back"`), or slow setups. Frame 1 (`t = 0.00s`) and second 1 of audio drop mid-action and speak the core story keyword (`hook_keyword`) in the first 3 seconds (first 9 words).
2. **Zero Dead Air & Punchy Runtime (`30–50s`):** Strip all silences and slow breaths from TTS via FFmpeg `silenceremove` (`start_periods=1:start_silence=0.04:start_threshold=-38dB:stop_periods=-1:stop_duration=0.18:stop_threshold=-38dB`) at `1.05x–1.10x` speed (default `1.08x`). Never pad scripts to hit 58s — stay tightly paced at **30–50 seconds** (`<120` words).
3. **Delayed Payoff & Seamless Loops:** Escalate the creepy mystery through the middle, hold the twist/cliffhanger until the final 2–3 seconds, and end the final line so it loops seamlessly back into Frame 1's opening word (zero black fade-in/out).
4. **Comment Triggers (No Generic CTAs):** Strictly forbid `"like and subscribe"`, `"follow for part 2"`, `"hit the bell"`, etc. Weave a specific viewer question (`comment_trigger`) into the final 3.5 seconds as a crisp visual prompt.
5. **Fast, High-Contrast Captions (2–4 Words Max):** Post-trim Whisper alignment → 2–4 word ASS chunks (`82px` bold white `#FFFFFF`, `8px` black outline, active bright yellow `#FFE14D`) centered in the Shorts safe zone.
6. **Tight Metadata (3–5 Hashtags):** Unique clicky title and tight description with **exactly 3–5 tightly relevant hashtags** per video (`#RobloxHorror #RobloxStories #Shorts` for Shorts; `#RobloxHorror #RobloxStories #RobloxAnimation #FullStory` for 16:9 compilations).

---

## Technical Render & Validation Standards
- **Scene Prompts (5–6 fast cuts per Short):** Movie-grade 9:16 3D Roblox anchor verbatim + `characters.json` recurring seeds + exaggerated facial acting + hidden `background_easter_egg`:
  > `Cinematic 3D render, highly detailed blocky Roblox character, expressive animated faces, rich voxel textures, hand-held camera perspective, film-grain horror aesthetic, dramatic volumetric lighting, vibrant supernatural glows, 1080x1920, 9:16 vertical, hyper-detailed environment.`
- **Voice Chain:** ElevenLabs (`ELEVENLABS_API_KEY`) → OpenAI `tts-1-hd` (`OPENAI_API_KEY`, `1.08x`) → Kokoro-82M neural blends (`1.08x`, modulated by acting cues).
- **FFmpeg Shorts Output:** `1080×1920 @ 30fps`, H.264 High Profile **`8–12 Mbps`**, AAC `192k @ 48 kHz`, 2×-supersampled Ken Burns + 3s pattern interrupts + `xfade` + `rgbashift` scares, `-6 dB` voice / `-18 dB` ambient (with `0.30s` pre-punchline mutes) / `-9 dB` SFX + `alimiter`.
- **FFmpeg Full Story Output:** `1920×1080 @ 30fps` (16:9 blurred background), H.264 High Profile VBR (`-crf 22 -maxrate 1800k`), AAC `128k @ 48 kHz`.
- **Strict Local Validation + Auto-Retry (up to 3×):** Verifies Shorts (`1080×1920 @ 30fps`, `>= 7.5 Mbps`, `28–52s`, zero dead air `>= 1.2s`, zero black/frozen frames), Compilations (`1920×1080`, `<= 98 MB`), copyright-safe `audio_sources`, unique hooks (`used_hooks.json`), recurring `characters.json` cast, hidden easter egg, zero generic CTAs, and 3–5 hashtags.
