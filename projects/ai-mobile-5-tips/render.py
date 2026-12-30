#!/usr/bin/env python3
"""
Deterministic flat-space-explainer video renderer for lemo-opuscar.

Pipeline:
1. Load script.json (Bengali 5 smart AI tips).
2. Generate per-scene TTS voiceover (edge-tts bn-BD-PradeepNeural by default)
   and measure exact audio durations with ffprobe.
3. Synthesize ambient space-explainer BGM + UI transition SFX (whoosh/pop/chime)
   in pure Python (no external audio links).
4. Write verified Bengali SRT captions directly from script.json (prevents Whisper
   mis-detecting Bengali as Arabic).
5. Capture deterministic 30 fps frames with headless Chromium (Playwright) and
   pipe straight into ffmpeg, mixing voiceover + BGM + SFX into final MP4.
"""

import argparse
import asyncio
import json
import math
import os
import shutil
import struct
import subprocess
import sys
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


async def generate_edge_tts(text: str, voice: str, out_mp3: Path) -> None:
    import edge_tts  # type: ignore

    communicate = edge_tts.Communicate(text=text, voice=voice, rate="+5%", pitch="+1Hz")
    await communicate.save(str(out_mp3))


def make_silence_wav(path: Path, duration: float, sample_rate: int = 44100) -> None:
    n_samples = int(duration * sample_rate)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * n_samples)


def synthesize_audio_bed(scenes: list[dict], total: float, out_wav: Path, sample_rate: int = 44100) -> None:
    """Create soft ambient space chord pad + beat-synced UI SFX in pure Python."""
    n = int(math.ceil(total * sample_rate))
    buf = [0.0] * n

    # Soft ambient chord progression (Am - F - C - G)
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
        env = min(1.0, local_t / 0.4) * min(1.0, (chord_len - local_t) / 0.4)
        freqs = chords[ci]
        val = (
            math.sin(2.0 * math.pi * freqs[0] * t) * 0.35
            + math.sin(2.0 * math.pi * freqs[1] * t) * 0.25
            + math.sin(2.0 * math.pi * freqs[2] * t) * 0.20
            + math.sin(2.0 * math.pi * (freqs[0] * 0.5) * t) * 0.20
        )
        # Subtle pulse
        pulse = 0.85 + 0.15 * math.sin(2.0 * math.pi * 2.0 * t)
        buf[i] += val * env * pulse * 0.13

    # Scene-start SFX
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
                freq = 140.0 + 420.0 * p
                amp = math.sin(math.pi * p) * 0.24
                buf[idx] += math.sin(2.0 * math.pi * freq * (j / sample_rate)) * amp
        elif sfx == "chime":
            dur = 0.55
            length = int(dur * sample_rate)
            for j in range(length):
                idx = start_idx + j
                if idx >= n:
                    break
                tt = j / sample_rate
                env = math.exp(-tt * 6.5) * 0.26
                buf[idx] += (
                    math.sin(2.0 * math.pi * 587.33 * tt) * 0.6
                    + math.sin(2.0 * math.pi * 880.0 * tt) * 0.4
                ) * env
        else:  # pop
            dur = 0.16
            length = int(dur * sample_rate)
            for j in range(length):
                idx = start_idx + j
                if idx >= n:
                    break
                tt = j / sample_rate
                p = j / length
                freq = 540.0 - 260.0 * p
                env = math.exp(-tt * 22.0) * 0.28
                buf[idx] += math.sin(2.0 * math.pi * freq * tt) * env

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for sample in buf:
            clamped = max(-0.98, min(0.98, sample))
            frames.extend(struct.pack("<h", int(clamped * 32767)))
        wf.writeframes(bytes(frames))


def build_voice_track(scenes: list[dict], voice: str, out_wav: Path, skip_tts: bool = False) -> float:
    vo_dir = WORK_DIR / "vo"
    vo_dir.mkdir(parents=True, exist_ok=True)
    concat_list = vo_dir / "concat.txt"
    cursor = 0.0
    parts: list[Path] = []

    for i, sc in enumerate(scenes):
        part_wav = vo_dir / f"scene_{i:02d}.wav"
        min_dur = float(sc.get("min_duration", 5.5))

        if not skip_tts:
            raw_mp3 = vo_dir / f"scene_{i:02d}.mp3"
            try:
                asyncio.run(generate_edge_tts(sc["voiceover"], voice, raw_mp3))
                vo_dur = ffprobe_duration(raw_mp3)
                target_dur = max(min_dur, vo_dur + 0.45)
                run([
                    "ffmpeg", "-y", "-i", str(raw_mp3),
                    "-af", f"apad=whole_dur={target_dur:.3f}",
                    "-ar", "44100", "-ac", "1",
                    str(part_wav),
                ])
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

    concat_list.write_text("\n".join(f"file '{p.as_posix()}'" for p in parts), encoding="utf-8")
    run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0",
        "-i", str(concat_list),
        "-c", "copy", str(out_wav),
    ])
    return round(cursor, 3)


