# Video repository analysis

Scope since narrowed: only HyperFrames, rea-video and ffmpeg-skill are kept.

What each repository really does, tested on 2026-12-31 against the existing Blipp Stories pipeline (`blipp/`, on branch `claude/amazing-meitner-ammzik`). Test machine: Linux, 4 CPU cores, 15 GB RAM, no GPU, Blender 5.0.1, Node 22, Python 3.13. Tests ran on copies, without API keys and with telemetry off.

## Conclusions

1. **Keep `blipp/` as the engine.** None of the ten can replace it. Only OpenMontage contains any Blender Python code, and that code fails on Blender 5.
2. **Three are worth using next to it:** HyperFrames (2D graphics over 3D), ffmpeg-skill (cut-downs and platform versions), rea-video (studying reference videos).
3. **Two are worth reading, not running:** OpenMontage (story and short-form guides), lemo-opuscar (directing guide; this repository already has it).
4. **One narrow use:** the Manim skill inside video-use, for maths videos.
5. **Four don't fit:** video-shotcraft, brag, autoclip, openmotion.
6. **No repository fills the biggest gaps** for Zach D Films-style work: anatomical and cutaway models, character rigs, fracture, fluids and GPU rendering.

## What was tested

| # | Repository | Installs | Blender 5 | Test and result |
|---|---|---|---|---|
| 1 | hyperframes | Yes (npm 0.10.83, no install scripts run) | Not applicable; its transparent video composites over Blender frames | 2 s at 1080×1920 with alpha rendered in 9 s as ProRes 4444, then composited over a Blipp frame. **Works** |
| 2 | OpenMontage | Yes (Python packages) | **Broken** | `blender_world` returned `success=True` but wrote no image and no `.blend` (see below) |
| 3 | video-use | Yes | Not applicable | Two-range edit rendered to 1080×1920 with loudness normalising in 5 s. Transcription not tested: it is a paid ElevenLabs call |
| 4 | lemo-opuscar | Already here | One upstream film mentions Blender; its code isn't in the repository | Identical `core/`; this fork contains the newest upstream commit |
| 5 | video-shotcraft | Yes | No | Template still rendered in 9 s: a product-page shot, 1920×1080 |
| 6 | brag | Not run | No | Read only. Works through HyperFrames, tested above |
| 7 | autoclip | `autoclip-mcp` package installs (88 packages) | No | Clipping not run: it needs long recordings and a language-model key or local model |
| 8 | openmotion | Dependencies resolve (dry run) | No | Studio not run. Pins HyperFrames 0.9.7; default route is a hosted service behind a sign-in |
| 9 | rea-video | Yes | No | Offline breakdown of a 9 s test clip: found all 3 shots, wrote VIDEO.md and a report |
| 10 | ffmpeg-skill | Yes (built from source, 9 min on one core) | No | Title, new audio and TikTok format in one command, 2 s; its 7 self-checks passed |

### The OpenMontage defect on Blender 5

`tools/graphics/templates/blender-world-runtime.py:379` sets the render engine to `BLENDER_EEVEE_NEXT`. Blender 5 renamed it `BLENDER_EEVEE`, so the script crashes there. Blender still exits with code 0, because OpenMontage doesn't pass `--python-exit-code`, and `blender_world.py` then reports success without checking that the files exist.

Changing that one name in a copy made it render on 5.0.1. The original is unchanged. Two lessons apply to our code, and Blipp already follows both: pass `--python-exit-code 1`, and check the output file, not the exit code.

## Each repository

### 1. HyperFrames: integrate as an optional overlay renderer
- **Does:** turns an HTML page with a seekable timeline into video, frame by frame. Over 400 ready-made blocks and components: captions, counters, charts, maps, transitions.
- **Use for us:** number read-outs, labels with leader lines, charts, map moves and kinetic captions over Blender footage. Blipp's `overlay.py` (Pillow) is enough for plain captions and one read-out; use HyperFrames when a shot needs more.
- **Watch:** anonymous usage data goes to PostHog by default; set `HYPERFRAMES_NO_TELEMETRY=1`. Some style templates need a HeyGen account. It also has text-to-speech and media tools that we don't need.

### 2. OpenMontage: read it, don't build on it
- **Does:** gives an agent 13 production pipelines with stages, approval gates, cost tracking and JSON schemas. Most value comes from about 160 tools, mostly wrappers for paid services. In our keyless test, 0 of 36 video, 0 of 31 image and 0 of 19 voice generators were available.
- **Best parts:** `skills/creative/short-form.md` (safe zones, hook timing), `storytelling.md` (But/Therefore, misconception first), `sound-design.md`, and the approval-gate idea.
- **Why not the base:** it would replace our working pipeline with a much larger one, steer towards paid AI-video generators, and is **AGPL-3.0**. Using it privately is fine. Copying its code into our product would bring AGPL obligations. Write our own rules from the ideas.

