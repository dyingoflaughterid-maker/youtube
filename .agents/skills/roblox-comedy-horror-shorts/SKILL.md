---
name: roblox-comedy-horror-shorts
description: "Cinematic, algorithm-optimized Comedy-Horror Roblox YouTube Shorts + auto-stitched 16:9 Full Story pipeline. Enforces Monetization Guardrails (used_hooks.json + 100% CC0 royalty_free/{horror,comedy,sfx}/ audio), Viral Retention Rules (0-3s hooks, silenceremove 1.05x-1.10x, 22-30s micro-parts & 30-50s tight parts, seamless loops, comment triggers, 2-4 word captions, 3-5 hashtags), AND Algorithm Growth Features: Share-Worthy Duo Moments, Frame-1 Bold Text Hook (0-1.5s), Strict YouTube Shorts UI Safe-Zone Framing (avoiding top 12%, bottom 25%, right 18%), Mini Payoffs Before Every Cliffhanger (Parts 1-7), Trending Roblox Game Parody Rotation (Doors, Brookhaven, Pizza Place, Dress to Impress, Adopt Me + original cursed servers), burned-in PART X/8 badge + progress bar, Frame-1 cover shot, horror->comedy mood-flip, 0.8s twist freeze-zoom + SFX, 4-formula title rotation, recurring characters.json cast, 3s pattern interrupts, hidden easter eggs, auto-stitched 16:9 Full Stories, and >30d release cleanup."
---

# `roblox-comedy-horror-shorts` — Algorithm-Optimized Viral Retention, Growth & Monetization Skill

This skill defines the mandatory studio-quality, **YouTube Monetization Guardrails**, **Algorithm Growth Features**, and **Viral Retention Rules** for every Comedy-Horror Roblox YouTube Short and auto-stitched Full Story compilation rendered in `dyingoflaughterid-maker/youtube` (including every `/sunday-batch` run). **Never violate these rules.**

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

## MANDATORY ALGORITHM-FOCUSED GROWTH FEATURES

### 1. Share-Worthy Duo Moments (Write for Shares)
- Every story MUST include relatable 2-player / friend-group Roblox comedy moments (`shareable_duo_moment` declared in metadata) — e.g., the friend who always dies first in *Doors*, steals the loot/flashlight mid-chase, or panics and locks everyone else outside — pairing our recurring `characters.json` cast (**Bloop**, **Mort**, **Inspector Brix**) with friend-group beats viewers naturally share with gaming friends.

### 2. 22–30 Second "Micro-Parts" for High-Energy Beats
- Stop forcing every Short to be 45–55 seconds! Allow high-energy action, jumpscare, or comedy-twist parts (`pacing_mode: "micro"`, 4–5 fast scenes) to run a razor-tight **22–30 seconds** (`20.0–52.0s` strict validator window; `generate_voiceover()` never pads or stretches a brisk `22–30s` micro-part!) so completion and replay rates stay above 90%. Standard story parts remain tightly paced at `30–50s` (`<120` spoken words).

### 3. Frame-1 Bold Text Hook (First 1.5 Seconds)
- `render_frame1_hook_png()` renders a bold, high-contrast **3–5 word hook banner** (`frame1_hook_text`, e.g., `"Never open Door 99..."` or `"Worst Roblox shift ever"`) overlaid on **Frame 1 for `0.00s–1.50s`** strictly inside the safe zone (`x ∈ [56, 880], y = 345`) so viewers scrolling on mute stop immediately before narration finishes its first sentence.

### 4. Strict YouTube Shorts UI Safe-Zone Framing (FFmpeg)
- Enforce a strict safe-zone bounding box on `1080×1920`: **`x ∈ [56, 880]` (`SAFE_W = 824px`) × `y ∈ [240, 1440]`** — avoiding the **top 12%** (`0..230px` search/camera icons), **bottom 25%** (`1440..1920px` title/description), and **right 18%** (`886..1080px` like/comment/share buttons):
  - **`PART X/8` Pill Badge:** `x = 56, y = 248`
  - **Frame-1 Bold Hook Text (`0–1.5s`):** centered inside `[56..880]`, `y = 345`, `max_w = 800px`
  - **Burned-In Active Captions (`ActiveCap`):** `MarginL = 60, MarginR = 210` (`x ∈ [60, 870]`), `MarginV = 520` (`y_bottom <= 1400`)
  - **Final `3.5s` `CommentPrompt`:** `MarginL = 60, MarginR = 210`, `MarginV = 345`
  - **Animated Bottom Progress Bar (`0% → 100%`):** `x = 56, y = 1422`, `820×10px`
  - **Character Faces & Twist Punch-Zoom Focal Points:** framed inside `x <= 68%`, `ground_y = 69%` so faces never sit behind UI chrome.

### 5. Mini Payoffs Before Every Cliffhanger (Satisfaction Signals)
- Never write hollow clickbait. In **Parts 1–7**, every Short MUST deliver one genuine mini comedic payoff or reveal (`mini_payoff` strictly required by `validate_viral_retention()` and `audit_viral_retention()`) *before* dropping the final cliffhanger so viewers feel rewarded and keep bingeing the series.

