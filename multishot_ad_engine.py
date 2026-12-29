# -*- coding: utf-8 -*-
"""模式 C 三段式分镜头装配线。

无线充成片按开场留缝、磁吸贴平、吸附定格三段生成。
每一镜从上一镜末帧接着拍，避免正面已坐稳后硬切回悬空。
吸附声落在第二镜贴平时刻，再写入充电提示音和商务底噪。
"""

from __future__ import annotations

import asyncio
import base64
import json
import math
import os
import random
import shutil
import struct
import subprocess
import tempfile
import time
import wave
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable, List, Optional, Sequence

import requests
from PIL import Image


ROOT = Path(__file__).resolve().parent
DEFAULT_OUTPUT_DIR = ROOT / "output_industrial"
DEFAULT_ENDPOINT = "https://www.aicost.me/v1"
DEFAULT_MODEL_ID = "seedance-2.5"
FRAME_W = 720
FRAME_H = 1280
FPS = 24
AUDIO_RATE = 48000
TARGET_PEAK_DB = -16.0
PEAK_DB_MIN = -18.0
PEAK_DB_MAX = -14.0
SNAP_AT = 5.2
CHIME_AT = 5.7
SHOT2_SEAT_OFFSET = 1.7
FINAL_NAME = "final_commercial_ad.mp4"

SHOT1_PROMPT = (
    "Silent commercial product shot. Open on the front of the exact foldable charging stand from the reference image. "
    "Keep the full stand, hinge, base, and tabletop visible. By the end of this shot, the phone is held a few centimeters "
    "in front of the magnetic pad, not seated yet. Do not invent vents, holes, lights, or a different stand back. "
    "No hands, no extra text, no scene change. Do not crop down to a phone edge. Vertical 9:16."
)
SHOT2_PROMPT_FRONT = (
    "Silent commercial product shot. Continue the magnetic approach from the previous pose. "
    "Only the front reference is available, so keep the stand identical to that image. "
    "The phone starts a few centimeters in front of the pad and is pulled flush. After the seat, the phone stays attached. "
    "Do not invent a new stand back, no grille, no extra holes. The pad stays dark metal. No halo, no white ring, no glow. "
    "Keep the full stand readable. No hands. Vertical 9:16."
)
SHOT2_PROMPT_SIDE = (
    "Silent commercial product shot. Continue from the same side-gap pose: the phone is still a few centimeters in front "
    "of the magnetic pad. Use the side-gap reference for the opening pose and the front reference for product identity. "
    "The magnet pulls the phone straight in until the back seats flush. After the seat, the phone stays attached. "
    "Keep the stand back, hinge, base, and thickness identical to the reference. Do not add a grille, holes, or indicator lights. "
    "The pad stays dark metal. No halo, no white ring, no glow, no lightning icon. Keep the phone and the stand base in frame. "
    "No hands. Vertical 9:16."
)
SHOT3_PROMPT = (
    "Silent commercial product shot. The phone stays seated on the same charging stand for the entire shot. "
    "Do not show an empty stand. Keep the full stand and base readable; do not crop to a phone edge. "
    "Move slowly from the side back to a centered front hold. The lock screen stays the original 14:15 screen, "
    "with only a small charging mark on the phone screen. The charging pad stays dark metal. "
    "No halo, no white ring, no lightning icon. No hands. Vertical 9:16."
)
CONTINUITY_PREFIX = (
    "The first reference image is the last frame of the previous shot. "
    "Start from that exact pose and continue the same action. "
)


@dataclass
class ShotSpec:
    """单个高精度分镜。"""

    index: int
    name: str
    duration: float
    prompt: str
    reference_images: List[str] = field(default_factory=list)
    camera: str = ""
    start: float = 0.0
    end: float = 0.0
    continuity_image: str = ""
    base_prompt: str = ""

    @property
    def frame_count(self) -> int:
        return max(1, int(round(float(self.duration) * FPS)))


@dataclass
class TimelineAudioSpec:
    duration: float = 15.0
    snap_at: float = SNAP_AT
    chime_at: float = CHIME_AT
    snap_wav: str = ""
    chime_wav: str = ""
    bed_wav: str = ""
    mix_wav: str = ""


def _log(message: str) -> None:
    print(message, flush=True)


def detect_ffmpeg() -> str:
    """优先调用系统 ffmpeg；本机 PATH 没有时，回退到 imageio-ffmpeg 自带二进制。"""
    candidates = []
    system = shutil.which("ffmpeg")
    if system:
        candidates.append(system)
    try:
        import imageio_ffmpeg

        bundled = imageio_ffmpeg.get_ffmpeg_exe()
        if bundled:
            candidates.append(bundled)
    except Exception:
        pass
    fallback = (
        Path(os.environ.get("LOCALAPPDATA", ""))
        / "Programs"
        / "Python"
        / "Python312"
        / "Lib"
        / "site-packages"
        / "imageio_ffmpeg"
        / "binaries"
        / "ffmpeg-win-x86_64-v9.0.2.exe"
    )
    if fallback.is_file():
        candidates.append(str(fallback))

    seen = set()
    for candidate in candidates:
        path = str(candidate)
        if not path or path in seen:
            continue
        seen.add(path)
        try:
            probed = subprocess.run(
                [path, "-version"],
                capture_output=True,
                text=True,
                timeout=20,
            )
        except Exception:
            continue
        if probed.returncode == 0:
            source = "system" if system and path == system else "bundled"
            _log(f"[ffmpeg] 使用 {source} 二进制: {path}")
            return path
    raise RuntimeError("未找到可用的 ffmpeg。请安装 ffmpeg，或安装 imageio-ffmpeg。")


def _run_ffmpeg(ffmpeg: str, args: Sequence[str], timeout: int = 180) -> subprocess.CompletedProcess:
    cmd = [ffmpeg, "-hide_banner", "-y", *args]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(f"ffmpeg 失败: {detail[-1200:]}")
    return result


