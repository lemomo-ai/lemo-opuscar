# core/: the shared production tools

Command reference for `core/` and `tools/`. How the pieces fit together is in [`TECHNIQUE.md`](../TECHNIQUE.md). Run commands from the library root (`$LIB` in skill mode); Python is the library's `.venv/bin/python`. `<demo>` is any folder with an `index.html`.

## Install

| Command | What it does |
|---|---|
| `sh plugin/skills/lemo-opuscar/scripts/setup.sh` | find, clone or update the library; prints `LIB=<path>` |
| `… setup.sh deps` | core tier: npm packages, headless browser, `.venv` from `requirements.txt` |
| `… setup.sh deps voice` | adds `requirements-voice.txt` (kokoro-onnx, edge-tts, faster-whisper) and the Kokoro model |
| `… setup.sh deps music` | adds `requirements-music.txt` (numba, for `pluck.py`; `sampler.py` needs only the core) |
| `… setup.sh demo <slug>` | adds one style's demo source and poster (to read, not to render) |
| `… setup.sh deps reference` | adds `requirements-reference.txt` (yt-dlp, gallery-dl, instaloader) for `core/reference/reel.py` |
| `sh core/render/ffmpeg.sh ensure` \| `install` \| `check` \| `path` | ffmpeg 7+ (below) |
| `sh tools/fetch.sh voice` \| `hdri` \| `instruments <lib>` \| `instruments all` | Kokoro model · HDRIs · a sample library (`freepats`, `karoryfer`, `salamander`, `vcsl`, `vsco2ce`) |

Sizes are in TECHNIQUE.md §1.

## The page contract

| Global | Required | Meaning |
|---|---|---|
| `window.READY = true` | yes | set once fonts and images are loaded |
| `window.render(t)` | yes | draw the frame at second `t`; deterministic |
| `window.DUR` | video, events, readcheck | film length in seconds |
| `window.EV = [{t, type, …}]` | no | sound and cue events, exported by `events.mjs` |
| `window.TEXTS(t)` | readcheck | `[{id, text, x0, y0, x1, y1}]`: every on-screen text visible at `t`, with its box in pixels. Report an element's **full** text from its first visible frame (a typewriter that reports only the typed letters fails the check). Add `pass: true` to text the viewer isn't meant to read in full (a sign passed by, fine-print credits) |

The viewport is 1920×1080 at device scale 1, or `--size WxH`. `--q 'k=v&…'` reaches the page as `location.search`. A page error, or an HTTP error on a script, module or the page, stops the tool (exit 1). Other missing files (fetch, images, fonts) print `optional file missing: <URL>` and the tool carries on. The tools wait up to 180 s for `window.READY`.

## Render

| Command | What it does |
|---|---|
| `node core/render/still.mjs <demo> <t> [<t> …] [--range a:b:step] [--prefix t_] [--out dir]` | review stills as JPEGs (default `<demo>/stills/t_<t>.jpg`) |
| `node core/render/video.mjs <demo> [--fps 24] [--workers 3] [--out <demo>/out/video.mp4]` | every frame to a video; up to 6 workers for a single render. Each parallel version needs its own `--out` |
| `node core/render/events.mjs <demo> [--out <file>]` | export `{dur, ev}` to `<demo>/events.json` |
| `node core/render/readcheck.mjs <demo> [--step 0.04] [--latin-cps 15] [--cjk-cps 4.5] [--pad 1.5] [--min 1.5]` | reading-time check (below) |
| `.venv/bin/python core/render/sheet.py out.jpg img… [--cols 4] [--w 480]` | contact sheet |
| `.venv/bin/python core/render/srt.py cues.json out.srt` | subtitles from `[{t0, t1, text}]` |
| `sh core/render/mux.sh video.mp4 mix.wav out.mp4 [fps=24] [grain=2]` | mux and master (below) |

All four page tools take `--size WxH` (default `1920x1080`, even numbers) and `--q 'k=v'`.