### 6. Trending Roblox Game Parody Rotation (`game_world_theme`)
- Across the 7 stories in every weekly `/sunday-batch`, rotate recognizable high-search Roblox game worlds and parodies (`doors`, `brookhaven`, `work_at_a_pizza_place`, `dress_to_impress`, `adopt_me`, `murder_mystery_2`, `piggy`, `blox_fruits`, `natural_disaster_survival`, `tower_of_hell`) alongside original cursed-server stories (`original_cursed_server`):
  - Enforced automatically in `scripts/publish_batch.py`: **at least 4 distinct trending Roblox game parodies** (zero duplicate parodies in one batch) + **at least 1 original cursed-server story** across every 7-story batch.

---

## MANDATORY VISUAL POLISH, AUDIO & RETENTION FEATURES

- **Frame-1 Cover Shot (`0.10s` / 3 Frames):** `select_cover_scene_index()` prepends the peak expressive scared/funny frame (contrast-boosted) as Frame 1 so YouTube's auto-selected Shorts grid cover looks like a custom clickable thumbnail.
- **Dynamic Audio Mood-Flipping (`horror/` → `comedy/`):** FFmpeg plays a verified CC0 low horror drone from `assets/audio/royalty_free/horror/` (with `0.30s` pre-scare/pre-twist mute beats) up to `twist_ts`, then cuts **instantly** to an upbeat/goofy CC0 comedy track from `assets/audio/royalty_free/comedy/`.
- **Auto-Freeze-Frame Zoom on the Twist (`0.80s`) + Twist SFX:** At exact frame `sf` (`twist_ts`), FFmpeg holds a `0.80s` (`24`-frame) freeze-frame with sharp `1.08x → 1.30x` punch-zoom onto the safe-zone reaction face or hidden Easter egg + verified CC0 record-scratch/impact SFX from `assets/audio/royalty_free/sfx/`.
- **4-Formula Title Rotation:** Rotate `rule_warning`, `absurd_contrast`, `survival`, and `mystery` across the 7 stories (all 4 used, max 2 per formula, never consecutive).
- **Recurring Cast (`characters.json`), 3s Pattern Interrupts & Hidden Easter Eggs:** Anchor every Short with `Bloop`, `Mort`, or `Inspector Brix`; inject FFmpeg pattern interrupts (`punch_zoom`, `camera_shake`, `red_flash`, `freeze_frame`) every `~3.2s`; embed >=1 unmentioned absurd `background_easter_egg`.
- **0–3s Mid-Action Hooks, Zero Dead Air, Seamless Loops, Comment Triggers & Tight Metadata:** Speak `hook_keyword` in first 3 seconds (no greetings/intros), FFmpeg `silenceremove` at `1.05x–1.10x`, zero black fades for seamless looping, specific viewer `comment_trigger` question (strictly zero generic CTAs), 2–4 word active yellow/white captions, and 3–5 hashtags.
- **Auto-Stitched 16:9 Full Stories & Auto-Cleanup of Old Releases:** `scripts/stitch_full_stories.py` stitches Parts 1–8 into `1920×1080` blurred-bg `story_XXX_full.mp4` uploaded to the same GitHub Release and queued 1 day after Part 8 (zero changes to GitHub Actions or Make.com). `scripts/cleanup_old_releases.py` deletes `batch-*` releases `>30` days old once all `queue.json` items are `sent: true`.

---

## Technical Render & Validation Standards
- **Scene Prompts (4–6 fast cuts per Short):** Movie-grade 9:16 3D Roblox anchor verbatim + `characters.json` recurring seeds + exaggerated facial acting + hidden `background_easter_egg`:
  > `Cinematic 3D render, highly detailed blocky Roblox character, expressive animated faces, rich voxel textures, hand-held camera perspective, film-grain horror aesthetic, dramatic volumetric lighting, vibrant supernatural glows, 1080x1920, 9:16 vertical, hyper-detailed environment.`
- **Voice Chain:** ElevenLabs (`ELEVENLABS_API_KEY`) → OpenAI `tts-1-hd` (`OPENAI_API_KEY`, `1.08x`) → Kokoro-82M neural blends (`1.08x`, modulated by acting cues).
- **FFmpeg Shorts Output:** `1080×1920 @ 30fps`, H.264 High Profile **`8–12 Mbps`**, AAC `192k @ 48 kHz`, strict safe-zone overlays (`PART X/8` badge, Frame-1 bold hook `0–1.5s`, `2–4` word ASS captions, animated bottom progress bar), Frame-1 Cover Shot, 3s pattern interrupts, 0.8s twist freeze-zoom, dynamic `horror/` → `comedy/` mood-flip + `sfx/` twist hit + `alimiter`.
- **Strict Local Validation + Auto-Retry (up to 3×):** Verifies Shorts (`1080×1920 @ 30fps`, `>= 7.5 Mbps`, **`20.0–52.0s`** covering `22–30s` micro-parts & `30–50s` tight parts, zero dead air `>= 1.2s`, zero black/frozen frames), Compilations (`1920×1080`, `>= 150s`, `<= 98 MB`), CC0 `audio_sources`, unique hooks, 4-formula title rotation, trending Roblox parody rotation, `mini_payoff` (Parts 1–7), `shareable_duo_moment`, `characters.json` cast, hidden easter egg, zero generic CTAs, and 3–5 hashtags.