### 3. video-use: only the Manim skill, for now
- **Does:** edits real footage by reading a transcript instead of watching frames. Sound rules: cut at word boundaries, 30 ms audio fades, captions last.
- **Use for us:** we have no raw footage. `skills/manim-video` is a good guide for maths scenes. ffmpeg-skill has now taken over its editing workflow.

### 4. lemo-opuscar: already ours
- **Use for us:** `DIRECTOR.md` for craft, `core/audio` for sampled instruments and foley, `core/tts/asr_check.py` to check that a recorded voice says the script, and 2D styles for occasional non-3D episodes.
- **Licence:** code is MIT. The guides are CC BY-NC, with explicit permission to use them for your own films, including commercial ones, without credit.

### 5. video-shotcraft: skip
150 polished shots of web pages and product interfaces. Wrong subject and wrong shape (16:9) for us. Remotion needs a paid licence for larger companies.

### 6. brag: skip
Makes launch videos for software projects. The bundled music (CC BY 4.0, credit needed) and Kenney effects are the only reusable parts.

### 7. autoclip: skip for now
Finds highlights in long recordings. Useful only if Blipp later publishes long videos and wants shorts cut from them. Heavy: a web backend plus desktop app.

### 8. openmotion: skip
Recreates brand videos on top of an older HyperFrames version, and defaults to a cloud service. Using HyperFrames directly gives the same engine with fewer parts.

### 9. rea-video: keep standalone, for research
- **Does:** splits a reference video into shots and reports cuts, pace, captions, sounds and probable technique.
- **Use for us:** study the pacing of videos you admire, then write our own structure. Don't clone another creator's shots.
- **Watch:** without a vision model it guesses technique from pixel statistics (it says so, and gave 78% confidence on our clip). Voice separation downloads about 216 MB of models on first use; run it with `--no-stems` until you approve that. The interface is partly in Chinese; `--lang en` gives English reports.

### 10. ffmpeg-skill: keep standalone, for delivery
- **Does:** trims, joins, reframes, captions, loudness, platform presets and size limits, then measures the result.
- **Use for us:** teasers, alternative hooks, size-limited copies, and a second check on finished files. Blipp's own `mix.py`, `assemble.py` and `check.py` keep making the master.
- **Watch:** young project that changes daily; pin the version. Speech captions need a 250 MB model, which we don't need because we already have ElevenLabs word timings.

## Best option for each production stage

| Stage | Choice | Runner-up and why it lost |
|---|---|---|
| 1. Viral ideas | `blipp/IDEAS.md` scoring, plus rea-video on references | No repository predicts virality. OpenMontage's research stage is generic |
| 2. Script | Claude, with rules taken from OpenMontage's storytelling guide | lemo's DIRECTOR.md: aimed at longer films |
| 3. Narrative | Blipp house style (question, countdown, consequence) | OpenMontage: good arcs, written for 3-minute explainers |
| 4. Scene planning | `episode.json` and `plan.py` | OpenMontage `scene_plan` schema: richer camera vocabulary, but fixed times instead of voice-driven ones |
| 5. Storyboard | `blipp still` at key beats: real frames from the real scene | OpenMontage Backlot: nice board, heavy |
| 6. Assets | Blipp's checksummed CC0 list | OpenMontage's asset search: useful as a finder |
| 7. 3D modelling | Blipp `bl/` modules | Nothing in the ten. **Gap** |
| 8. Animation | Blipp physics bake and `keys.py`; Manim for pure maths | OpenMontage `blender_world`: scatter and fly-through only |
| 9. Camera | Blipp `direct.py` | None. **Gap: reusable camera presets** |
| 10. Lighting | Blipp `scene.py` | None |
| 11. Materials | Blipp `materials.py`, Poly Haven textures | None |
| 12. Visual effects | Blipp `fx.py` | None. **Gap: fracture, fluids, cloth** |
| 13. Voice | Blipp `voice.py`: one ElevenLabs read, cached, with word timings | OpenMontage, video-use: neither has the one-clock link |
| 14. Sound effects | Blipp `sfx.py`, driven by the simulation | ElevenLabs effects: a possible paid upgrade |
| 15. Music | Blipp `score.py`, plus lemo sampled instruments | Suno and similar: paid |
| 16. Editing | Blipp plan for the master; ffmpeg-skill for cut-downs | video-use: footage only |
| 17. Compositing | Blipp `overlay.py`; HyperFrames for complex graphics | shotcraft, openmotion: heavier routes to the same thing |
| 18. Rendering | Blender 5 Cycles through `bl/render.py`, on a GPU | None |
| 19. FFmpeg finishing | Blipp `assemble.py`, `mix.py` | ffmpeg-skill |
| 20. Vertical delivery | Blipp `check.py`, plus ffmpeg-skill `--for tiktok` or `shorts` | OpenMontage safe-zone table: adopt the numbers after checking them against current platform pages |
