---
name: roblox-comedy-horror-shorts
description: "Cinematic studio-grade Comedy-Horror Roblox YouTube Shorts production pipeline (9:16 1080x1920 @ 30fps, 8-12 Mbps). Enforces punchy <120-word dialogue with acting markers, 5-6 fast scene cuts per 45-58s Short, movie-grade 3D Roblox AI image prompts with consistent character seed descriptions, ElevenLabs/OpenAI tts-1-hd/Kokoro expressive TTS, Whisper frame-accurate word-by-word yellow/white ASS captions, smooth 2x-supersampled FFmpeg Ken Burns motion, cross-fade & glitch-scare transitions, -6dB voice / -18dB ambient horror audio mixing, and strict ffprobe/silence/glitch auto-retry validation."
---

# `roblox-comedy-horror-shorts` — Cinematic Production Skill

This skill defines the mandatory studio-quality standard for every Comedy-Horror Roblox YouTube Short rendered in `dyingoflaughterid-maker/youtube` (including every `/sunday-batch` 56-video run).

## 1. High-Quality Scripting & Horror-Comedy Beats
- **Word Budget:** Strictly **under 120 spoken words per Short** (target **95–115 words** excluding stage/acting markers) so pacing stays snappy and energetic inside **45–58 seconds**.
- **Expressive Acting Markers:** Annotate dialogue lines with voice-acting cues in brackets — `[whispering]`, `[panicked]`, `[deadpan]`, `[dramatic]`, `[laughing]`, `[screaming]` — used to drive TTS inflection, expression selection, and SFX cues (stripped cleanly before speech synthesis).
- **Fast Visual Pacing:** Exactly **5–6 scene cuts per Short** (~7–10 seconds per scene). Alternate sharply between creeping horror atmospheres and sudden hilarious Roblox physics/character "fails".
- **8-Part Arc Continuity:** Every story spans 8 connected Shorts. **Parts 1–7 MUST end on a sharp cliffhanger**; **Part 8** delivers the comedic-horror twist, payoff, and echoing moral.

## 2. Cinematic Movie-Grade AI Image Prompts (9:16 Vertical, 1080×1920)
- **Mandatory Visual Style Anchor (include verbatim in every scene prompt):**
  > `Cinematic 3D render, highly detailed blocky Roblox character, expressive animated faces, rich voxel textures, hand-held camera perspective, film-grain horror aesthetic, dramatic volumetric lighting, vibrant supernatural glows, 1080x1920, 9:16 vertical, hyper-detailed environment.`
- **Character Seed Locks:** Define a verbatim character description once per story and inject it unchanged into every scene prompt featuring that character (e.g., `"yellow blocky noob in a torn dark green hoodie with purple decals, messy brown voxel hair, glowing red laugh counter floating above head"`).
- **Exaggerated Facial Expressions:** Never prompt flat/neutral Roblox faces. Explicitly specify facial emotion per scene:
  - Horror beats: `"extreme terror, bulging trembling eyes, sweat drops, jaw dropped wide open"`
  - Comedy fail beats: `"unhinged goofy grin, crossed eyes, tongue sticking out mid-slip"`
  - Suspense beats: `"suspicious squinting eyes, tense furrowed brows, peeking around corner"`
- **Grounded 3-Layer Environments:** Every scene prompt must specify background depth (foggy street/hallway/mall/subway with volumetric light shafts), grounded midground floor/props with contact shadows, and subtle foreground framing.
- **Provider Routing:** Uses OpenAI (`gpt-image-1` / `dall-e-3`) when `OPENAI_API_KEY` is configured in `OpenMontage/.env` or environment, with an automatic local 2×-supersampled `1080×1920` volumetric-lit cinematic renderer fallback when offline.