def render_video_frames(timeline: dict, width: int, height: int, fps: int, silent_mp4: Path, preview_only: bool = False) -> None:
    from playwright.sync_api import sync_playwright  # type: ignore

    total = timeline["total"]
    total_frames = int(math.ceil(total * fps))
    ffmpeg_proc = None

    if not preview_only:
        ffmpeg_proc = subprocess.Popen([
            "ffmpeg", "-y",
            "-f", "image2pipe", "-vcodec", "mjpeg",
            "-framerate", str(fps),
            "-i", "-",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            str(silent_mp4),
        ], stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": width, "height": height})
        page.goto(HTML_PATH.as_uri(), wait_until="networkidle")
        page.evaluate("tl => { window.__TIMELINE = tl; window.__TOTAL_DURATION = tl.total; window.__setTime(0); }", timeline)
        page.wait_for_timeout(300)

        if preview_only:
            OUT_DIR.mkdir(parents=True, exist_ok=True)
            for idx, ts in enumerate([0.8, total * 0.45, max(0.5, total - 1.5)]):
                page.evaluate(f"window.__setTime({ts:.4f})")
                page.screenshot(path=str(OUT_DIR / f"preview_{idx + 1}.png"))
        else:
            assert ffmpeg_proc is not None and ffmpeg_proc.stdin is not None
            for frame_i in range(total_frames):
                t = frame_i / fps
                page.evaluate(f"window.__setTime({t:.5f})")
                jpg = page.screenshot(type="jpeg", quality=92)
                ffmpeg_proc.stdin.write(jpg)
                if frame_i % (fps * 3) == 0:
                    print(f"[render] {frame_i}/{total_frames} frames ({t:.1f}s / {total:.1f}s)")
            ffmpeg_proc.stdin.close()
            ffmpeg_proc.wait()
            if ffmpeg_proc.returncode != 0:
                err = ffmpeg_proc.stderr.read().decode(errors="ignore") if ffmpeg_proc.stderr else ""
                raise RuntimeError(f"ffmpeg failed:\n{err}")

        browser.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Render flat-space-explainer AI 5 Tips video")
    parser.add_argument("--skip-tts", action="store_true", help="Skip edge-tts and use silent timing")
    parser.add_argument("--preview-only", action="store_true", help="Render 3 preview PNGs only")
    parser.add_argument("--self-test", action="store_true", help="Verify audio synth and SRT without browser")
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    WORK_DIR.mkdir(parents=True, exist_ok=True)

    config = json.loads(SCRIPT_PATH.read_text(encoding="utf-8"))
    scenes = config["scenes"]
    width = int(config.get("width", 1080))
    height = int(config.get("height", 1920))
    fps = int(config.get("fps", 30))
    voice = os.getenv("EDGE_VOICE", config.get("edge_voice", "bn-BD-PradeepNeural"))

    voice_wav = WORK_DIR / "voice.wav"
    bed_wav = WORK_DIR / "bed.wav"
    silent_mp4 = WORK_DIR / "silent.mp4"
    final_mp4 = OUT_DIR / "ai_mobile_5_tips.mp4"
    final_srt = OUT_DIR / "ai_mobile_5_tips.srt"

    if args.self_test:
        total = build_voice_track(scenes, voice, voice_wav, skip_tts=True)
        synthesize_audio_bed(scenes, total, bed_wav)
        write_bengali_srt(scenes, final_srt)
        print(f"[self-test OK] total={total:.2f}s, voice={voice_wav.stat().st_size}B, bed={bed_wav.stat().st_size}B, srt={final_srt.stat().st_size}B")
        return

    total = build_voice_track(scenes, voice, voice_wav, skip_tts=args.skip_tts)
    timeline = {"total": total, "scenes": scenes}
    (OUT_DIR / "timeline.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")
    write_bengali_srt(scenes, final_srt)

    if args.preview_only:
        render_video_frames(timeline, width, height, fps, silent_mp4, preview_only=True)
        print(f"[preview ready] {OUT_DIR}")
        return

    print(f"[audio] Synthesizing ambient BGM + SFX for {total:.2f}s...")
    synthesize_audio_bed(scenes, total, bed_wav)

    print(f"[video] Rendering {width}x{height} @ {fps}fps...")
    render_video_frames(timeline, width, height, fps, silent_mp4, preview_only=False)

    print("[mux] Mixing voiceover + BGM/SFX...")
    run([
        "ffmpeg", "-y",
        "-i", str(silent_mp4),
        "-i", str(voice_wav),
        "-i", str(bed_wav),
        "-filter_complex",
        "[1:a]volume=1.0[vo];[2:a]volume=0.85[bed];[vo][bed]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[aout]",
        "-map", "0:v", "-map", "[aout]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        str(final_mp4),
    ])

    shutil.rmtree(WORK_DIR, ignore_errors=True)
    print(f"[done] MP4: {final_mp4}")
    print(f"[done] SRT: {final_srt}")


if __name__ == "__main__":
    main()