**readcheck** asks the page for `window.TEXTS(t)` at every step. Each text must stay fully in frame, unchanged, for at least CJK characters ÷ 4.5 + other non-space characters ÷ 15 + 1.5 s, and never less than `--min`. A new `text` under the same `id` starts a new piece. Text marked `pass: true` (a shop sign in a fly-through, a label the camera sweeps past, fine-print licence credits on the end card) is listed as passing and not timed; never mark text the film needs read. Subtitles are checked by their `.srt`, not here.

**mux** runs a two-pass `loudnorm` to −14 LUFS / true peak −1.2 dB and a 4× oversampled, delay-compensated limiter for a true peak at or under −1 dBTP (if AAC still pushes a peak over, it encodes the audio again with a lower ceiling, picture copied, up to three times, and warns if the peak is still over), adds film grain (`grain` 0 = none) and prints the measured loudness. Silent audio is left at its level with a warning; short audio is padded, long audio cut at the picture's end; missing, damaged or truncated audio is refused. It never leaves a partial file.

## ffmpeg 7+

`core/render/ffmpeg.sh` gives every tool an ffmpeg 7 or newer. `video.mjs`, `mux.sh`, `tts_zh.py` and `reel.py` call `ensure` and put the folder it prints first on PATH: the project build in `$LIB/.tools/ffmpeg/bin` (ignored by git) when present, else a system ffmpeg 7+, else it installs the project build there on first use (one time, ~80 MB), so a new clone or a fresh container needs no manual step. `setup.sh deps` runs it too.

| Command | What it does |
|---|---|
| `sh core/render/ffmpeg.sh ensure` | print the bin folder of an ffmpeg 7+, installing the project build if needed; exit 1 if none |
| `sh core/render/ffmpeg.sh install` | (re)install the project build: BtbN/FFmpeg-Builds (sha256 from its `checksums.sha256`, the oldest maintained major ≥ 7), else johnvansickle.com (md5); Linux x86_64 / arm64. Elsewhere install ffmpeg 7+ yourself (macOS: `brew install ffmpeg`) |
| `sh core/render/ffmpeg.sh check` | which ffmpeg the tools use, its version, and a compatibility test (x264, AAC, loudnorm, alimiter, ebur128, concat) |
| `sh core/render/ffmpeg.sh path` | like `ensure`, without installing |

`LEMO_FETCH=0` forbids the download; `LEMO_FFMPEG_HOME` moves the build; `LEMO_FFMPEG_BTBN_URL` points at a mirror of the BtbN release.

## Reference Reels

`core/reference/reel.py` downloads public Instagram Reels to study (needs `setup.sh deps reference`), validates each one and keeps it in a persistent cache, so a reference is never downloaded twice.

| Command | What it does |
|---|---|
| `.venv/bin/python core/reference/reel.py get <url\|id>… [--cookies FILE] [--cookies-from-browser B] [--refresh] [--json]` | the cached file's path per Reel; downloads only what isn't cached |
| `… reel.py import <url\|id> <file>` | put a video the user downloaded or uploaded by hand into the cache (validated) |
| `… reel.py list` · `path <id>` · `verify [<id>…]` · `forget <id>` | list the cache, print one path, re-check sha256 + decode, remove one |

- **Methods, in order**: yt-dlp (primary), gallery-dl, instaloader, then the video URL in Instagram's own public embed page. A file counts only after validation: not a web page, a video stream with frame size and duration, and a full decode without errors (ffprobe/ffmpeg).
- **Limits are respected, never bypassed**: no login automation, passwords or proxy rotation; private or removed Reels stay unavailable. A rate limit (HTTP 429) or an unreachable network stops the chain (switching downloaders would only add load), waits `LEMO_REF_RETRY_WAIT` s (default 60) and retries yt-dlp once.
- **Optional session**: the user's own logged-in cookies, Netscape `cookies.txt` from their browser: `--cookies FILE`, else `$LEMO_IG_COOKIES`, else `~/.config/lemo-opuscar/instagram-cookies.txt`. It must be a regular file readable only by its owner (`chmod 600`), and is never copied, logged or cached. An expired `sessionid` is noticed before use; a session Instagram refuses is reported (log in again, export again) and the method is retried anonymously.
- **Manual upload last**: when every method fails, exit 3 with the reason and the `import` command.
- **Cache**: `$LEMO_REF_CACHE`, else `$XDG_CACHE_HOME/lemo-opuscar/references`, else `~/.cache/lemo-opuscar/references`: `instagram/<ID>/<ID>.mp4` + `meta.json` (URL, method, sha256, size, duration, frame size, codecs, caption, attempts) and `index.json` (sha256 → ID; an identical video under a second ID is hard-linked, not stored twice). A cached file is re-checked by sha256 before reuse and fetched again if damaged. It lives outside the library, so it survives updates and new clones on the same machine; on an ephemeral cloud container point `LEMO_REF_CACHE` at storage that persists.
- Exit codes: 0 ok · 1 failure · 2 usage · 3 every method failed (manual upload needed) · 4 setup (ffprobe missing).

