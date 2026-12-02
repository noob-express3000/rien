#!/usr/bin/env python3
"""Turn the raw ElevenLabs MP3s in frontend/sound-src/ into the shipped files in frontend/public/sound/.

For every name in SOURCES this writes <name>.ogg (Opus, 96 kbps, 48 kHz) and <name>.mp3 (128 kbps). Effects (fx-*) are mono and
beds (bed-*) are stereo. See docs/SOUND_BRIEF.md for the targets.

  effects: leading silence trimmed to under 10 ms, cut to the brief's maximum length with a 30 ms fade-out,
           peak at -6 dBFS (and no louder than -18 LUFS where that can be measured)
  beds:    -24 LUFS, peak at most -6 dBFS, and a loop that restarts without a step: the last second is crossfaded
           (equal power) into the first, so output = x[c:L-c] + crossfade(x[L-c:L], x[0:c]).

ffmpeg is looked for on PATH, then in the imageio_ffmpeg package, then in the FFMPEG environment variable.
Usage: python scripts/build_sound.py [--check]   (--check only measures the files already in frontend/public/sound/)
"""
from __future__ import annotations

import array
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "sound-src"
OUT = ROOT / "frontend" / "public" / "sound"

# name -> (filename prefix of the raw file in SRC, maximum length in seconds; None for beds)
SOURCES: dict[str, tuple[str, float | None]] = {
    "fx-tick": ("A_single_dry_mechani_", 0.06),
    "fx-reply": ("A_soft,_low_electron_", 0.30),
    "fx-flag": ("A_rubber_stamp_press_", 0.25),
    "fx-exit": ("An_old_CRT_televisio_", 1.2),
    "fx-reveal": ("A_cold,_clinical_cin_", 2.0),
    "fx-page": ("A_single_heavy_elect_", 0.12),
    "fx-click": ("A_tiny,_soft_plastic_", 0.05),
    "fx-menu": ("A_very_short_burst_o_", 0.25),
    "fx-ask": ("Two_soft,_low_synthe_", 0.30),
    "fx-error": ("A_short_crackle_of_e_", 0.40),
    "fx-unlock": ("A_small_metal_latch__", 0.50),
    "fx-right": ("A_single_soft,_risin_", 0.25),
    "fx-wrong": ("A_single_soft,_dull__", 0.25),
    "fx-logo": ("A_4-second_sound_eff_", 4.0),  # boot.ts's new logo flash, before the boot text: static resolving into a tone
    "bed-boot": ("Old_CRT_television_w_#4", None),  # the #1 take (15 s) is not used
    "bed-chat": ("Dark_ambient_synth_p_", None),
    "bed-chat-deep": ("Same_warm_low_synth__", None),
    "bed-reveal": ("Cold,_empty_evidence_", None),
    "bed-study": ("Quiet_late-night_stu_", None),
    "bed-analyse": ("Reading_Between_Ticks_", None),  # real music with a beat (Eleven Music), unlike the other beds
}
FADE_OUT = 0.03
FX_PEAK_DB, FX_LUFS_MAX = -6.0, -18.0
BED_PEAK_DB, BED_LUFS = -6.0, -24.0
LOOP_XFADE = 1.0


def find_ffmpeg() -> str:
    if shutil.which("ffmpeg"):
        return "ffmpeg"
    try:
        import imageio_ffmpeg  # type: ignore
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    if os.environ.get("FFMPEG"):
        return os.environ["FFMPEG"]
    sys.exit("ffmpeg not found: put it on PATH, install imageio-ffmpeg, or set FFMPEG=/path/to/ffmpeg")


FF = ""


def run(*args: str) -> str:
    p = subprocess.run([FF, "-hide_banner", "-y", *args], capture_output=True, text=True)
    if p.returncode:
        sys.exit(f"ffmpeg failed: {' '.join(args)}\n{p.stderr[-800:]}")
    return p.stderr


def measure(path: Path) -> tuple[float, float]:
    """(peak dBFS, integrated LUFS; -inf when too short to measure)"""
    err = run("-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-")
    summary = err[err.rfind("Summary:"):]
    lufs = re.search(r"I:\s+(-?[\d.]+|-inf) LUFS", summary)
    peak = re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", summary)
    return (float(peak.group(1)) if peak else -math.inf, float(lufs.group(1)) if lufs else -math.inf)


def seconds(path: Path) -> float:
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()


def pick(prefix: str) -> Path:
    hits = sorted(SRC.glob(prefix + "*.mp3"))
    if len(hits) != 1:
        sys.exit(f"expected one raw file for {prefix!r} in {SRC}, found {len(hits)}")
    return hits[0]


