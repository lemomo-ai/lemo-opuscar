#!/usr/bin/env python3
"""
Lemo-Opuscar × FFM Video Render Pipeline

Features:
- Natural Voiceover: Gemini TTS (gemini-2.5-flash-preview-tts) via GEMINI_API_KEY
  with expressive style prompt -> automatic fallback to tuned edge-tts
- Scriptable Background: Pixabay Videos API -> Coverr API -> animated canvas
- 4 Themes: flat-space-explainer, explainer_orange, kinetic_yellow_black, cyber_neon
- Procedural ambient BGM + UI transition SFX (whoosh / pop / chime) in pure Python
- Arabic-free Bengali SRT captions written straight from script.json
- Deterministic 30 fps headless Chromium (Playwright) frame capture -> FFmpeg mux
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
        chunk_size = 6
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


def fetch_stock_video(query: str, out_mp4: Path) -> bool:
    """Try Pixabay Videos API -> Coverr API. Return True if downloaded."""
    pixabay_key = os.getenv("PIXABAY_API_KEY", "").strip()
    coverr_key = os.getenv("COVERR_API_KEY", "").strip()
    bad_words = ("subscribe", "outro", "green screen", "chroma")

    if pixabay_key:
        try:
            url = f"https://pixabay.com/api/videos/?key={urllib.parse.quote(pixabay_key)}&q={urllib.parse.quote(query)}&per_page=8"
            req = urllib.request.Request(url, headers={"User-Agent": "lemo-opuscar-ffm/1.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            for hit in data.get("hits", []):
                tags = (hit.get("tags") or "").lower()
                if any(b in tags for b in bad_words):
                    continue
                vids = hit.get("videos") or {}
                mp4_url = (vids.get("large") or vids.get("medium") or vids.get("small") or {}).get("url")
                if mp4_url:
                    urllib.request.urlretrieve(mp4_url, out_mp4)
                    if out_mp4.exists() and out_mp4.stat().st_size > 80_000:
                        return True
        except Exception as exc:
            print(f"[stock] Pixabay fallback: {exc}", file=sys.stderr)

    if coverr_key:
        try:
            url = f"https://api.coverr.co/videos?query={urllib.parse.quote(query)}&page_size=6"
            req = urllib.request.Request(url, headers={"Authorization": f"Bearer {coverr_key}", "User-Agent": "lemo-opuscar-ffm/1.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            for hit in data.get("hits", []):
                mp4_url = (hit.get("urls") or {}).get("mp4")
                if mp4_url:
                    urllib.request.urlretrieve(mp4_url, out_mp4)
                    if out_mp4.exists() and out_mp4.stat().st_size > 80_000:
                        return True
        except Exception as exc:
            print(f"[stock] Coverr fallback: {exc}", file=sys.stderr)

    return False


def generate_gemini_tts(text: str, voice_name: str, style_prompt: str, out_wav: Path) -> bool:
    """Call Gemini TTS REST API (gemini-2.5-flash-preview-tts) and save raw PCM as WAV."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return False

    model = os.getenv("GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts").strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={urllib.parse.quote(api_key)}"
    prompt_text = f"{style_prompt.strip()}\n\nRead aloud in natural Bengali:\n{text}" if style_prompt else text
    payload = {
        "contents": [{"parts": [{"text": prompt_text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {"voiceName": voice_name}
                }
            },
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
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
    return out_wav.exists() and out_wav.stat().st_size > 2000


async def generate_edge_tts(text: str, voice: str, out_mp3: Path) -> None:
    import edge_tts  # type: ignore

    communicate = edge_tts.Communicate(text=text, voice=voice, rate="+2%", pitch="-1Hz")
    await communicate.save(str(out_mp3))


def make_silence_wav(path: Path, duration: float, sample_rate: int = 44100) -> None:
    n_samples = int(duration * sample_rate)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * n_samples)


def synthesize_audio_bed(scenes: list[dict], total: float, out_wav: Path, sample_rate: int = 44100) -> None:
    n = int(math.ceil(total * sample_rate))
    buf = [0.0] * n
    chords = [
        (220.0, 261.63, 329.63),
        (174.61, 220.0, 261.63),
        (196.0, 261.63, 329.63),
        (196.0, 246.94, 293.66),
    ]
    chord_len = 4.0
    for i in range(n):
        t = i / sample_rate
        ci = int(t // chord_len) % len(chords)
        local_t = t % chord_len
        env = min(1.0, local_t / 0.35) * min(1.0, (chord_len - local_t) / 0.35)
        freqs = chords[ci]
        val = (
            math.sin(2.0 * math.pi * freqs[0] * t) * 0.34
            + math.sin(2.0 * math.pi * freqs[1] * t) * 0.24
            + math.sin(2.0 * math.pi * freqs[2] * t) * 0.20
            + math.sin(2.0 * math.pi * (freqs[0] * 0.5) * t) * 0.22
        )
        pulse = 0.84 + 0.16 * math.sin(2.0 * math.pi * 2.03 * t)
        buf[i] += val * env * pulse * 0.13

    for sc in scenes:
        start_idx = int(sc["start"] * sample_rate)
        sfx = sc.get("sfx", "pop")
        if sfx == "whoosh":
            dur = 0.42
            length = int(dur * sample_rate)
            for j in range(length):
                idx = start_idx + j
                if idx >= n:
                    break
                p = j / length
                buf[idx] += math.sin(2.0 * math.pi * (140.0 + 420.0 * p) * (j / sample_rate)) * math.sin(math.pi * p) * 0.24
        elif sfx == "chime":
            dur = 0.55
            length = int(dur * sample_rate)
            for j in range(length):
                idx = start_idx + j
                if idx >= n:
                    break
                tt = j / sample_rate
                buf[idx] += (math.sin(2.0 * math.pi * 587.33 * tt) * 0.6 + math.sin(2.0 * math.pi * 880.0 * tt) * 0.4) * math.exp(-tt * 6.5) * 0.26
        else:
            dur = 0.16
            length = int(dur * sample_rate)
            for j in range(length):
                idx = start_idx + j
                if idx >= n:
                    break
                tt = j / sample_rate
                buf[idx] += math.sin(2.0 * math.pi * (540.0 - 260.0 * (j / length)) * tt) * math.exp(-tt * 22.0) * 0.28

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for sample in buf:
            frames.extend(struct.pack("<h", int(max(-0.98, min(0.98, sample)) * 32767)))
        wf.writeframes(bytes(frames))


def build_voice_track(scenes: list[dict], edge_voice: str, gemini_voice: str, voice_style: str, out_wav: Path, skip_tts: bool = False) -> float:
    vo_dir = WORK_DIR / "vo"
    vo_dir.mkdir(parents=True, exist_ok=True)
    cursor = 0.0
    parts: list[Path] = []
    warm_eq = "highpass=f=80,equalizer=f=3000:t=q:w=1.2:g=2.5"

    for i, sc in enumerate(scenes):
        part_wav = vo_dir / f"scene_{i:02d}.wav"
        min_dur = float(sc.get("min_duration", 5.5))
        if not skip_tts:
            produced = False
            if os.getenv("GEMINI_API_KEY", "").strip():
                raw_gem = vo_dir / f"scene_{i:02d}_gem.wav"
                try:
                    if generate_gemini_tts(sc["voiceover"], gemini_voice, voice_style, raw_gem):
                        vo_dur = ffprobe_duration(raw_gem)
                        target_dur = max(min_dur, vo_dur + 0.45)
                        run([
                            "ffmpeg", "-y", "-i", str(raw_gem),
                            "-af", f"{warm_eq},apad=whole_dur={target_dur:.3f}",
                            "-ar", "44100", "-ac", "1", str(part_wav),
                        ])
                        produced = True
                        print(f"[tts] Gemini TTS OK for {sc['id']} ({vo_dur:.2f}s)")
                except Exception as exc:
                    print(f"[tts] Gemini fallback for {sc['id']}: {exc}", file=sys.stderr)

            if not produced:
                raw_mp3 = vo_dir / f"scene_{i:02d}.mp3"
                try:
                    asyncio.run(generate_edge_tts(sc["voiceover"], edge_voice, raw_mp3))
                    vo_dur = ffprobe_duration(raw_mp3)
                    target_dur = max(min_dur, vo_dur + 0.45)
                    run([
                        "ffmpeg", "-y", "-i", str(raw_mp3),
                        "-af", f"{warm_eq},apad=whole_dur={target_dur:.3f}",
                        "-ar", "44100", "-ac", "1", str(part_wav),
                    ])
                    print(f"[tts] Edge TTS fallback OK for {sc['id']} ({vo_dur:.2f}s)")
                except Exception as exc:
                    print(f"[warn] TTS failed for {sc['id']}: {exc}; using silence", file=sys.stderr)
                    make_silence_wav(part_wav, min_dur)
                    target_dur = min_dur
        else:
            make_silence_wav(part_wav, min_dur)
            target_dur = min_dur

        sc["start"] = round(cursor, 3)
        sc["end"] = round(cursor + target_dur, 3)
        cursor += target_dur
        parts.append(part_wav)

    concat_list = vo_dir / "concat.txt"
    concat_list.write_text("\n".join(f"file '{p.as_posix()}'" for p in parts), encoding="utf-8")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(out_wav)])
    return round(cursor, 3)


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
            if frame_i % (fps * 4) == 0:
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
    parser = argparse.ArgumentParser(description="Lemo-Opuscar × FFM Video Render")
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
    theme = os.getenv("VIDEO_THEME", config.get("theme") or config.get("style") or "flat-space-explainer")
    edge_voice = os.getenv("EDGE_VOICE", config.get("edge_voice", "bn-BD-PradeepNeural"))
    gemini_voice = os.getenv("GEMINI_VOICE", config.get("gemini_voice", "Puck"))
    voice_style = config.get("voice_style", "Speak naturally like a warm, friendly Bangladeshi content creator with clear pauses and human tone.")
    use_stock = bool(config.get("use_stock_video", True))
    stock_query = config.get("stock_query", "europe travel aerial scenic")

    voice_wav = WORK_DIR / "voice.wav"
    bed_wav = WORK_DIR / "bed.wav"
    silent_mp4 = WORK_DIR / "silent.mp4"
    final_mp4 = OUT_DIR / "ai_mobile_5_tips.mp4"
    final_srt = OUT_DIR / "ai_mobile_5_tips.srt"

    if args.self_test:
        total = build_voice_track(scenes, edge_voice, gemini_voice, voice_style, voice_wav, skip_tts=True)
        synthesize_audio_bed(scenes, total, bed_wav)
        write_bengali_srt(scenes, final_srt)
        print(f"[self-test OK] theme={theme}, gemini_voice={gemini_voice}, total={total:.2f}s, voice={voice_wav.stat().st_size}B, bed={bed_wav.stat().st_size}B, srt={final_srt.stat().st_size}B")
        return

    stock_mp4: Path | None = None
    if use_stock and (os.getenv("PIXABAY_API_KEY") or os.getenv("COVERR_API_KEY")):
        candidate = WORK_DIR / "stock_bg.mp4"
        if fetch_stock_video(stock_query, candidate):
            stock_mp4 = candidate
            print(f"[stock] Using stock video background for '{stock_query}'")

    total = build_voice_track(scenes, edge_voice, gemini_voice, voice_style, voice_wav, skip_tts=args.skip_tts)
    timeline = {"theme": theme, "transparent": stock_mp4 is not None, "total": total, "scenes": scenes}
    (OUT_DIR / "timeline.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")
    write_bengali_srt(scenes, final_srt)

    synthesize_audio_bed(scenes, total, bed_wav)
    render_frames_to_video(timeline, width, height, fps, silent_mp4, stock_mp4)

    run([
        "ffmpeg", "-y", "-i", str(silent_mp4), "-i", str(voice_wav), "-i", str(bed_wav),
        "-filter_complex",
        "[1:a]volume=1.0[vo];[2:a]volume=0.80[bed];[vo][bed]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[aout]",
        "-map", "0:v", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
        str(final_mp4),
    ])
    shutil.rmtree(WORK_DIR, ignore_errors=True)
    print(f"[done] MP4={final_mp4} SRT={final_srt}")


if __name__ == "__main__":
    main()