## Audio

| Command | What it does |
|---|---|
| `.venv/bin/python core/tts/tts.py lines.json out_dir` | Kokoro, offline. `lines.json` = `[{id, text, voice?, speed?, lang?}]` (defaults `af_bella`, `0.92`, `en-us`; Chinese: `"lang": "cmn"`, a `zf_*`/`zm_*` voice). Writes `<id>.wav` (24 kHz, trimmed) and `dur.json`. Needs a library path under 160 bytes (espeak-ng); it checks |
| `.venv/bin/python core/tts/tts_zh.py lines.json out_dir [--voice zh-CN-XiaoxiaoNeural] [--rate +0%] [--pitch +0Hz]` | edge-tts (Microsoft), online; same outputs as `tts.py`. Per line: `voice`, `rate`, `pitch`, `say` (what is spoken when it differs from `text`). Caches in `out_dir/.cache/`. Voices: `.venv/bin/python -m edge_tts --list-voices` |
| `.venv/bin/python core/tts/asr_check.py lines.json voices_dir [--lang en\|zh\|ja\|ko\|auto] [--threshold 0.92] [--model base]` | speech-to-text check of every `<id>.wav`; writes `words.json` (word timestamps). English must match word for word (0–999 count the same as their words); Chinese, Japanese, Korean compare by character similarity ≥ `--threshold`, each number by its value (十九 = 19, 一万九千 = 1.9万, 三点五 = 3.5, 百分之三十 = 30%); a number heard as a different number fails the line. An `asr` field in a line overrides the expected text (names, and in English decimals and times: write it as Whisper does) |
| `core/audio/sfx.py` | procedural foley and mix helpers: filters, envelopes, `click`, `whoosh`, `thump`, `ding`…, `compress`, `limit`, `add(buf, sound, at, gain, pan)` |
| `core/audio/sampler.py`, `core/audio/pluck.py` | sampled instruments and plucked-string modelling ([`audio/INSTRUMENTS.md`](audio/INSTRUMENTS.md)). The sample libraries a score needs are downloaded when it is rendered, all missing ones at once (`LEMO_FETCH=0`: only name the `fetch.sh instruments <lib>` commands). `.venv/bin/python core/audio/sampler.py --need <mix.py | names>` fetches them up front, before a long render (it also runs from a plain `python3`). `credits(names)` writes the CREDITS lines |

## Picture helpers

| File | What it is |
|---|---|
| `core/lib.js` | seeded random `mulberry`, `hash`, `vnoise`, `clamp(x,a,b)`, `lerp(a,b,t)`, `seg(t,a,b)` (0→1 between a and b), easing on 0–1 (`ss(t)`, `eio(t)`, `eo(t)`, `ei(t)`, `back(t,s)`, `spring(t,k,z)`), `monotone`/`track` interpolation, envelope `env` |
| `core/three/post.js` | three.js post: physical depth of field, GTAO, bloom, colour grade, 2× supersampling |
| `core/post/crt.js` | WebGL2 CRT / VHS pass over a 2D canvas |
| `core/fonts/` | Fredoka, Lilita One, IM Fell English, ZCOOL KuaiLe (OFL, [`fonts/OFL.md`](fonts/OFL.md)) as subsets; ZCOOL holds only ≈ 200 characters |
| `core/assets/polyhaven/` | CC0 HDRIs and models (`SOURCES.md`) |