## 3. Expressive Voice & Frame-Accurate Word-by-Word Subtitles
- **TTS Priority Chain (no robotic flat voices):**
  1. **ElevenLabs** (`ELEVENLABS_API_KEY` set) — expressive `eleven_multilingual_v2` / `eleven_turbo_v2_5` with lively stability/style tuning.
  2. **OpenAI HD TTS** (`OPENAI_API_KEY` set) — `tts-1-hd` with expressive storytelling voices (`onyx`, `alloy`, `fable`, `nova`) at energetic Shorts cadence (`speed=1.08`).
  3. **Kokoro-82M Neural TTS** (local zero-key fallback at `~/.cache/kokoro`) — expressive voice blends (`am_michael:0.55,am_onyx:0.45`, `af_heart`, `bm_george`).
- **Frame-Accurate Word-by-Word Active Captions:**
  - Run **Whisper** (`faster-whisper`, `word_timestamps=True`, `base.en`) directly on the synthesized narration waveform (passed as 16 kHz numpy array).
  - Generate an **ASS (`.ass`) subtitle track** displaying 2–3 word centered chunks with **word-by-word active highlighting** (currently spoken word pops in **bold bright yellow `#FFE14D`**, surrounding words in **bold crisp white `#FFFFFF`**, heavy black outline + drop shadow) burned cleanly via FFmpeg so captions never desync.

## 4. Dynamic Motion, Transitions & Smooth Render Specs (FFmpeg)
- **Video Encoding:** `1080×1920` (9:16), **`30 fps`**, H.264 High Profile, **`8–12 Mbps`** (`-b:v 10M -maxrate 12M -bufsize 20M`), `yuv420p`, `+faststart`, **AAC `192k` @ `48 kHz`**.
- **Smooth Ken Burns Motion (Zero Stutter / Zero Pixelation):**
  - Supersample each `1080×1920` scene plate to `2160×3840` (`scale=2160:3840:flags=lanczos`) before FFmpeg `zoompan` so subpixel floating-point pan/zoom math stays razor-sharp at 30 fps (`zoompan=z=...:x=...:y=...:d=<frames>:s=1080x1920:fps=30`).
  - Alternate subtle push-in, pull-back, gentle horizontal drift, and tense handheld micro-shake on horror beats.
- **Scene Transitions:**
  - Smooth cross-fades (`xfade=transition=fade:duration=0.30`) for atmospheric pacing shifts.
  - Sudden **cinematic glitch-scare transitions** (RGB channel split `rgbashift` + brief luminance flash + micro-shake) on jumpscare / monster reveal cuts.
- **Audio Mixing & Headroom (Zero Clipping / Zero Glitching):**
  - Narration voice track normalized and mixed at **`-6 dB`**.
  - Ambient comedy-horror score & tension drone mixed at **`-18 dB`**.
  - Low-impact / jumpscare / comic-fail SFX cues placed on exact beat timestamps at **`-9 dB`**.
  - Final stereo bus passed through `alimiter=limit=0.92:attack=5:release=50` so output never clips.

## 5. Strict Automated Local Validation & Auto-Retry
Every rendered `.mp4` MUST pass `validate_video()` in `scripts/cinematic_renderer.py` before it is accepted into `output/batch_XXX/` or published:
1. **Streams & Specs:** Valid H.264 `1080×1920` @ `30 fps`, video bitrate `>= 7.5 Mbps` (target `8–12 Mbps`), valid AAC `48 kHz` audio stream.
2. **Duration Guard:** Strictly `40.0s <= duration <= 58.5s` (target `45–58s`; anything `< 40s` fails immediately).
3. **Silence Guard:** FFmpeg `silencedetect=noise=-38dB:d=2.2` — rejects any Short containing dead silent gaps `>= 2.2s`.
4. **Visual Glitch Guard:** FFmpeg `blackdetect=d=0.6:pix_th=0.08` + `freezedetect=n=0.0005:d=3.5` + frame-sample pixel variance check — rejects blackouts, frozen frames, or corrupted encodes.
5. **Auto-Retry:** On any validation failure, automatically log the exact defect and re-render that part (up to 3 attempts) before aborting.

## Execution Entrypoints
- Render engine & validator: `scripts/cinematic_renderer.py`
- Batch release uploader & queue publisher: `scripts/publish_batch.py` (and `scripts/publish_batch_to_queue.py`)
- Weekly automation workflow: `.agents/workflows/sunday-batch.md`