def _db_to_amp(db: float) -> float:
    return 10.0 ** (float(db) / 20.0)


def _amp_to_db(amp: float) -> float:
    if amp <= 1e-12:
        return -120.0
    return 20.0 * math.log10(amp)


def _write_wav(path: Path, samples: Sequence[float], rate: int = AUDIO_RATE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = bytearray()
    for sample in samples:
        clipped = max(-1.0, min(1.0, float(sample)))
        pcm.extend(struct.pack("<h", int(round(clipped * 32767.0))))
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(bytes(pcm))


def _read_wav(path: Path) -> tuple:
    with wave.open(str(path), "rb") as handle:
        channels = handle.getnchannels()
        width = handle.getsampwidth()
        rate = handle.getframerate()
        frames = handle.getnframes()
        raw = handle.readframes(frames)
    if width != 2:
        raise RuntimeError(f"只支持 16-bit wav: {path}")
    count = len(raw) // 2
    values = struct.unpack("<" + "h" * count, raw)
    if channels > 1:
        mono = []
        for index in range(0, len(values), channels):
            mono.append(sum(values[index:index + channels]) / float(channels) / 32768.0)
        return mono, rate
    return [value / 32768.0 for value in values], rate


def _peak_and_rms(samples: Sequence[float]) -> tuple:
    if not samples:
        return 0.0, 0.0, 0
    peak = 0.0
    peak_index = 0
    energy = 0.0
    for index, sample in enumerate(samples):
        mag = abs(sample)
        energy += sample * sample
        if mag > peak:
            peak = mag
            peak_index = index
    rms = math.sqrt(energy / len(samples))
    return peak, rms, peak_index


def synthesize_snap_wav(path: Path, rate: int = AUDIO_RATE) -> Path:
    """低沉机械咔哒：短促噪声冲击加低频回弹。"""
    duration = 0.16
    total = int(rate * duration)
    rng = random.Random(38)
    samples = []
    for index in range(total):
        t = index / float(rate)
        click = (rng.random() * 2.0 - 1.0) * math.exp(-t * 90.0)
        body = math.sin(2.0 * math.pi * 118.0 * t) * math.exp(-t * 28.0)
        knock = math.sin(2.0 * math.pi * 62.0 * t) * math.exp(-t * 18.0)
        samples.append(0.72 * click + 0.55 * body + 0.38 * knock)
    _write_wav(path, samples, rate)
    return path


def synthesize_chime_wav(path: Path, rate: int = AUDIO_RATE) -> Path:
    """清脆双频充电提示音。"""
    duration = 0.55
    total = int(rate * duration)
    samples = []
    for index in range(total):
        t = index / float(rate)
        env = math.exp(-t * 5.4)
        high = math.sin(2.0 * math.pi * 1318.5 * t)
        mid = math.sin(2.0 * math.pi * 987.8 * t)
        samples.append(env * (0.62 * high + 0.48 * mid))
    _write_wav(path, samples, rate)
    return path


def synthesize_bed_wav(path: Path, duration: float = 15.0, rate: int = AUDIO_RATE) -> Path:
    """低沉商务环境底噪。"""
    total = int(round(duration * rate))
    rng = random.Random(15)
    brown = 0.0
    samples = []
    for index in range(total):
        brown = 0.985 * brown + 0.015 * (rng.random() * 2.0 - 1.0)
        hum = 0.012 * math.sin(2.0 * math.pi * 46.0 * index / float(rate))
        samples.append(brown * 0.22 + hum)
    _write_wav(path, samples, rate)
    return path


def _run_coro(coro):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    result = {}

    def _worker():
        result["value"] = asyncio.run(coro)

    import threading

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()
    thread.join()
    return result.get("value")


def _windows_tts_wav(text: str, wav_path: Path) -> None:
    script = (
        "Add-Type -AssemblyName System.Speech; "
        "$speak = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$speak.Rate = -1; "
        "$voices = $speak.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo }; "
        "$english = $voices | Where-Object { $_.Culture.Name -like 'en*' } | Select-Object -First 1; "
        "if ($english) { $speak.SelectVoice($english.Name) }; "
        f"$speak.SetOutputToWaveFile('{str(wav_path).replace(chr(39), chr(39)+chr(39))}'); "
        "$speak.Speak([Console]::In.ReadToEnd()); "
        "$speak.Dispose();"
    )
    completed = subprocess.run(
        ["powershell", "-NoProfile", "-Command", script],
        input=text,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if completed.returncode != 0 or not wav_path.is_file() or wav_path.stat().st_size < 64:
        detail = (completed.stderr or completed.stdout or "Windows TTS failed").strip()
        raise RuntimeError(detail[-400:])


def synthesize_voiceover_wav(text: str, output_dir: Path, ffmpeg: str) -> Path:
    """把英文讲解合成 wav。优先 edge-tts，本机失败时回退 Windows 语音。"""
    spoken = " ".join((text or "").split())
    if not spoken:
        raise RuntimeError("产品讲解文案是空的")
    output_dir.mkdir(parents=True, exist_ok=True)
    mp3_path = output_dir / "voiceover.mp3"
    wav_path = output_dir / "voiceover.wav"
    edge_error = ""
    try:
        import edge_tts

        async def _save():
            communicate = edge_tts.Communicate(spoken, "en-US-GuyNeural")
            await communicate.save(str(mp3_path))

        _run_coro(_save())
        if not mp3_path.is_file() or mp3_path.stat().st_size < 64:
            raise RuntimeError("edge-tts 没有写出音频")
        _run_ffmpeg(
            ffmpeg,
            ["-i", str(mp3_path), "-ac", "1", "-ar", str(AUDIO_RATE), str(wav_path)],
        )
        _log(f"[voice] edge-tts 已合成讲解 -> {wav_path}")
        return wav_path
    except Exception as exc:
        edge_error = f"{type(exc).__name__}: {exc}"
        _log(f"[voice] edge-tts 不可用，改用本机语音: {edge_error}")

    raw_wav = output_dir / "voiceover_sapi.wav"
    _windows_tts_wav(spoken, raw_wav)
    _run_ffmpeg(
        ffmpeg,
        ["-i", str(raw_wav), "-ac", "1", "-ar", str(AUDIO_RATE), str(wav_path)],
    )
    _log(f"[voice] 本机语音已合成讲解 -> {wav_path}")
    return wav_path


def mix_voiceover_into_timeline(mix_wav: Path, voice_wav: Path, output_wav: Path, film_seconds: float) -> Path:
    """讲解从 0.45 秒进入。讲解期间压低底噪和提示音，最后仍把峰值锁在 -16 dB。"""
    bed, rate = _read_wav(mix_wav)
    voice, voice_rate = _read_wav(voice_wav)
    if voice_rate != rate:
        raise RuntimeError("讲解采样率与时间线不一致")
    total = int(round(film_seconds * rate))
    if len(bed) < total:
        bed = bed + [0.0] * (total - len(bed))
    start = int(round(0.45 * rate))
    max_voice = max(1, total - start - int(0.25 * rate))
    if len(voice) > max_voice:
        # 讲解略长时做均匀抽点，避免说到成片外面。
        step = len(voice) / float(max_voice)
        voice = [voice[min(len(voice) - 1, int(i * step))] for i in range(max_voice)]
    voice_peak, _rms, _idx = _peak_and_rms(voice)
    if voice_peak > 1e-9:
        voice = [sample * (_db_to_amp(-16.5) / voice_peak) for sample in voice]

    mixed = list(bed[:total])
    fade = max(1, int(0.08 * rate))
    voice_end = min(total, start + len(voice))
    for index in range(total):
        if start <= index < voice_end:
            edge = min(index - start, voice_end - 1 - index, fade)
            duck = 0.22 + 0.78 * (1.0 - edge / float(fade)) if edge < fade else 0.22
            mixed[index] *= duck
    for offset, sample in enumerate(voice):
        dest = start + offset
        if dest < total:
            mixed[dest] += sample

    peak, _rms, _idx = _peak_and_rms(mixed)
    if peak > 1e-9:
        scale = _db_to_amp(TARGET_PEAK_DB) / peak
        mixed = [sample * scale for sample in mixed]
    _write_wav(output_wav, mixed, rate)
    peak, rms, peak_index = _peak_and_rms(mixed)
    _log(
        "[voice] 讲解已压入时间线: "
        f"start=0.450s, voice={len(voice) / float(rate):.2f}s, "
        f"peak={_amp_to_db(peak):.2f} dB @ {peak_index / float(rate):.3f}s, rms={_amp_to_db(rms):.2f} dB"
    )
    return output_wav


def build_timeline_audio(output_dir: Path, spec: Optional[TimelineAudioSpec] = None) -> TimelineAudioSpec:
    """生成 snap.wav、chime.wav、底噪，并混合成时间线。峰值锁在 -16 dB。"""
    spec = spec or TimelineAudioSpec()
    output_dir.mkdir(parents=True, exist_ok=True)
    snap_path = Path(spec.snap_wav) if spec.snap_wav else output_dir / "snap.wav"
    chime_path = Path(spec.chime_wav) if spec.chime_wav else output_dir / "chime.wav"
    bed_path = Path(spec.bed_wav) if spec.bed_wav else output_dir / "room_bed.wav"
    mix_path = Path(spec.mix_wav) if spec.mix_wav else output_dir / "timeline_mix.wav"

    if not snap_path.is_file():
        synthesize_snap_wav(snap_path)
        _log(f"[audio] 未找到外部吸附声，已生成 {snap_path}")
    if not chime_path.is_file():
        synthesize_chime_wav(chime_path)
        _log(f"[audio] 未找到外部充电提示音，已生成 {chime_path}")
    if not bed_path.is_file():
        synthesize_bed_wav(bed_path, spec.duration)
        _log(f"[audio] 已生成商务底噪 {bed_path}")

    bed, rate = _read_wav(bed_path)
    snap, snap_rate = _read_wav(snap_path)
    chime, chime_rate = _read_wav(chime_path)
    if snap_rate != rate or chime_rate != rate:
        raise RuntimeError("音效采样率与底噪不一致")

    total = int(round(spec.duration * rate))
    mix = [0.0] * total
    for index in range(min(total, len(bed))):
        mix[index] = bed[index] * 0.35

    def _stamp(source: Sequence[float], at_seconds: float, gain: float) -> None:
        start = int(round(at_seconds * rate))
        for offset, sample in enumerate(source):
            dest = start + offset
            if 0 <= dest < total:
                mix[dest] += sample * gain

    _stamp(snap, spec.snap_at, 0.95)
    _stamp(chime, spec.chime_at, 0.72)

    peak, _rms, peak_index = _peak_and_rms(mix)
    target = _db_to_amp(TARGET_PEAK_DB)
    if peak > 1e-9:
        scale = target / peak
        mix = [sample * scale for sample in mix]
    _write_wav(mix_path, mix, rate)

    peak, rms, peak_index = _peak_and_rms(mix)
    _log(
        "[audio] 时间线对齐: "
        f"snap={spec.snap_at:.3f}s, chime={spec.chime_at:.3f}s, "
        f"peak={_amp_to_db(peak):.2f} dB @ {peak_index / float(rate):.3f}s, "
        f"rms={_amp_to_db(rms):.2f} dB"
    )
    spec.snap_wav = str(snap_path)
    spec.chime_wav = str(chime_path)
    spec.bed_wav = str(bed_path)
    spec.mix_wav = str(mix_path)
    return spec


def _cover_resize(image: Image.Image, width: int, height: int) -> Image.Image:
    src = image.convert("RGB")
    scale = max(width / float(src.width), height / float(src.height))
    resized = src.resize(
        (max(1, int(round(src.width * scale))), max(1, int(round(src.height * scale)))),
        Image.Resampling.LANCZOS,
    )
    left = max(0, (resized.width - width) // 2)
    top = max(0, (resized.height - height) // 2)
    return resized.crop((left, top, left + width, top + height))


def _zoom_crop(image: Image.Image, zoom: float, width: int, height: int) -> Image.Image:
    zoom = max(1.0, float(zoom))
    base = _cover_resize(image, width, height)
    if zoom <= 1.001:
        return base
    crop_w = max(1, int(round(width / zoom)))
    crop_h = max(1, int(round(height / zoom)))
    left = (width - crop_w) // 2
    top = (height - crop_h) // 2
    return base.crop((left, top, left + crop_w, top + crop_h)).resize((width, height), Image.Resampling.LANCZOS)


def _blend(a: Image.Image, b: Image.Image, alpha: float) -> Image.Image:
    alpha = max(0.0, min(1.0, float(alpha)))
    return Image.blend(a.convert("RGB"), b.convert("RGB"), alpha)


def normalize_charger_duration(duration: int) -> int:
    try:
        seconds = int(duration or 15)
    except (TypeError, ValueError):
        seconds = 15
    if seconds <= 15:
        return 15
    if seconds <= 30:
        return 30
    return 60


def charger_audio_marks(duration: int) -> tuple:
    """15 秒片在 5.2 秒贴平、5.7 秒提示充电。更长成片按同一比例后移。"""
    scale = normalize_charger_duration(duration) / 15.0
    snap_at = SNAP_AT * scale
    chime_at = CHIME_AT * scale
    return snap_at, chime_at


def default_charger_voiceover(product_name: str, duration: int, variant: str = "A") -> str:
    """按成片时长生成可朗读的英文产品讲解。客户页可以改这段文案。"""
    seconds = normalize_charger_duration(duration)
    name = (product_name or "").strip()
    if "/" in name:
        tail = name.split("/")[-1].strip()
        if tail:
            name = tail
    if not name:
        name = "foldable magnetic charging stand"
    variant = (variant or "A").upper()
    if seconds <= 15:
        lines = {
            "A": f"Meet the {name}. It holds your phone upright and charges it on the desk, with no cable in the way.",
            "B": f"Bring the phone to the {name}. The magnetic pad seats it flush, and wireless charging starts.",
            "C": f"The {name} folds flat for travel, then opens to hold and charge your phone.",
        }
    elif seconds <= 30:
        lines = {
            "A": (
                f"This is the {name}. Set your phone on the stand and it stays upright for calls, video, and charging. "
                "The magnetic pad holds the phone in place, so the desk stays clear of cables."
            ),
            "B": (
                f"Watch the {name} take the phone. A small gap closes, the magnetic pad seats the phone flush, "
                "and wireless charging begins without plugging in a cable."
            ),
            "C": (
                f"The {name} is built to fold. Close it for a bag, open it on the desk, "
                "and keep the phone held and charging in one compact stand."
            ),
        }
    else:
        lines = {
            "A": (
                f"This is the {name}, a foldable magnetic charging stand for the desk and for travel. "
                "The phone stays upright, the base stays planted, and charging starts without a loose cable. "
                "Use it for video calls, bedside charging, or a clean workstation."
            ),
            "B": (
                f"Here is how the {name} charges. The phone approaches the magnetic pad, the gap closes, "
                "and the phone seats flush. Wireless charging starts, and the pad itself stays dark metal. "
                "No cable hunt, and no extra dock beside the laptop."
            ),
            "C": (
                f"The {name} folds down when you pack, then opens into a stable stand. "
                "The hinge holds the angle, the base keeps the phone steady, and the magnetic pad keeps charging simple. "
                "One stand covers the desk, the trip, and the nightstand."
            ),
        }
    return lines.get(variant, lines["A"])


def charger_three_shot_timeline(
    primary_image_path: str,
    side_gap_image_path: Optional[str] = None,
    duration: int = 15,
    variant: str = "A",
) -> List[ShotSpec]:
    """无线充三分镜模板。15/30/60 秒按同一比例拉开。"""
    seconds = normalize_charger_duration(duration)
    scale = seconds / 15.0
    shot1 = 3.5 * scale
    shot2 = 4.5 * scale
    shot3 = seconds - shot1 - shot2
    primary = str(Path(primary_image_path).resolve())
    side = str(Path(side_gap_image_path).resolve()) if side_gap_image_path else ""
    shot2_refs = [side, primary] if side else [primary]
    shot2_prompt = SHOT2_PROMPT_SIDE if side else SHOT2_PROMPT_FRONT
    variant = (variant or "A").upper()
    shots = [
        ShotSpec(
            index=1,
            name="opening_hook",
            duration=shot1,
            start=0.0,
            end=shot1,
            camera="front open, phone still a few centimeters off the pad",
            reference_images=[primary],
            prompt=SHOT1_PROMPT,
            base_prompt=SHOT1_PROMPT,
        ),
        ShotSpec(
            index=2,
            name="magnetic_close",
            duration=shot2,
            start=shot1,
            end=shot1 + shot2,
            camera="continue approach, pull flush, phone stays attached",
            reference_images=shot2_refs,
            prompt=shot2_prompt,
            base_prompt=shot2_prompt,
        ),
        ShotSpec(
            index=3,
            name="structure_packshot",
            duration=shot3,
            start=shot1 + shot2,
            end=float(seconds),
            camera="phone stays seated, return to centered front hold",
            reference_images=[primary] + ([side] if side else []),
            prompt=SHOT3_PROMPT,
            base_prompt=SHOT3_PROMPT,
        ),
    ]
    _ = variant
    return shots


class FFmpegAssembler:
    """分镜拼接与商业音轨压入。"""

    def __init__(self, ffmpeg_path: Optional[str] = None):
        self.ffmpeg = ffmpeg_path or detect_ffmpeg()

    def normalize_silent_shot(self, source: Path, dest: Path, frame_count: int) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        vf = (
            f"scale={FRAME_W}:{FRAME_H}:force_original_aspect_ratio=increase,"
            f"crop={FRAME_W}:{FRAME_H},fps={FPS},setsar=1"
        )
        _run_ffmpeg(
            self.ffmpeg,
            [
                "-i", str(source),
                "-an",
                "-vf", vf,
                "-frames:v", str(frame_count),
                "-c:v", "libx264",
                "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
                str(dest),
            ],
        )
        return dest

    def concat_shots(self, shot_paths: Sequence[str], output_video: str) -> str:
        paths = [Path(item) for item in shot_paths]
        if not paths:
            raise RuntimeError("没有可拼接的分镜")
        for path in paths:
            if not path.is_file():
                raise RuntimeError(f"分镜文件不存在: {path}")
        output = Path(output_video)
        output.parent.mkdir(parents=True, exist_ok=True)
        if len(paths) == 1:
            shutil.copyfile(paths[0], output)
            return str(output)

        with tempfile.TemporaryDirectory(prefix="industrial_concat_") as tmp:
            list_path = Path(tmp) / "concat.txt"
            lines = []
            for path in paths:
                safe = path.resolve().as_posix().replace("'", r"'\''")
                lines.append(f"file '{safe}'")
            list_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            copy_cmd = [
                "-f", "concat", "-safe", "0", "-i", str(list_path),
                "-c", "copy", "-an", str(output),
            ]
            copied = subprocess.run(
                [self.ffmpeg, "-hide_banner", "-y", *copy_cmd],
                capture_output=True,
                text=True,
                timeout=180,
            )
            if copied.returncode != 0 or not output.is_file() or output.stat().st_size < 32:
                _run_ffmpeg(
                    self.ffmpeg,
                    [
                        "-f", "concat", "-safe", "0", "-i", str(list_path),
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an",
                        "-movflags", "+faststart", str(output),
                    ],
                )
        _log(f"[concat] {len(paths)} 个分镜已拼接 -> {output}")
        return str(output)

    def mux_audio_track(self, video_path: str, timeline_audio_spec: TimelineAudioSpec, final_output_path: str) -> str:
        video = Path(video_path)
        audio = Path(timeline_audio_spec.mix_wav)
        final = Path(final_output_path)
        if not video.is_file():
            raise RuntimeError(f"待压音视频不存在: {video}")
        if not audio.is_file():
            raise RuntimeError(f"时间线音轨不存在: {audio}")
        final.parent.mkdir(parents=True, exist_ok=True)
        _run_ffmpeg(
            self.ffmpeg,
            [
                "-i", str(video),
                "-i", str(audio),
                "-c:v", "copy",
                "-c:a", "aac",
                "-b:a", "192k",
                "-ar", str(AUDIO_RATE),
                "-ac", "1",
                "-shortest",
                "-movflags", "+faststart",
                str(final),
            ],
        )
        metrics = measure_media_audio(final, self.ffmpeg)
        _log(
            "[mux] 成片音轨: "
            f"peak={metrics['peak_db']:.2f} dB, rms={metrics['rms_db']:.2f} dB, "
            f"peak_at={metrics['peak_at']:.3f}s"
        )
        if not (PEAK_DB_MIN - 0.6 <= metrics["peak_db"] <= PEAK_DB_MAX + 0.6):
            _log("[mux] AAC 后峰值偏离广播区间，按测量结果回修增益")
            self._remux_with_gain(video, audio, final, metrics["peak_db"])
            metrics = measure_media_audio(final, self.ffmpeg)
            _log(
                "[mux] 回修后音轨: "
                f"peak={metrics['peak_db']:.2f} dB, rms={metrics['rms_db']:.2f} dB, "
                f"peak_at={metrics['peak_at']:.3f}s"
            )
        return str(final)

    def _remux_with_gain(self, video: Path, audio: Path, final: Path, current_peak_db: float) -> None:
        delta = TARGET_PEAK_DB - float(current_peak_db)
        _run_ffmpeg(
            self.ffmpeg,
            [
                "-i", str(video),
                "-i", str(audio),
                "-filter:a", f"volume={delta:.3f}dB",
                "-c:v", "copy",
                "-c:a", "aac",
                "-b:a", "192k",
                "-ar", str(AUDIO_RATE),
                "-ac", "1",
                "-shortest",
                "-movflags", "+faststart",
                str(final),
            ],
        )


def measure_media_audio(media_path: Path, ffmpeg: Optional[str] = None) -> dict:
    ffmpeg = ffmpeg or detect_ffmpeg()
    media_path = Path(media_path)
    with tempfile.TemporaryDirectory(prefix="industrial_probe_") as tmp:
        wav_path = Path(tmp) / "probe.wav"
        _run_ffmpeg(
            ffmpeg,
            ["-i", str(media_path), "-vn", "-ac", "1", "-ar", str(AUDIO_RATE), str(wav_path)],
        )
        samples, rate = _read_wav(wav_path)
    peak, rms, peak_index = _peak_and_rms(samples)
    duration = len(samples) / float(rate) if rate else 0.0
    return {
        "duration": duration,
        "peak_db": _amp_to_db(peak),
        "rms_db": _amp_to_db(rms),
        "peak_at": peak_index / float(rate) if rate else 0.0,
        "sample_rate": rate,
        "samples": len(samples),
    }


def probe_video_duration(video_path: Path, ffmpeg: Optional[str] = None) -> float:
    ffmpeg = ffmpeg or detect_ffmpeg()
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-i", str(video_path)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    text = (result.stderr or "") + (result.stdout or "")
    marker = "Duration: "
    start = text.find(marker)
    if start < 0:
        raise RuntimeError(f"无法读取时长: {video_path}")
    stamp = text[start + len(marker): start + len(marker) + 11]
    hours, minutes, seconds = stamp.split(":")
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def extract_video_frame(video_path: Path, dest: Path, at_seconds: float, ffmpeg: Optional[str] = None) -> Path:
    """先打开视频再定位，避免输入前 -ss 抽到错误画面。"""
    ffmpeg = ffmpeg or detect_ffmpeg()
    video_path = Path(video_path)
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    seek = max(0.0, float(at_seconds))
    _run_ffmpeg(
        ffmpeg,
        [
            "-i", str(video_path),
            "-ss", f"{seek:.3f}",
            "-frames:v", "1",
            str(dest),
        ],
    )
    if not dest.is_file() or dest.stat().st_size < 32:
        raise RuntimeError(f"抽帧失败: {video_path} @ {seek:.3f}s")
    return dest


def extract_last_frame(video_path: Path, dest: Path, ffmpeg: Optional[str] = None) -> Path:
    ffmpeg = ffmpeg or detect_ffmpeg()
    duration = probe_video_duration(video_path, ffmpeg)
    seek = max(0.0, duration - (1.0 / float(FPS)))
    return extract_video_frame(video_path, dest, seek, ffmpeg)


def _encode_frames(ffmpeg: str, frame_dir: Path, frame_count: int, output_path: Path) -> None:
    _run_ffmpeg(
        ffmpeg,
        [
            "-framerate", str(FPS),
            "-i", str(frame_dir / "frame_%04d.jpg"),
            "-frames:v", str(frame_count),
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-an",
            "-movflags", "+faststart",
            str(output_path),
        ],
    )


def _simulate_shot(shot: ShotSpec, output_path: Path, ffmpeg: str) -> Path:
    """本地模拟分镜。第二镜从上一镜末帧起步，贴平落在本镜 1.7 秒。"""
    refs = [Path(item) for item in shot.reference_images if item and Path(item).is_file()]
    continuity = Path(shot.continuity_image) if shot.continuity_image else None
    if continuity is not None and not continuity.is_file():
        continuity = None
    if not refs and continuity is None:
        raise RuntimeError(f"Shot {shot.index} 缺少参考图")
    identity_path = refs[-1] if refs else continuity
    identity = Image.open(identity_path)
    if continuity is not None:
        start_image = Image.open(continuity)
    elif shot.index == 2 and len(refs) > 1:
        start_image = Image.open(refs[0])
    else:
        start_image = identity
    frame_count = shot.frame_count
    with tempfile.TemporaryDirectory(prefix=f"multishot_shot_{shot.index}_") as tmp:
        frame_dir = Path(tmp)
        for index in range(frame_count):
            progress = index / float(max(1, frame_count - 1))
            if shot.index == 1:
                frame = _zoom_crop(identity, 1.0 + 0.06 * progress, FRAME_W, FRAME_H)
            elif shot.index == 2:
                # 15 秒片的第二镜从 3.5 秒开始，贴平落在本镜 1.7 秒，也就是成片 5.2 秒。
                seat_offset = SHOT2_SEAT_OFFSET * (float(shot.duration) / 4.5)
                seat_frame = int(round(seat_offset * FPS))
                start_frame = _cover_resize(start_image, FRAME_W, FRAME_H)
                end_frame = _cover_resize(identity, FRAME_W, FRAME_H)
                if index <= max(1, seat_frame - 2):
                    frame = start_frame
                elif index >= seat_frame:
                    frame = end_frame
                else:
                    alpha = (index - (seat_frame - 2)) / 2.0
                    frame = _blend(start_frame, end_frame, alpha)
            else:
                start_frame = _cover_resize(start_image, FRAME_W, FRAME_H)
                hold_frame = _zoom_crop(identity, 1.02, FRAME_W, FRAME_H)
                if index == 0:
                    frame = start_frame
                elif progress < 0.55:
                    frame = _blend(start_frame, hold_frame, progress / 0.55)
                else:
                    frame = hold_frame
            frame.save(frame_dir / f"frame_{index:04d}.jpg", quality=90)
        _encode_frames(ffmpeg, frame_dir, frame_count, output_path)
    _log(f"[sim] Shot {shot.index} {shot.name} {shot.duration:.1f}s -> {output_path}")
    return output_path


def _image_data_url(path: Path) -> str:
    raw = path.read_bytes()
    suffix = path.suffix.lower()
    mime = "image/png" if suffix == ".png" else "image/jpeg"
    if suffix in {".jpg", ".jpeg", ".png", ".webp"} and len(raw) <= 1_200_000:
        if suffix == ".webp":
            mime = "image/webp"
        encoded = base64.b64encode(raw).decode("ascii")
        return f"data:{mime};base64,{encoded}"
    image = Image.open(path).convert("RGB")
    image.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
    from io import BytesIO

    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=88, optimize=True)
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


def _normalize_endpoint(endpoint: str) -> str:
    base = (endpoint or DEFAULT_ENDPOINT).strip().rstrip("/")
    for suffix in ("/videos/generations", "/video/generations", "/videos", "/models"):
        if base.endswith(suffix):
            base = base[: -len(suffix)].rstrip("/")
    if not base.endswith("/v1"):
        base = f"{base}/v1"
    return base


def _extract_task_id(payload) -> str:
    if isinstance(payload, dict):
        for key in ("task_id", "id", "job_id", "generation_id"):
            value = payload.get(key)
            if value:
                return str(value)
    return ""


def _extract_video_url(payload) -> str:
    stack = [payload]
    while stack:
        current = stack.pop()
        if isinstance(current, dict):
            for key, value in current.items():
                if str(key).lower() in {"video_url", "url", "output_url", "download_url", "result_url", "mp4_url"} and isinstance(value, str) and value.startswith("http"):
                    return value
                stack.append(value)
        elif isinstance(current, list):
            stack.extend(current)
    return ""


def _download_video(url: str, headers: dict) -> bytes:
    response = requests.get(url, headers=headers, timeout=120)
    response.raise_for_status()
    return response.content


def render_shot_via_api(
    shot: ShotSpec,
    api_key: str,
    output_path: Path,
    endpoint: str = DEFAULT_ENDPOINT,
    model_id: str = DEFAULT_MODEL_ID,
) -> Path:
    """提交单个静音分镜，并下载原始视频。"""
    base = _normalize_endpoint(endpoint)
    headers = {
        "Authorization": f"Bearer {api_key.strip()}",
        "Content-Type": "application/json",
    }
    images = [_image_data_url(Path(item)) for item in shot.reference_images if item and Path(item).is_file()]
    if not images:
        raise RuntimeError(f"Shot {shot.index} 没有可用参考图")
    seconds = max(1, int(math.ceil(float(shot.duration) - 1e-6)))
    payload = {
        "model": model_id,
        "prompt": shot.prompt,
        "seconds": seconds,
        "aspect_ratio": "9:16",
        "resolution": "720p",
        "images": images,
    }
    _log(f"[api] Shot {shot.index} 提交 {model_id}, seconds={seconds}, refs={len(images)}")
    response = requests.post(f"{base}/videos", headers=headers, json=payload, timeout=60)
    if response.status_code >= 400:
        raise RuntimeError(f"Shot {shot.index} 提交失败 HTTP {response.status_code}: {response.text[:500]}")
    content_type = (response.headers.get("Content-Type") or "").lower()
    if "video/" in content_type or "octet-stream" in content_type:
        output_path.write_bytes(response.content)
        return output_path
    data = response.json()
    video_url = _extract_video_url(data)
    task_id = _extract_task_id(data)
    if video_url and not task_id:
        output_path.write_bytes(_download_video(video_url, headers))
        return output_path
    if not task_id:
        raise RuntimeError(f"Shot {shot.index} 未返回 task id: {str(data)[:400]}")

    deadline = time.time() + 900
    status = ""
    while time.time() < deadline:
        poll = requests.get(f"{base}/videos/{task_id}", headers=headers, timeout=20)
        if poll.status_code >= 400:
            raise RuntimeError(f"Shot {shot.index} 查询失败 HTTP {poll.status_code}")
        body = poll.json()
        status = str(body.get("status") or body.get("state") or "").strip().lower()
        video_url = _extract_video_url(body)
        if status in {"failed", "error", "canceled", "cancelled", "failure"}:
            raise RuntimeError(f"Shot {shot.index} 远端失败: {status}")
        if status in {"succeeded", "completed", "success"} or video_url:
            if video_url:
                output_path.write_bytes(_download_video(video_url, headers))
            else:
                content = requests.get(f"{base}/videos/{task_id}/content", headers=headers, timeout=180)
                content.raise_for_status()
                output_path.write_bytes(content.content)
            _log(f"[api] Shot {shot.index} 完成 -> {output_path}")
            return output_path
        time.sleep(3.0)
    raise RuntimeError(f"Shot {shot.index} 轮询超时, last status={status or 'unknown'}")


def apply_shot_continuity(shot: ShotSpec, previous_frame: Path) -> None:
    """把上一镜末帧放到参考图首位，并要求本镜从同一姿态接着拍。"""
    previous = str(Path(previous_frame).resolve())
    shot.continuity_image = previous
    refs = [previous]
    for item in shot.reference_images:
        if item and item not in refs:
            refs.append(item)
    shot.reference_images = refs
    prompt = shot.base_prompt or shot.prompt
    if shot.index == 2:
        prompt = prompt.replace(
            "Only the front reference is available, so keep the stand identical to that image. ",
            "The previous frame sets the opening pose. Keep the stand identical to the front reference. ",
        )
    if not prompt.startswith(CONTINUITY_PREFIX):
        prompt = CONTINUITY_PREFIX + prompt
    shot.prompt = prompt


def _render_all_shots(
    shots: Sequence[ShotSpec],
    output_dir: Path,
    ffmpeg: str,
    api_key: Optional[str],
    simulate: bool,
    endpoint: str,
    model_id: str,
) -> List[Path]:
    """按顺序生成分镜。后一镜必须等前一镜末帧出来后再提交。"""
    assembler = FFmpegAssembler(ffmpeg)
    silent_paths = []
    previous_frame = None
    for shot in shots:
        if previous_frame is not None:
            apply_shot_continuity(shot, previous_frame)
            _log(f"[continuity] Shot {shot.index} 承接 {previous_frame.name}")
        raw_path = output_dir / f"shot_{shot.index:02d}_raw.mp4"
        silent_path = output_dir / f"shot_{shot.index:02d}_silent.mp4"
        if simulate:
            _simulate_shot(shot, raw_path, ffmpeg)
        else:
            render_shot_via_api(shot, api_key or "", raw_path, endpoint=endpoint, model_id=model_id)
        assembler.normalize_silent_shot(raw_path, silent_path, shot.frame_count)
        end_frame = output_dir / f"shot_{shot.index:02d}_end.jpg"
        extract_last_frame(silent_path, end_frame, ffmpeg)
        previous_frame = end_frame
        silent_paths.append(silent_path)
        _log(
            f"[shot] Shot {shot.index} {shot.name} 就绪, {shot.frame_count} 帧, "
            f"参考图 {len(shot.reference_images)} 张, 末帧 {end_frame.name}"
        )
    return silent_paths


def run_industrial_charging_station_pipeline(
    primary_image_path,
    side_gap_image_path=None,
    api_key=None,
    output_dir="./output_industrial",
    simulate: Optional[bool] = None,
    endpoint: str = DEFAULT_ENDPOINT,
    model_id: str = DEFAULT_MODEL_ID,
    duration: int = 15,
    variant: str = "A",
    voiceover_text: str = "",
    product_name: str = "",
) -> str:
    """模式 C 一键调用桥接：三分镜装配，输出 final_commercial_ad.mp4。"""
    primary = Path(primary_image_path)
    if not primary.is_file():
        raise RuntimeError(f"正面参考图不存在: {primary}")
    side = Path(side_gap_image_path) if side_gap_image_path else None
    if side is not None and not side.is_file():
        raise RuntimeError(f"侧面间隙参考图不存在: {side}")

    out_dir = Path(output_dir)
    if not out_dir.is_absolute():
        out_dir = (Path.cwd() / out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    key = (api_key or "").strip()
    if simulate is None:
        simulate = not bool(key)
    if not simulate and not key:
        raise RuntimeError("真实渲染需要 API Key")

    ffmpeg = detect_ffmpeg()
    duration = normalize_charger_duration(duration)
    variant = (variant or "A").upper()
    snap_at, chime_at = charger_audio_marks(duration)
    shots = charger_three_shot_timeline(
        str(primary),
        str(side) if side else None,
        duration=duration,
        variant=variant,
    )
    _log(f"[pipeline] 无线充 {duration} 秒三分镜装配线启动，变体 {variant}")
    _log(f"[pipeline] 模式: {'本地模拟' if simulate else '接口渲染'}")
    _log(f"[pipeline] 正面图: {primary}")
    _log(f"[pipeline] 侧面间隙图: {side if side else '未提供，Shot 2 回退到正面图'}")
    _log(f"[pipeline] 吸附声 {snap_at:.3f}s，充电提示音 {chime_at:.3f}s")
    for shot in shots:
        _log(
            f"[shot-plan] Shot {shot.index} {shot.name} "
            f"{shot.start:.1f}-{shot.end:.1f}s | {shot.camera} | refs={len(shot.reference_images)}"
        )
        _log(f"[shot-prompt] Shot {shot.index}: {shot.base_prompt or shot.prompt}")

    silent_paths = _render_all_shots(
        shots,
        out_dir,
        ffmpeg,
        key,
        simulate,
        endpoint,
        model_id,
    )
    assembler = FFmpegAssembler(ffmpeg)
    concat_path = out_dir / "assembled_silent.mp4"
    assembler.concat_shots([str(path) for path in silent_paths], str(concat_path))

    audio_spec = build_timeline_audio(
        out_dir,
        TimelineAudioSpec(duration=float(duration), snap_at=snap_at, chime_at=chime_at),
    )
    spoken = (voiceover_text or "").strip()
    if spoken:
        voice_wav = synthesize_voiceover_wav(spoken, out_dir, ffmpeg)
        voiced_mix = out_dir / "timeline_voice_mix.wav"
        mix_voiceover_into_timeline(Path(audio_spec.mix_wav), voice_wav, voiced_mix, float(duration))
        audio_spec.mix_wav = str(voiced_mix)
        _log(f"[voice] 变体 {variant} 讲解: {spoken}")
    final_path = out_dir / FINAL_NAME
    assembler.mux_audio_track(str(concat_path), audio_spec, str(final_path))

    video_duration = probe_video_duration(final_path, ffmpeg)
    audio_metrics = measure_media_audio(final_path, ffmpeg)
    report = {
        "final_path": str(final_path.resolve()),
        "simulate": simulate,
        "duration": duration,
        "variant": variant,
        "voiceover": spoken,
        "product_name": product_name,
        "shots": [asdict(shot) for shot in shots],
        "snap_at": snap_at,
        "chime_at": chime_at,
        "video_duration": video_duration,
        "audio": audio_metrics,
        "ffmpeg": ffmpeg,
    }
    report_path = out_dir / "assembly_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    _log(f"[pipeline] 成片时长 {video_duration:.3f}s")
    _log(f"[pipeline] 最终成片: {final_path.resolve()}")
    return str(final_path.resolve())


def run_multishot_ad_pipeline(
    primary_image_path,
    side_gap_image_path=None,
    api_key=None,
    output_dir="./output_multishot",
    simulate: Optional[bool] = None,
    endpoint: str = DEFAULT_ENDPOINT,
    model_id: str = DEFAULT_MODEL_ID,
    duration: int = 15,
    variant: str = "A",
    voiceover_text: str = "",
    product_name: str = "",
) -> str:
    """模式 C 三段式装配线入口。"""
    return run_industrial_charging_station_pipeline(
        primary_image_path,
        side_gap_image_path=side_gap_image_path,
        api_key=api_key,
        output_dir=output_dir,
        simulate=simulate,
        endpoint=endpoint,
        model_id=model_id,
        duration=duration,
        variant=variant,
        voiceover_text=voiceover_text,
        product_name=product_name,
    )


def run_mode_c_industrial_charger_pipeline(
    primary_image_path,
    side_gap_image_path=None,
    api_key=None,
    output_dir="./output_industrial",
    duration: int = 15,
    variant: str = "A",
    voiceover_text: str = "",
    product_name: str = "",
) -> str:
    """给模式 C 后台调用的别名，客户页不展示分镜 Prompt。"""
    return run_industrial_charging_station_pipeline(
        primary_image_path,
        side_gap_image_path=side_gap_image_path,
        api_key=api_key,
        output_dir=output_dir,
        duration=duration,
        variant=variant,
        voiceover_text=voiceover_text,
        product_name=product_name,
    )
