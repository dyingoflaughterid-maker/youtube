---
name: roblox-comedy-horror-shorts
description: "Cinematic, retention-optimized Comedy-Horror Roblox YouTube Shorts + auto-stitched 16:9 Full Story pipeline. Enforces Monetization Guardrails (used_hooks.json + 100% CC0 royalty_free/{horror,comedy,sfx}/ audio), Viral Retention Rules (0-3s mid-action hooks, silenceremove 1.05x-1.10x, 30-50s runtime, seamless loops, comment triggers, 2-4 word active captions, 3-5 hashtags), AND Automated Growth & Polish Features: recurring characters.json cast (Bloop, Mort, Inspector Brix), burned-in PART X/8 pill badge + animated bottom progress bar, Frame-1 cover shot (3 frames/0.1s), dynamic horror->comedy audio mood-flipping, 0.8s auto-freeze-frame punch-zoom + record-scratch/impact SFX on the twist, 3s visual pattern interrupts + 0.3s pre-punchline mute beat, hidden visual easter eggs, and auto-stitched 16:9 Full Story compilations."
---

# `roblox-comedy-horror-shorts` — Cinematic Viral Retention, Growth & Monetization Skill

This skill defines the mandatory studio-quality, **YouTube Monetization Guardrails**, **Viral Retention Rules**, and **Automated Growth & Visual Polish Features** for every Comedy-Horror Roblox YouTube Short and auto-stitched Full Story compilation rendered in `dyingoflaughterid-maker/youtube` (including every `/sunday-batch` run). **Never violate these rules.**

---

## MANDATORY YOUTUBE MONETIZATION GUARDRAILS (ZERO TOLERANCE)

### Guardrail A: Anti-Repetition & Originality
1. **Never Reuse Hooks (`used_hooks.json`):** Rotate unique hook styles (`cold_open_dialogue`, `mid_action_panic`, `bizarre_discovery`, `ironic_narrator_joke`, `sudden_sound_cue`, `character_confession`, `countdown_tension`, `absurd_bet`). Always check and update `used_hooks.json`; forbid repeating opening lines, 5-word prefixes, or cliché starters (`"In this world..."`).
2. **Distinct Worlds, Side Casts & Camera Angles:** Every 8-part story in a 56-video batch MUST use a distinct Roblox setting, fresh side characters/monsters, and varied camera angles (`wide_establishing`, `low_angle_closeup`, `ots_pov`, `dutch_tilt`, `handheld_horror`) while anchored by our recurring cast from `characters.json`.
3. **Expressive Narration Only:** Never use flat or robotic TTS. Modulate delivery per acting cue (`[whispering]`, `[panicked]`, `[deadpan]`, `[laughing]`, `[screaming]`) and rotate voice profiles across stories/characters.

### Guardrail B: 100% Copyright-Safe Audio Only
- **Zero copyrighted music, trending TikTok/YouTube songs, or unlicensed SFX.**
- Audio MUST come exclusively from verified CC0/public-domain files in `assets/audio/royalty_free/` (`horror/`, `comedy/`, `sfx/` — listed in `LICENSE_MANIFEST.json`) or local procedural synthesis (`procedural://...`).
- Enforced automatically before render (`scripts/cinematic_renderer.py`) and before publish (`scripts/publish_batch.py`) — immediate abort on any unverified source.

---

## MANDATORY AUTOMATED GROWTH & VISUAL POLISH FEATURES

### 1. Burned-In `"PART X/8"` Pill Badge & Animated Bottom Progress Bar (FFmpeg)
- **Top-Left Safe-Zone Pill Badge (`x=56, y=135`):** `render_part_badge_png()` renders a crisp 2×-supersampled dark rounded pill with a bright `#FFE14D` border, crimson live dot, and bold white **`PART X/8`** text (e.g., `PART 3/8`) overlaid on every Short via FFmpeg.
- **Bottom Safe-Zone Animated Progress Bar (`x=56, y=1620`, `968×10px`):** Pure FFmpeg animated yellow progress bar (`#FFE14D` over a translucent dark track) that fills smoothly from **0% to 100%** over the exact duration of the Short without obstructing captions or YouTube's bottom mobile chrome.

### 2. Frame-1 "Cover" Shot for the Shorts Feed (`0.10s` / 3 Frames)
- `select_cover_scene_index()` picks the single most expressive, high-contrast scared or funny scene plate (or any scene marked `"is_cover_shot": true`).
- FFmpeg renders a `1.06x` punched-in, contrast-boosted **3-frame (`0.10s` @ 30fps)** cover shot and prepends it as **Frame 1 (`t = 0.00s`)** so YouTube's auto-selected Shorts grid thumbnail looks like a custom high-CTR clickable cover while dropping straight into mid-action at Frame 3 (`0.10s`).

### 3. Dynamic Audio Mood-Flipping (`horror/` → `comedy/` at Exact Twist Timestamp)
- Never play one static background loop start-to-finish.
- FFmpeg splits the background score at the exact `twist_ts` frame (`is_twist: true` or final comedy/climax beat):
  - **`0.00s → twist_ts`:** Plays a verified CC0 tense low horror drone from `assets/audio/royalty_free/horror/` (`-18 dB`) with **0.30-second music mute beats** right before jumpscares and right before `twist_ts`.
  - **`twist_ts → end`:** Cuts **instantly** (`concat=n=2:v=0:a=1`) to a verified CC0 upbeat/goofy comedy track from `assets/audio/royalty_free/comedy/` (`-17 dB`) the exact second the twist hits.

