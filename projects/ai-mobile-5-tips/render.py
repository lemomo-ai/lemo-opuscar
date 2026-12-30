#!/usr/bin/env python3
"""
Lemo-Opuscar Scriptable Video Renderer

100% data-driven from script.json:
- Inline SVG (`scene.svg`) and foreground UI card (`scene.ui_html` or `scene.layout`)
- Scriptable stock queries (`stock_queries` or `stock_query`) via Pixabay -> Coverr
- Single-take Gemini TTS (one consistent speaker voice) -> single-take Edge TTS fallback
- Pure-Python ambient BGM + UI SFX (whoosh / pop / chime)
- Arabic-free Bengali SRT captions directly from script.json
"""

import argparse
import asyncio
import base64
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import urllib.parse
import urllib.request
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCRIPT_PATH = ROOT / "script.json"
HTML_PATH = ROOT / "index.html"
OUT_DIR = ROOT / "out"
WORK_DIR = ROOT / ".work"


def run(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=check, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def ffprobe_duration(path: Path) -> float:
    res = run([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(path),
    ])
    return float(res.stdout.decode().strip() or 0.0)


def format_srt_time(seconds: float) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
    hrs, ms = divmod(ms, 3_600_000)
    mins, ms = divmod(ms, 60_000)
    secs, ms = divmod(ms, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def write_bengali_srt(scenes: list[dict], srt_path: Path) -> None:
    lines: list[str] = []
    idx = 1
    for sc in scenes:
        words = (sc.get("voiceover") or "").strip().split()
        if not words:
            continue
        chunk_size = 5
        chunks = [" ".join(words[i:i + chunk_size]) for i in range(0, len(words), chunk_size)]
        span = max(0.5, sc["end"] - sc["start"])
        step = span / len(chunks)
        for c_i, text in enumerate(chunks):
            t0 = sc["start"] + c_i * step
            t1 = min(sc["end"], t0 + step)
            lines.append(str(idx))
            lines.append(f"{format_srt_time(t0)} --> {format_srt_time(t1)}")
            lines.append(text)
            lines.append("")
            idx += 1
    srt_path.write_text("\n".join(lines), encoding="utf-8")


def fetch_stock_video(queries: list[str], out_mp4: Path) -> bool:
    """Fetch background MP4 from script-provided queries via Pixabay -> Coverr."""
    pixabay_key = os.getenv("PIXABAY_API_KEY", "").strip()
    coverr_key = os.getenv("COVERR_API_KEY", "").strip()
    clean_queries = [q.strip() for q in queries if q and q.strip()]
    print(f"[stock] Keys: PIXABAY={'YES' if pixabay_key else 'NO'}, COVERR={'YES' if coverr_key else 'NO'}, queries={clean_queries}")
    if not clean_queries or (not pixabay_key and not coverr_key):
        return False

    bad_words = ("subscribe", "outro", "green screen", "chroma")
    if pixabay_key:
        for q in clean_queries:
            try:
                url = f"https://pixabay.com/api/videos/?key={urllib.parse.quote(pixabay_key)}&q={urllib.parse.quote(q)}&per_page=8"
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 lemo-opuscar/3.0"})
                with urllib.request.urlopen(req, timeout=20) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                hits = data.get("hits", [])
                print(f"[stock] Pixabay q='{q}' -> {len(hits)} hits")
                for hit in hits:
                    tags = (hit.get("tags") or "").lower()
                    if any(b in tags for b in bad_words):
                        continue
                    vids = hit.get("videos") or {}
                    mp4_url = (vids.get("large") or vids.get("medium") or vids.get("small") or {}).get("url")
                    if mp4_url:
                        req_dl = urllib.request.Request(mp4_url, headers={"User-Agent": "Mozilla/5.0"})
                        with urllib.request.urlopen(req_dl, timeout=30) as r:
                            out_mp4.write_bytes(r.read())
                        if out_mp4.exists() and out_mp4.stat().st_size > 80_000:
                            print(f"[stock] Downloaded Pixabay clip ({out_mp4.stat().st_size}B) for '{q}'")
                            return True
            except Exception as exc:
                print(f"[stock] Pixabay error q='{q}': {exc}", file=sys.stderr)

    if coverr_key:
        for q in clean_queries:
            try:
                url = f"https://api.coverr.co/videos?query={urllib.parse.quote(q)}&page_size=6"
                req = urllib.request.Request(url, headers={"Authorization": f"Bearer {coverr_key}", "User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=20) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                hits = data.get("hits", [])
                print(f"[stock] Coverr q='{q}' -> {len(hits)} hits")
                for hit in hits:
                    mp4_url = (hit.get("urls") or {}).get("mp4")
                    if mp4_url:
                        req_dl = urllib.request.Request(mp4_url, headers={"User-Agent": "Mozilla/5.0"})
                        with urllib.request.urlopen(req_dl, timeout=30) as r:
                            out_mp4.write_bytes(r.read())
                        if out_mp4.exists() and out_mp4.stat().st_size > 80_000:
                            print(f"[stock] Downloaded Coverr clip ({out_mp4.stat().st_size}B) for '{q}'")
                            return True
            except Exception as exc:
                print(f"[stock] Coverr error q='{q}': {exc}", file=sys.stderr)

    return False



def _query_to_list(val) -> list[str]:
    if isinstance(val, list):
        return [str(q).strip() for q in val if str(q).strip()]
    if isinstance(val, str) and val.strip():
        return [val.strip()]
    return []


def build_scene_stock_bg(
    scenes: list[dict],
    fallback_queries: list[str],
    width: int,
    height: int,
    fps: int,
    out_mp4: Path,
) -> bool:
    """Download per-scene stock clips and concat them synced to each scene's exact timing."""
    pixabay_key = os.getenv("PIXABAY_API_KEY", "").strip()
    coverr_key = os.getenv("COVERR_API_KEY", "").strip()
    if not pixabay_key and not coverr_key:
        print("[stock] Keys: PIXABAY=NO, COVERR=NO -> skipping stock footage")
        return False

    cache_dir = WORK_DIR / "stock_cache"
    seg_dir = WORK_DIR / "stock_segs"
    cache_dir.mkdir(parents=True, exist_ok=True)
    seg_dir.mkdir(parents=True, exist_ok=True)

    clip_cache: dict[str, Path] = {}
    first_clip: Path | None = None
    scene_clips: list[Path | None] = []
    any_downloaded = False

    for i, sc in enumerate(scenes):
        sc_queries = _query_to_list(sc.get("stock_queries")) or _query_to_list(sc.get("stock_query"))
        queries = sc_queries if sc_queries else fallback_queries
        if not queries:
            scene_clips.append(None)
            continue

        cache_key = "|".join(q.lower() for q in queries)
        if cache_key in clip_cache:
            clip_path = clip_cache[cache_key]
            print(f"[stock] scene={sc.get('id', i)} reusing cached clip for {queries}")
        else:
            clip_path = cache_dir / f"clip_{i}.mp4"
            ok = fetch_stock_video(queries, clip_path)
            if ok and clip_path.exists():
                clip_cache[cache_key] = clip_path
                any_downloaded = True
                if first_clip is None:
                    first_clip = clip_path
            else:
                clip_path = None
        scene_clips.append(clip_path)

    if not any_downloaded:
        print("[stock] No stock clips matched any scene query.")
        return False

    seg_files: list[Path] = []
    for i, sc in enumerate(scenes):
        dur = max(0.2, float(sc["end"]) - float(sc["start"]))
        seg_out = seg_dir / f"seg_{i:02d}.mp4"
        clip = scene_clips[i] or first_clip
        if clip is not None and clip.exists():
            run([
                "ffmpeg", "-y",
                "-stream_loop", "-1", "-i", str(clip),
                "-t", f"{dur:.3f}",
                "-vf", f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},fps={fps},setsar=1,format=yuv420p",
                "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                str(seg_out),
            ])
        else:
            run([
                "ffmpeg", "-y",
                "-f", "lavfi", "-i", f"color=c=#0B1026:s={width}x{height}:r={fps}:d={dur:.3f}",
                "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
                str(seg_out),
            ])
        seg_files.append(seg_out)

    concat_list = WORK_DIR / "stock_concat.txt"
    concat_lines = [f"file '{p.as_posix()}'" for p in seg_files]
    concat_list.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")

    run([
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0", "-i", str(concat_list),
        "-c", "copy", "-movflags", "+faststart",
        str(out_mp4),
    ])
    print(f"[stock] Built per-scene background MP4 ({len(seg_files)} scenes) -> {out_mp4}")
    return out_mp4.exists() and out_mp4.stat().st_size > 50_000

def generate_gemini_tts_single_take(full_text: str, voice_name: str, style_prompt: str, out_wav: Path) -> bool:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("[tts] GEMINI_API_KEY not set")
        return False

    model = os.getenv("GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts").strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={urllib.parse.quote(api_key)}"
    prompt_text = (
        f"{style_prompt.strip()}\n"
        f"IMPORTANT: Keep ONE single consistent speaker voice from start to finish.\n\n"
        f"Read aloud:\n{full_text}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt_text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice_name}}},
        },
    }
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    candidates = data.get("candidates") or []
    parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
    inline = parts[0].get("inlineData") if parts else None
    if not inline or not inline.get("data"):
        return False

    pcm_bytes = base64.b64decode(inline["data"])
    mime = (inline.get("mimeType") or "").lower()
    if "wav" in mime:
        out_wav.write_bytes(pcm_bytes)
    else:
        with wave.open(str(out_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(24000)
            wf.writeframes(pcm_bytes)
    return out_wav.exists() and out_wav.stat().st_size > 5000


async def generate_edge_tts(text: str, voice: str, out_mp3: Path) -> None:
    import edge_tts  # type: ignore

    communicate = edge_tts.Communicate(text=text, voice=voice, rate="+2%", pitch="-1Hz")
    await communicate.save(str(out_mp3))


def make_silence_wav(path: Path, duration: float, sample_rate: int = 44100) -> None:
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * int(duration * sample_rate))


def allocate_scene_timings(scenes: list[dict], total: float) -> None:
    weights = [max(1, len((sc.get("voiceover") or "").strip())) for sc in scenes]
    w_sum = sum(weights)
    cursor = 0.0
    for i, sc in enumerate(scenes):
        dur = total * (weights[i] / w_sum)
        sc["start"] = round(cursor, 3)
        sc["end"] = round(total if i == len(scenes) - 1 else cursor + dur, 3)
        cursor += dur


def build_voice_track(scenes: list[dict], edge_voice: str, gemini_voice: str, voice_style: str, out_wav: Path, skip_tts: bool = False) -> float:
    vo_dir = WORK_DIR / "vo"
    vo_dir.mkdir(parents=True, exist_ok=True)
    warm_eq = "highpass=f=80,equalizer=f=3000:t=q:w=1.2:g=2.2"
    full_text = "\n\n".join((sc.get("voiceover") or "").strip() for sc in scenes if (sc.get("voiceover") or "").strip())

    if skip_tts:
        total = sum(float(sc.get("min_duration", 5.5)) for sc in scenes)
        make_silence_wav(out_wav, total)
        allocate_scene_timings(scenes, total)
        return round(total, 3)

    raw_gem = vo_dir / "full_gemini.wav"
    try:
        if generate_gemini_tts_single_take(full_text, gemini_voice, voice_style, raw_gem):
            dur = ffprobe_duration(raw_gem)
            total = dur + 0.6
            run([
                "ffmpeg", "-y", "-i", str(raw_gem),
                "-af", f"{warm_eq},apad=whole_dur={total:.3f}",
                "-ar", "44100", "-ac", "1", str(out_wav),
            ])
            allocate_scene_timings(scenes, total)
            print(f"[tts] Single-take Gemini TTS OK ({dur:.2f}s, voice={gemini_voice})")
            return round(total, 3)
    except Exception as exc:
        print(f"[tts] Gemini single-take failed: {exc}", file=sys.stderr)

    raw_mp3 = vo_dir / "full_edge.mp3"
    try:
        asyncio.run(generate_edge_tts(full_text.replace("\n\n", " ... "), edge_voice, raw_mp3))
        dur = ffprobe_duration(raw_mp3)
        total = dur + 0.6
        run([
            "ffmpeg", "-y", "-i", str(raw_mp3),
            "-af", f"{warm_eq},apad=whole_dur={total:.3f}",
            "-ar", "44100", "-ac", "1", str(out_wav),
        ])
        allocate_scene_timings(scenes, total)
        print(f"[tts] Single-take Edge TTS fallback OK ({dur:.2f}s, voice={edge_voice})")
        return round(total, 3)
    except Exception as exc:
        print(f"[warn] All TTS failed: {exc}; using silence", file=sys.stderr)
        total = sum(float(sc.get("min_duration", 5.5)) for sc in scenes)
        make_silence_wav(out_wav, total)
        allocate_scene_timings(scenes, total)
        return round(total, 3)


def synthesize_audio_bed(scenes: list[dict], total: float, out_wav: Path, sample_rate: int = 44100) -> None:
    n = int(math.ceil(total * sample_rate))
    buf = [0.0] * n
    chords = [(220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (196.0, 261.63, 329.63), (196.0, 246.94, 293.66)]
    for i in range(n):
        t = i / sample_rate
        ci = int(t // 4.0) % len(chords)
        lt = t % 4.0
        env = min(1.0, lt / 0.35) * min(1.0, (4.0 - lt) / 0.35)
        f = chords[ci]
        val = math.sin(2*math.pi*f[0]*t)*0.34 + math.sin(2*math.pi*f[1]*t)*0.24 + math.sin(2*math.pi*f[2]*t)*0.20 + math.sin(2*math.pi*(f[0]*0.5)*t)*0.22
        buf[i] += val * env * (0.84 + 0.16 * math.sin(2*math.pi*2.03*t)) * 0.12
    for sc in scenes:
        s_idx = int(sc["start"] * sample_rate)
        sfx = sc.get("sfx", "pop")
        dur = 0.42 if sfx == "whoosh" else (0.55 if sfx == "chime" else 0.16)
        length = int(dur * sample_rate)
        for j in range(length):
            idx = s_idx + j
            if idx >= n:
                break
            tt = j / sample_rate
            if sfx == "whoosh":
                p = j / length
                buf[idx] += math.sin(2*math.pi*(140 + 420*p)*tt) * math.sin(math.pi*p) * 0.22
            elif sfx == "chime":
                buf[idx] += (math.sin(2*math.pi*587.33*tt)*0.6 + math.sin(2*math.pi*880*tt)*0.4) * math.exp(-tt*6.5) * 0.24
            else:
                buf[idx] += math.sin(2*math.pi*(540 - 260*(j/length))*tt) * math.exp(-tt*22) * 0.25
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for sample in buf:
            frames.extend(struct.pack("<h", int(max(-0.98, min(0.98, sample)) * 32767)))
        wf.writeframes(bytes(frames))


def render_frames_to_video(timeline: dict, width: int, height: int, fps: int, out_video: Path, stock_mp4: Path | None) -> None:
    from playwright.sync_api import sync_playwright  # type: ignore

    total = timeline["total"]
    total_frames = int(math.ceil(total * fps))
    use_alpha = stock_mp4 is not None

    if use_alpha:
        overlay_mov = WORK_DIR / "overlay.mov"
        ffmpeg_proc = subprocess.Popen([
            "ffmpeg", "-y", "-f", "image2pipe", "-vcodec", "png", "-framerate", str(fps), "-i", "-",
            "-c:v", "png", "-pix_fmt", "rgba", str(overlay_mov),
        ], stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    else:
        ffmpeg_proc = subprocess.Popen([
            "ffmpeg", "-y", "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(fps), "-i", "-",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            str(out_video),
        ], stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": width, "height": height})
        page.goto(HTML_PATH.as_uri(), wait_until="networkidle")
        page.evaluate("tl => { window.__TIMELINE = tl; window.__TOTAL_DURATION = tl.total; window.__setTime(0); }", timeline)
        page.wait_for_timeout(250)
        assert ffmpeg_proc.stdin is not None
        for frame_i in range(total_frames):
            t = frame_i / fps
            page.evaluate(f"window.__setTime({t:.5f})")
            img = page.screenshot(type="png", omit_background=True) if use_alpha else page.screenshot(type="jpeg", quality=92)
            ffmpeg_proc.stdin.write(img)
            if frame_i % (fps * 5) == 0:
                print(f"[render] {frame_i}/{total_frames} frames ({t:.1f}s/{total:.1f}s)")
        ffmpeg_proc.stdin.close()
        ffmpeg_proc.wait()
        browser.close()
        if ffmpeg_proc.returncode != 0:
            raise RuntimeError(ffmpeg_proc.stderr.read().decode(errors="ignore") if ffmpeg_proc.stderr else "ffmpeg failed")

    if use_alpha and stock_mp4 is not None:
        run([
            "ffmpeg", "-y",
            "-stream_loop", "-1", "-i", str(stock_mp4),
            "-i", str(WORK_DIR / "overlay.mov"),
            "-filter_complex",
            f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},setsar=1[bg];[bg][1:v]overlay=0:0:shortest=1[v]",
            "-map", "[v]", "-t", f"{total:.3f}",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            str(out_video),
        ])


def main() -> None:
    parser = argparse.ArgumentParser(description="Lemo-Opuscar Scriptable Video Renderer")
    parser.add_argument("--skip-tts", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    WORK_DIR.mkdir(parents=True, exist_ok=True)

    config = json.loads(SCRIPT_PATH.read_text(encoding="utf-8"))
    scenes = config["scenes"]
    width = int(config.get("width", 1080))
    height = int(config.get("height", 1920))
    fps = int(config.get("fps", 30))
    theme = os.getenv("VIDEO_THEME", config.get("theme") or "flat-space-explainer")
    edge_voice = os.getenv("EDGE_VOICE", config.get("edge_voice", "bn-BD-PradeepNeural"))
    gemini_voice = os.getenv("GEMINI_VOICE", config.get("gemini_voice", "Puck"))
    voice_style = config.get("voice_style", "Speak naturally in one consistent voice.")
    use_stock = bool(config.get("use_stock_video", False))

    raw_queries = config.get("stock_queries")
    if isinstance(raw_qu(full_text.replace("\n\n", " ... "), edge_voice, raw_mp3))
        dur = ffprobe_duration(raw_mp3)
        total = dur + 0.6
        run([
            "ffmpeg", "-y", "-i", str(raw_mp3),
            "-af", f"{warm_eq},apad=whole_dur={total:.3f}",
            "-ar", "44100", "-ac", "1", str(out_wav),
        ])
        allocate_scene_timings(scenes, total)
        print(f"[tts] Single-take Edge TTS fallback OK ({dur:.2f}s, voice={edge_voice})")
        return round(total, 3)
    except Exception as exc:
        print(f"[warn] All TTS failed: {exc}; using silence", file=sys.stderr)
        total = sum(float(sc.get("min_duration", 5.5)) for sc in scenes)
        make_silence_wav(out_wav, total)
        allocate_scene_timings(scenes, total)
        return round(total, 3)


def synthesize_audio_bed(scenes: list[dict], total: float, out_wav: Path, sample_rate: int = 44100) -> None:
    n = int(math.ceil(total * sample_rate))
    buf = [0.0] * n
    chords = [(220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (196.0, 261.63, 329.63), (196.0, 246.94, 293.66)]
    for i in range(n):
        t = i / sample_rate
        ci = int(t // 4.0) % len(chords)
        lt = t % 4.0
        env = min(1.0, lt / 0.35) * min(1.0, (4.0 - lt) / 0.35)
        f = chords[ci]
        val = math.sin(2*math.pi*f[0]*t)*0.34 + math.sin(2*math.pi*f[1]*t)*0.24 + math.sin(2*math.pi*f[2]*t)*0.20 + math.sin(2*math.pi*(f[0]*0.5)*t)*0.22
        buf[i] += val * env * (0.84 + 0.16 * math.sin(2*math.pi*2.03*t)) * 0.12
    for sc in scenes:
        s_idx = int(sc["start"] * sample_rate)
        sfx = sc.get("sfx", "pop")
        dur = 0.42 if sfx == "whoosh" else (0.55 if sfx == "chime" else 0.16)
        length = int(dur * sample_rate)
        for j in range(length):
            idx = s_idx + j
            if idx >= n:
                break
            tt = j / sample_rate
            if sfx == "whoosh":
                p = j / length
                buf[idx] += math.sin(2*math.pi*(140 + 420*p)*tt) * math.sin(math.pi*p) * 0.22
            elif sfx == "chime":
                buf[idx] += (math.sin(2*math.pi*587.33*tt)*0.6 + math.sin(2*math.pi*880*tt)*0.4) * math.exp(-tt*6.5) * 0.24
            else:
                buf[idx] += math.sin(2*math.pi*(540 - 260*(j/length))*tt) * math.exp(-tt*22) * 0.25
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for sample in buf:
            frames.extend(struct.pack("<h", int(max(-0.98, min(0.98, sample)) * 32767)))
        wf.writeframes(bytes(frames))


def render_frames_to_video(timeline: dict, width: int, height: int, fps: int, out_video: Path, stock_mp4: Path | None) -> None:
    from playwright.sync_api import sync_playwright  # type: ignore

    total = timeline["total"]
    total_frames = int(math.ceil(total * fps))
    use_alpha = stock_mp4 is not None

    if use_alpha:
        overlay_mov = WORK_DIR / "overlay.mov"
        ffmpeg_proc = subprocess.Popen([
            "ffmpeg", "-y", "-f", "image2pipe", "-vcodec", "png", "-framerate", str(fps), "-i", "-",
            "-c:v", "png", "-pix_fmt", "rgba", str(overlay_mov),
        ], stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    else:
        ffmpeg_proc = subprocess.Popen([
            "ffmpeg", "-y", "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(fps), "-i", "-",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            str(out_video),
        ], stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": width, "height": height})
        page.goto(HTML_PATH.as_uri(), wait_until="networkidle")
        page.evaluate("tl => { window.__TIMELINE = tl; window.__TOTAL_DURATION = tl.total; window.__setTime(0); }", timeline)
        page.wait_for_timeout(250)
        assert ffmpeg_proc.stdin is not None
        for frame_i in range(total_frames):
            t = frame_i / fps
            page.evaluate(f"window.__setTime({t:.5f})")
            img = page.screenshot(type="png", omit_background=True) if use_alpha else page.screenshot(type="jpeg", quality=92)
            ffmpeg_proc.stdin.write(img)
            if frame_i % (fps * 5) == 0:
                print(f"[render] {frame_i}/{total_frames} frames ({t:.1f}s/{total:.1f}s)")
        ffmpeg_proc.stdin.close()
        ffmpeg_proc.wait()
        browser.close()
        if ffmpeg_proc.returncode != 0:
            raise RuntimeError(ffmpeg_proc.stderr.read().decode(errors="ignore") if ffmpeg_proc.stderr else "ffmpeg failed")

    if use_alpha and stock_mp4 is not None:
        run([
            "ffmpeg", "-y",
            "-stream_loop", "-1", "-i", str(stock_mp4),
            "-i", str(WORK_DIR / "overlay.mov"),
            "-filter_complex",
            f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},setsar=1[bg];[bg][1:v]overlay=0:0:shortest=1[v]",
            "-map", "[v]", "-t", f"{total:.3f}",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            str(out_video),
        ])


def main() -> None:
    parser = argparse.ArgumentParser(description="Lemo-Opuscar Scriptable Video Renderer")
    parser.add_argument("--skip-tts", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    WORK_DIR.mkdir(parents=True, exist_ok=True)

    config = json.loads(SCRIPT_PATH.read_text(encoding="utf-8"))
    scenes = config["scenes"]
    width = int(config.get("width", 1080))
    height = int(config.get("height", 1920))
    fps = int(config.get("fps", 30))
    theme = os.getenv("VIDEO_THEME", config.get("theme") or "flat-space-explainer")
    edge_voice = os.getenv("EDGE_VOICE", config.get("edge_voice", "bn-BD-PradeepNeural"))
    gemini_voice = os.getenv("GEMINI_VOICE", config.get("gemini_voice", "Puck"))
    voice_style = config.get("voice_style", "Speak naturally in one consistent voice.")
    use_stock = bool(config.get("use_stock_video", False))

    raw_queries = config.get("stock_queries")
    if isinstance(raw_queries, list):
        stock_queries = [str(q) for q in raw_queries]
    elif config.get("stock_query"):
        stock_queries = [str(config["stock_query"])]
    else:
        stock_queries = []

    voice_wav = WORK_DIR / "voice.wav"
    bed_wav = WORK_DIR / "bed.wav"
    silent_mp4 = WORK_DIR / "silent.mp4"
    final_mp4 = OUT_DIR / "ai_mobile_5_tips.mp4"
    final_srt = OUT_DIR / "ai_mobile_5_tips.srt"

    if args.self_test:
        total = build_voice_track(scenes, edge_voice, gemini_voice, voice_style, voice_wav, skip_tts=True)
        synthesize_audio_bed(scenes, total, bed_wav)
        write_bengali_srt(scenes, final_srt)
        print(f"[self-test OK] theme={theme}, total={total:.2f}s, srt={final_srt.stat().st_size}B")
        return

    stock_mp4: Path | None = None
    if use_stock and stock_queries:
        candidate = WORK_DIR / "stock_bg.mp4"
        if fetch_stock_video(stock_queries, candidate):
            stock_mp4 = candidate

    total = build_voice_track(scenes, edge_voice, gemini_voice, voice_style, voice_wav, skip_tts=args.skip_tts)
    timeline = {
        "theme": theme,
        "brand": config.get("brand", ""),
        "total_steps": int(config.get("total_steps", 5)),
        "transparent": stock_mp4 is not None,
        "total": total,
        "scenes": scenes,
    }
    (OUT_DIR / "timeline.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")
    write_bengali_srt(scenes, final_srt)

    synthesize_audio_bed(scenes, total, bed_wav)
    render_frames_to_video(timeline, width, height, fps, silent_mp4, stock_mp4)

    run([
        "ffmpeg", "-y", "-i", str(silent_mp4), "-i", str(voice_wav), "-i", str(bed_wav),
        "-filter_complex",
        "[1:a]volume=1.0[vo];[2:a]volume=0.78[bed];[vo][bed]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[aout]",
        "-map", "0:v", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
        str(final_mp4),
    ])
    shutil.rmtree(WORK_DIR, ignore_errors=True)
    print(f"[done] MP4={final_mp4} stock={'YES' if stock_mp4 else 'NO'}")


if __name__ == "__main__":
    main()