def encode(wav: Path, name: str, channels: int, gain_db: float) -> None:
    for ext, codec in (("ogg", ["-c:a", "libopus", "-b:a", "96k", "-vbr", "on"]), ("mp3", ["-c:a", "libmp3lame", "-b:a", "128k"])):
        run("-i", str(wav), "-af", f"volume={gain_db:.2f}dB", "-ar", "48000", "-ac", str(channels), *codec, str(OUT / f"{name}.{ext}"))


def build_fx(name: str, raw: Path, max_len: float, tmp: Path) -> str:
    wav = tmp / f"{name}.wav"
    # drop leading silence (below -42 dB), cap the length, fade the end, mono
    run("-i", str(raw), "-ar", "48000", "-ac", "1", "-af",
        "silenceremove=start_periods=1:start_threshold=-42dB:start_silence=0.005,"
        f"atrim=end={max_len},asetpts=PTS-STARTPTS", str(wav))
    n = seconds(wav)
    fixed = tmp / f"{name}-f.wav"
    run("-i", str(wav), "-af", f"afade=t=out:st={max(0.0, n - FADE_OUT):.4f}:d={min(FADE_OUT, n):.4f}", str(fixed))
    peak, lufs = measure(fixed)
    gain = FX_PEAK_DB - peak
    if lufs > -math.inf and lufs + gain > FX_LUFS_MAX:
        gain = FX_LUFS_MAX - lufs
    encode(fixed, name, 1, gain)
    return f"{n:.3f}s"


def build_bed(name: str, raw: Path, tmp: Path) -> str:
    wav = tmp / f"{name}.wav"
    run("-i", str(raw), "-ar", "48000", "-ac", "2", str(wav))
    n, c = seconds(wav), LOOP_XFADE
    looped = tmp / f"{name}-l.wav"
    run("-i", str(wav), "-filter_complex",
        f"[0:a]asplit=3[a][b][d];[a]atrim=start={c}:end={n - c:.5f},asetpts=PTS-STARTPTS[mid];"
        f"[b]atrim=start={n - c:.5f},asetpts=PTS-STARTPTS[tail];[d]atrim=end={c},asetpts=PTS-STARTPTS[head];"
        "[tail][head]acrossfade=d=%s:c1=qsin:c2=qsin[x];[mid][x]concat=n=2:v=0:a=1" % c, str(looped))
    peak, lufs = measure(looped)
    gain = min(BED_LUFS - lufs, BED_PEAK_DB - peak)
    encode(looped, name, 2, gain)
    return f"{seconds(looped):.2f}s"


def pcm(path: Path, channels: int) -> array.array:
    with tempfile.TemporaryDirectory() as d:
        w = Path(d) / "x.wav"
        run("-i", str(path), "-ar", "48000", "-ac", str(channels), "-c:a", "pcm_s16le", str(w))
        with wave.open(str(w)) as f:
            a = array.array("h")
            a.frombytes(f.readframes(f.getnframes()))
    return a


def check() -> None:
    print(f"{'file':20} {'dur':>7} {'peak':>7} {'LUFS':>7}  note")
    for name, (_, max_len) in SOURCES.items():
        for ext in ("ogg", "mp3"):
            p = OUT / f"{name}.{ext}"
            if not p.exists():
                print(f"{p.name:20} MISSING")
                continue
            ch = 1 if name.startswith("fx-") else 2
            a = pcm(p, ch)
            n = len(a) // ch
            peak, lufs = measure(p)
            note = ""
            if name.startswith("fx-"):
                lead = next((i for i, v in enumerate(a) if abs(v) > 330), n)  # about -40 dBFS
                note = f"lead silence {lead / 48:.1f} ms (max length {max_len}s)"
            else:
                # a loop restarts at the first sample: compare the step across the seam with the loudest ordinary step
                steps = [abs(a[(i + 1) * ch] - a[i * ch]) for i in range(0, n - 1, 7)]
                seam = abs(a[0] - a[(n - 1) * ch])
                note = f"seam step {seam} vs largest step {max(steps)}"
            print(f"{p.name:20} {n / 48000:7.3f} {peak:7.1f} {lufs:7.1f}  {note}")


def main() -> None:
    global FF
    FF = find_ffmpeg()
    if "--check" in sys.argv:
        check()
        return
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        for name, (prefix, max_len) in SOURCES.items():
            raw = pick(prefix)
            length = build_fx(name, raw, max_len, tmp) if max_len else build_bed(name, raw, tmp)
            print(f"{name}: {length}")
    check()


if __name__ == "__main__":
    main()