### 4. Auto-Freeze-Frame Zoom on the Twist (`0.80s` Freeze-Zoom + Royalty-Free Twist SFX)
- At exact frame `sf` (`twist_ts`), FFmpeg holds a **0.80-second (`24`-frame) freeze-frame** with a sharp **punch-zoom (`1.08x → 1.30x`)** locked onto the character's reaction face (or onto the hidden Easter egg when `twist_focus: "easter_egg"`), with dramatic contrast/saturation pop and zero caption/audio sync drift.
- Simultaneously layers a verified CC0 **record-scratch or comedic impact SFX** from `assets/audio/royalty_free/sfx/` (`record_scratch.mp3`, `vine_boom_impact.mp3`, `cartoon_boing_bonk.mp3`) at `twist_ts` (`-7 dB`).

### 5. Recurring Character Cast (`characters.json`)
- Anchor every Short with at least 1 recurring character from repo-root `characters.json` (**Bloop** the clueless noob in a torn dark-green hoodie, **Mort** the sarcastic purple-glowing ghost who hates his job, **Inspector Brix** the overly dramatic blocky detective) so image prompts automatically inherit their canonical `visual_seed`, while rotating fresh Roblox settings and side characters per story.

### 6. 3-Second Visual Pattern Interrupts & 0.3s Pre-Punchline Beat (FFmpeg)
- Never let a static shot or slow zoom stay uninterrupted >3–4s: automatically inject FFmpeg pattern interrupts every `~3.2s` (`punch_zoom`, `camera_shake`, `red_flash`, `freeze_frame`).
- Mute background music (`volume=0`) for `0.30s` right before major jumpscares and the twist.

### 7. Hidden Unmentioned Visual Easter Eggs
- Inject at least 1 funny, absurd `background_easter_egg` into a scene prompt per Short (auto-selected from `HIDDEN_EASTER_EGG_POOL` if omitted). **NEVER mention it in the voiceover** (enforced automatically) so it drives rewatches and comments.

### 8. Auto-Stitched 16:9 "Full Story" Compilations (Zero Extra Pipeline Setup)
- After rendering all 8 Shorts for each story, `scripts/stitch_full_stories.py` stitches Parts 1–8 into a 5–7 minute `story_XXX_full.mp4` (`1920×1080` 16:9 with blurred background, `<=98 MB`), uploaded to the exact same GitHub Release `batch-XXX` and appended to `queue.json` using the exact same 6-field schema scheduled **1 day after Part 8** (zero changes to GitHub Actions or Make.com).

---

## MANDATORY VIRAL RETENTION & LOOP RULES

1. **Mid-Action 0–3s Hooks (No Intros):** Strictly forbid title cards, black fade-ins, greetings (`"Hey guys"`, `"Welcome back"`), or slow setups. Speak the core story keyword (`hook_keyword`) within the first 3 seconds (first 9 words).
2. **Zero Dead Air & Punchy Runtime (`30–50s`):** FFmpeg `silenceremove` + `1.05x–1.10x` narration pace (default `1.08x`). Never pad scripts to hit 58s — stay tightly paced at **30–50 seconds** (`<120` spoken words).
3. **Delayed Payoff & Seamless Loops:** Escalate creepy mystery through the middle, hold the twist/cliffhanger until the final beat, and write the final line so it loops seamlessly back into Frame 1's opening word (zero black fade-in/out).
4. **Comment Triggers (No Generic CTAs):** Strictly forbid `"like and subscribe"`, `"follow for part 2"`, `"hit the bell"`, etc. Overlay a specific viewer question (`comment_trigger`) during the final 3.5 seconds.
5. **Fast, High-Contrast Captions (2–4 Words Max):** Post-trim Whisper alignment → 2–4 word ASS chunks (`82px` bold white `#FFFFFF`, `8px` black outline, active bright yellow `#FFE14D`) centered in the Shorts safe zone.
6. **Tight Metadata (3–5 Hashtags):** Unique clicky title and tight description with **exactly 3–5 tightly relevant hashtags** per video.

---

## Technical Render & Validation Standards
- **Scene Prompts (5–6 fast cuts per Short):** Movie-grade 9:16 3D Roblox anchor verbatim + `characters.json` recurring seeds + exaggerated facial acting + hidden `background_easter_egg`:
  > `Cinematic 3D render, highly detailed blocky Roblox character, expressive animated faces, rich voxel textures, hand-held camera perspective, film-grain horror aesthetic, dramatic volumetric lighting, vibrant supernatural glows, 1080x1920, 9:16 vertical, hyper-detailed environment.`
- **Voice Chain:** ElevenLabs (`ELEVENLABS_API_KEY`) → OpenAI `tts-1-hd` (`OPENAI_API_KEY`, `1.08x`) → Kokoro-82M neural blends (`1.08x`, modulated by acting cues).
- **FFmpeg Shorts Output:** `1080×1920 @ 30fps`, H.264 High Profile **`8–12 Mbps`**, AAC `192k @ 48 kHz`, Frame-1 Cover Shot (3 frames), 3s pattern interrupts, 0.8s twist freeze-zoom, `PART X/8` pill badge + animated bottom progress bar, dynamic `horror/` → `comedy/` mood-flip + `sfx/` twist hit + `alimiter`.
- **Strict Local Validation + Auto-Retry (up to 3×):** Verifies Shorts (`1080×1920 @ 30fps`, `>= 7.5 Mbps`, `28–52s`, zero dead air `>= 1.2s`, zero black/frozen frames), Compilations (`1920×1080`, `<= 98 MB`), CC0 `audio_sources`, unique hooks (`used_hooks.json`), recurring `characters.json` cast, hidden easter egg, zero generic CTAs, and 3–5 hashtags.