## Image generation

The styles marked ✦ in the style list (`"needs": ["image-generation"]` in their `style.json`) draw their characters, props or panels with an image generator. The library has none of its own: the user brings one.

| Command | What it does |
|---|---|
| `python3 core/image/gen_image.py --check` | is the Codex CLI installed and signed in? Exit 0 if so, 4 if not, with a different message for "not installed" and "not signed in". The first real image confirms that the account can generate images |
| `python3 core/image/gen_image.py "<prompt>" --aspect 16:9 --out "<project>/gen" --name <base> [--ref <image> …] [--edit]` | one image through `codex exec` (read-only sandbox, its built-in `image_gen`) → `<project>/gen/<base>_<date-time>.png`, path printed. `--ref` attaches a reference sheet (repeatable); `--edit` changes the first `--ref` and keeps the rest of it. A wrong aspect is retried, then kept as `…_wrongaspect.png`. Exit 2 no image, 3 wrong aspect, 4 setup (no Codex, a missing reference, a bad argument) |

- **Codex CLI**: installed, and signed in (`codex login`) to an account that can generate images. A failed generation prints Codex's own error (no credits, no access).
- **Another image tool** (an image API or app, or the user's own drawings): the style's `STYLE.md` gives the prompts, sizes and file names; the user makes the images there and saves them under those names.
- **Neither**: a film in that style cannot start. Say so in the brief and offer other styles that fit the topic; never draw stand-in characters in code.
- Prompts and reference images go to the image service the user chose. Before generating, tell the user how many images and of what.

## Environment variables

| Variable | Meaning |
|---|---|
| `LEMO_OPUSCAR_HOME` | where `setup.sh` keeps the library (default `~/lemo-opuscar`) |
| `PLAYWRIGHT_CHROME` | a Chrome / headless-shell executable instead of Playwright's |
| `LEMO_ANGLE` | WebGL backend (default `metal` on macOS; `default` passes none). A virtualised adapter (most cloud VMs and CI runners) creates the demo's context and then drops it, so WebGL styles draw nothing: `LEMO_ANGLE=swiftshader` asks for software rendering up front and renders them, slowly |
| `RENDER_SLOTS` | optional; limits concurrent full renders across processes |
| `LEMO_FETCH=0` | `sampler.py` doesn't download missing sample libraries; it stops and names the `fetch.sh` commands; `ffmpeg.sh` doesn't download ffmpeg |
| `LEMO_FFMPEG_HOME`, `LEMO_FFMPEG_BTBN_URL` | where the project ffmpeg lives (default `$LIB/.tools/ffmpeg`); a mirror of the BtbN release |
| `LEMO_REF_CACHE`, `LEMO_IG_COOKIES`, `LEMO_REF_RETRY_WAIT`, `LEMO_REF_TIMEOUT` | reference cache folder; the user's cookies.txt; seconds to wait after a rate limit (0 = no retry); seconds per download attempt |
| `LEMO_COLOR=bt709` | `mux.sh` writes limited-range BT.709 instead of the default full-range output |
| `WHISPER_MODEL` | Whisper model name or local folder for `asr_check.py` (same as `--model`; default `base.en` for English, `small` for Chinese, `base` otherwise) |
| `HF_ENDPOINT` | Hugging Face mirror for the Whisper download |

## Exit codes

| Tool | 0 | 1 | 2 |
|---|---|---|---|
| render tools | done | page error, a lost WebGL context (blank frames), missing required file, ffmpeg failure | usage, no `index.html`, `--out` already being written |
| `readcheck.mjs` | all texts long enough | some too short or never fully visible | could not check (no `TEXTS`) |
| `mux.sh` | film written | any failure | – |
| `tts.py`, `srt.py` | done | bad input, missing model, path too long | usage |
| `tts_zh.py` | done | bad input | network unreachable |
| `asr_check.py` | all lines pass | mismatches | model failed to load |
