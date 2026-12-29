# -*- coding: utf-8 -*-
"""模式 C 单镜头 15 秒连续成片引擎。

任意商品只提交一次视频生成，使用一张参考图。
产品全程留在原场景中，不再拆成多段再拼接。
音轨只保留很轻的书房空气声和英文讲解。无线充在 1.5 秒写入充电提示音。峰值由讲解锁在 -16 dB。开场和片尾底噪必须低于 -48 dB，避免再把电流声抬成背景噪音。
"""

from __future__ import annotations

import base64
import json
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Optional

import requests
from PIL import Image

from multishot_ad_engine import (
    AUDIO_RATE,
    PEAK_DB_MAX,
    TARGET_PEAK_DB,
    detect_ffmpeg,
    measure_media_audio,
    mix_voiceover_into_timeline,
    probe_video_duration,
    synthesize_bed_wav,
    synthesize_chime_wav,
    synthesize_voiceover_wav,
    BED_PEAK_MAX_DB,
    CHIME_PEAK_DB,
    HERO_CHIME_AT,
    _amp_to_db,
    _db_to_amp,
    _peak_and_rms,
    _read_wav,
    _run_ffmpeg,
    _write_wav,
)


QUIET_ROOM_RMS_MAX_DB = -48.0
ROOT = Path(__file__).resolve().parent
DEFAULT_ENDPOINT = "https://www.aicost.me/v1"
DEFAULT_MODEL_ID = "seedance-2.5"
FRAME_W = 720
FRAME_H = 1280
FPS = 24
FILM_SECONDS = 15.0
ALLOWED_SECONDS = (10, 15, 30)
FINAL_NAME = "final_commercial_ad.mp4"
PROMPT_CHAR_MIN = 480
PROMPT_CHAR_MAX = 1200
TARGET_TOTAL_BITRATE_MIN = 11_000_000
TARGET_TOTAL_BITRATE_MAX = 12_500_000
HQ_VIDEO_ARGS = [
    "-c:v", "libx264",
    "-preset", "slow",
    "-b:v", "11500k",
    "-minrate", "11200k",
    "-maxrate", "11800k",
    "-bufsize", "23M",
    "-pix_fmt", "yuv420p",
]
VOICE_WORD_RANGES = {
    10: (15, 18),
    15: (22, 26),
    30: (45, 50),
}

MODE_C_CATEGORY_EN = {
    "3C数码": "consumer electronics",
    "美妆护肤": "beauty and skincare",
    "居家生活": "home and living",
    "户外车载": "outdoor and car",
    "3C数码 (Consumer Tech)": "consumer electronics",
    "美妆个护 (Beauty)": "beauty and skincare",
    "智能家居 (Smart Home)": "home and living",
    "户外车载 (Outdoor & Car)": "outdoor and car",
    "时尚穿戴 (Fashion)": "fashion and wearables",
}


def _log(message: str) -> None:
    print(message, flush=True)


def _english_product_name(product_name: str) -> str:
    raw = (product_name or "").strip()
    if "/" in raw:
        tail = raw.split("/")[-1].strip()
        if tail:
            raw = tail
    cleaned = "".join(ch if (ch.isascii() and (ch.isalnum() or ch in " -&")) else " " for ch in raw)
    cleaned = " ".join(cleaned.split()).strip(" -")
    return cleaned or "featured product"


def _clean_selling_points(selling_points: str) -> str:
    raw = " ".join((selling_points or "").split())
    if not raw:
        return ""
    ascii_only = "".join(ch if (ch.isascii() and (ch.isalnum() or ch in " ,.-")) else " " for ch in raw)
    ascii_only = " ".join(ascii_only.split()).strip(" ,.-")
    lowered = ascii_only.lower()
    for token in ("gap", "snap", "floating", "avoid the following"):
        lowered = lowered.replace(token, " ")
    cleaned = " ".join(lowered.split())
    words = cleaned.split()
    return " ".join(words[:12])


def _category_en(category: str) -> str:
    label = (category or "").strip()
    if label in MODE_C_CATEGORY_EN:
        return MODE_C_CATEGORY_EN[label]
    ascii_only = "".join(ch if (ch.isascii() and (ch.isalnum() or ch in " -&")) else " " for ch in label)
    ascii_only = " ".join(ascii_only.split())
    return ascii_only or "consumer product"


def normalize_mode_c_duration(duration: int) -> int:
    """只接受 10 / 15 / 30 秒。其它时长一律回到默认 15 秒。"""
    try:
        value = int(duration or 15)
    except (TypeError, ValueError):
        value = 15
    if value in ALLOWED_SECONDS:
        return value
    return 15


def build_mode_c_generic_prompt(
    product_name: str,
    category: str = "",
    selling_points: str = "",
    duration: int = 15,
) -> str:
    """通用单镜头中景微弧环绕提示词。客户页不展示这段文本。"""
    seconds = normalize_mode_c_duration(duration)
    name = " ".join(_english_product_name(product_name).split()[:8])
    cat = _category_en(category)
    selling = _clean_selling_points(selling_points)
    selling_clause = f" Show this benefit without changing the product: {selling}." if selling else ""
    if seconds == 10:
        pace = "Short luxury hook. Keep the move small and finish on a centered hold."
    elif seconds == 30:
        pace = "Hold the same continuous scene for the full 30 seconds. Keep the move slow and steady, with no scene change."
    else:
        pace = "Keep the flagship commercial pace and finish on a centered hero hold."
    prompt = (
        "Silent commercial product film, vertical 9:16, one continuous shot. "
        f"Use this reference photo as the exact {name}. Category: {cat}. "
        "Keep the same product, materials, and scene from the photo. "
        f"From 0s to {seconds}s the product stays firmly placed. It never leaves its place and never rises into mid-air. "
        "Medium commercial packshot: the complete product occupies 65% to 75% of frame height, fully inside the frame, with ample headroom. Never crop any edge. "
        "Gentle arc camera motion from the front to a subtle three-quarter view of build and silhouette, then ease back to a centered hero hold. "
        f"{pace} "
        "Keep steady distance. No extreme macro crop. No camera zooming too close. "
        "Keep visible metal, glass, matte plastic, or ceramic, with natural commercial soft light and real reflections."
        f"{selling_clause} "
        "Do not add people or hands absent from the photo. No text artifacts."
    )
    if len(prompt) > PROMPT_CHAR_MAX and selling_clause:
        prompt = prompt.replace(selling_clause, "")
    return prompt


CHARGER_PROMPT_15S = (
    "Silent commercial product film, vertical 9:16, one continuous shot. "
    "Shot on 35mm cinema lens, natural commercial softbox lighting. "
    "Use this reference photo as the exact phone, charging stand, desk, laptop and bookshelf. "
    "The phone stays firmly seated upright for the full 15 seconds. "
    "0-3s: hold the opening front packshot, lock screen readable: 14:15, THURSDAY, December 23, laptop clock 14:16. "
    "3-8s: camera trucks slowly to the right with cinematic parallax motion, background slides left relative to the phone, showing the phone side thickness in a three-quarter front view. "
    "8-12s: hold that slight three-quarter front view, complete stand and base stay fully inside the frame with ample headroom. "
    "12-15s: ease back smoothly to the opening packshot, laptop clock 14:16 visible again. "
    "Keep the lock screen facing camera and readable throughout. "
    "Strictly: Do not stay frozen on the still photo. Do not only push in. Do not zoom in too close to crop the base. "
    "Do not turn to the back of the phone. Do not invent a magnetic ring, charging halo, or extra screen graphic. "
    "No hands. No grey screen."
)


def is_mode_c_charger_product(product_name: str = "", category: str = "", image_path: str = "") -> bool:
    blob = f"{product_name} {category} {image_path}".lower()
    tokens = (
        "mode_c_demo_charger",
        "无线充",
        "charging station",
        "charging stand",
        "wireless charg",
        "magnetic charg",
        "magsafe",
        "3-in-1 charg",
        "3 in 1 charg",
    )
    return any(token in blob for token in tokens)


def build_mode_c_charger_prompt(duration: int = 15) -> str:
    """无线充时序平移视差定型稿。15 秒使用复盘第八节原文。"""
    seconds = normalize_mode_c_duration(duration)
    if seconds == 15:
        return CHARGER_PROMPT_15S
    hold_end = max(2, int(round(seconds * 0.20)))
    truck_end = max(hold_end + 2, int(round(seconds * 0.53)))
    side_end = max(truck_end + 2, int(round(seconds * 0.80)))
    prompt = CHARGER_PROMPT_15S.replace("for the full 15 seconds", f"for the full {seconds} seconds")
    prompt = prompt.replace("0-3s:", f"0-{hold_end}s:")
    prompt = prompt.replace("3-8s:", f"{hold_end}-{truck_end}s:")
    prompt = prompt.replace("8-12s:", f"{truck_end}-{side_end}s:")
    prompt = prompt.replace("12-15s:", f"{side_end}-{seconds}s:")
    return prompt


def compile_hero_prompt(
    product_name: str = "",
    category: str = "",
    selling_points: str = "",
    duration: int = 15,
    image_path: str = "",
) -> str:
    """无线充走正面常亮定型稿，其它商品仍走通用模具。"""
    if is_mode_c_charger_product(product_name, category, image_path):
        return build_mode_c_charger_prompt(duration)
    return build_mode_c_generic_prompt(product_name, category, selling_points, duration)


def prompt_report(prompt: Optional[str] = None) -> dict:
    text = prompt if prompt is not None else compile_hero_prompt()
    lowered = text.lower()
    banned = [token for token in ("gap", "snap", "floating", "avoid the following") if token in lowered]
    return {
        "prompt": text,
        "chars": len(text),
        "words": len(text.split()),
        "banned_hits": banned,
        "within_range": PROMPT_CHAR_MIN <= len(text) <= PROMPT_CHAR_MAX and not banned,
    }


def build_mode_c_voiceover(
    product_name: str,
    category: str = "",
    selling_points: str = "",
    variant: str = "A",
    duration: int = 15,
) -> str:
    """按品名和时长档位生成美式电商旁白。"""
    del category
    seconds = normalize_mode_c_duration(duration)
    word_min, word_max = VOICE_WORD_RANGES[seconds]
    name = _english_product_name(product_name)
    selling = _clean_selling_points(selling_points)
    variant = (variant or "A").upper()
    closers = {
        "A": "Designed for effortless everyday elegance with premium build quality and a calm refined finish.",
        "B": "Built for quiet daily use, with premium materials and a clean confident silhouette.",
        "C": "Made to feel considered in the hand, with premium build quality and lasting everyday ease.",
    }
    short_closers = {
        "A": "Premium build quality, calm refined finish.",
        "B": "Premium materials, clean confident silhouette.",
        "C": "Premium build quality, lasting everyday ease.",
    }

    def _fit(product: str) -> str:
        lead = f"Meet the {product}."
        detail = f" It brings {selling}." if selling else ""
        script = f"{lead}{detail} {closers.get(variant, closers['A'])}".strip()
        if len(script.split()) > word_max:
            script = f"{lead}{detail} {short_closers.get(variant, short_closers['A'])}".strip()
        if len(script.split()) > word_max and selling:
            script = f"{lead} It brings {selling}.".strip()
        if len(script.split()) > word_max:
            script = f"{lead} {short_closers.get(variant, short_closers['A'])}".strip()
        return script

    script = _fit(name)
    if len(script.split()) > word_max:
        script = _fit(" ".join(name.split()[:4]) or "product")
    if seconds == 30:
        script = (
            f"{script} The second half stays calm, premium, and easy to read. "
            "The commercial tone remains confident through the final hold."
        )
    words = script.split()
    pads = [
        "Shop the look today.",
        "See it up close.",
        "Feel the difference.",
        "Keep it in daily rotation.",
        "The silhouette stays clean and refined.",
    ]
    pad_index = 0
    while len(words) < word_min and pad_index < len(pads):
        candidate = f"{script} {pads[pad_index]}"
        if len(candidate.split()) > word_max:
            break
        script = candidate
        words = script.split()
        pad_index += 1
    while len(script.split()) > word_max and "." in script[:-1]:
        script = script[: script.rstrip(".").rfind(".") + 1].strip()
    if len(script.split()) > word_max:
        script = " ".join(script.split()[:word_max]).rstrip(".,") + "."
    return script


def default_charger_voiceover(product_name: str, duration: int = 15, variant: str = "A") -> str:
    """兼容旧入口。讲解改按通用品名和时长档位生成。"""
    return build_mode_c_voiceover(product_name, variant=variant, duration=duration)


def normalize_charger_duration(duration: int) -> int:
    return normalize_mode_c_duration(duration)


def _normalize_endpoint(endpoint: str) -> str:
    base = (endpoint or DEFAULT_ENDPOINT).strip().rstrip("/")
    for suffix in ("/videos/generations", "/video/generations", "/videos", "/models"):
        if base.endswith(suffix):
            base = base[: -len(suffix)].rstrip("/")
    if not base.endswith("/v1"):
        base = f"{base}/v1"
    return base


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


def render_hero_via_api(
    image_path: Path,
    prompt: str,
    api_key: str,
    output_path: Path,
    endpoint: str = DEFAULT_ENDPOINT,
    model_id: str = DEFAULT_MODEL_ID,
    seconds: int = 15,
) -> dict:
    """单次提交图生视频，并下载完整成片。"""
    seconds = normalize_mode_c_duration(seconds)
    base = _normalize_endpoint(endpoint)
    headers = {
        "Authorization": f"Bearer {api_key.strip()}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model_id,
        "prompt": prompt,
        "seconds": seconds,
        "aspect_ratio": "9:16",
        "resolution": "720p",
        "images": [_image_data_url(image_path)],
    }
    _log(f"[api] 单次提交 {model_id}, seconds={seconds}, refs=1")
    response = requests.post(f"{base}/videos", headers=headers, json=payload, timeout=60)
    if response.status_code >= 400:
        raise RuntimeError(f"视频提交失败 HTTP {response.status_code}: {response.text[:500]}")
    content_type = (response.headers.get("Content-Type") or "").lower()
    if "video/" in content_type or "octet-stream" in content_type:
        output_path.write_bytes(response.content)
        return {"api_calls": 1, "task_id": "", "model": model_id}

    data = response.json()
    video_url = _extract_video_url(data)
    task_id = _extract_task_id(data)
    if video_url and not task_id:
        output_path.write_bytes(_download_video(video_url, headers))
        return {"api_calls": 1, "task_id": "", "model": model_id}
    if not task_id:
        raise RuntimeError(f"未返回 task id: {str(data)[:400]}")

    deadline = time.time() + 900
    status = ""
    while time.time() < deadline:
        poll = requests.get(f"{base}/videos/{task_id}", headers=headers, timeout=20)
        if poll.status_code >= 400:
            raise RuntimeError(f"视频查询失败 HTTP {poll.status_code}")
        body = poll.json()
        status = str(body.get("status") or body.get("state") or "").strip().lower()
        video_url = _extract_video_url(body)
        if status in {"failed", "error", "canceled", "cancelled", "failure"}:
            raise RuntimeError(f"远端失败: {status}")
        if status in {"succeeded", "completed", "success"} or video_url:
            if video_url:
                output_path.write_bytes(_download_video(video_url, headers))
            else:
                content = requests.get(f"{base}/videos/{task_id}/content", headers=headers, timeout=180)
                content.raise_for_status()
                output_path.write_bytes(content.content)
            _log(f"[api] 单次生成完成 task={task_id} -> {output_path}")
            return {"api_calls": 1, "task_id": task_id, "model": model_id}
        _log(f"[api] 等待成片 status={status or 'unknown'}")
        time.sleep(3.0)
    raise RuntimeError(f"轮询超时, last status={status or 'unknown'}")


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


def _simulate_continuous_clip(image_path: Path, output_path: Path, ffmpeg: str, film_seconds: float = FILM_SECONDS) -> Path:
    """无密钥时的本地连续样片。整段只做缓慢推近，不切镜。"""
    identity = _cover_resize(Image.open(image_path), FRAME_W, FRAME_H)
    frame_count = int(round(film_seconds * FPS))
    with tempfile.TemporaryDirectory(prefix="hero_sim_") as tmp:
        frame_dir = Path(tmp)
        for index in range(frame_count):
            progress = index / float(max(1, frame_count - 1))
            zoom = 1.0 + 0.08 * progress
            crop_w = max(1, int(round(FRAME_W / zoom)))
            crop_h = max(1, int(round(FRAME_H / zoom)))
            left = (FRAME_W - crop_w) // 2
            top = (FRAME_H - crop_h) // 2
            frame = identity.crop((left, top, left + crop_w, top + crop_h)).resize(
                (FRAME_W, FRAME_H), Image.Resampling.LANCZOS
            )
            frame.save(frame_dir / f"frame_{index:04d}.jpg", quality=90)
        _run_ffmpeg(
            ffmpeg,
            [
                "-framerate", str(FPS),
                "-i", str(frame_dir / "frame_%04d.jpg"),
                "-frames:v", str(frame_count),
                *HQ_VIDEO_ARGS,
                "-an",
                "-movflags", "+faststart",
                str(output_path),
            ],
        )
    _log(f"[sim] 单镜头连续样片 {film_seconds:.1f}s -> {output_path}")
    return output_path


def probe_video_info(source: Path, ffmpeg: str) -> dict:
    """读取接口原片的编码、尺寸、帧率和视频码率。"""
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-i", str(source)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    text = (result.stderr or "") + (result.stdout or "")
    duration = probe_video_duration(source, ffmpeg)
    video_line = ""
    for line in text.splitlines():
        if "Video:" in line:
            video_line = line
            break
    codec = ""
    pix_fmt = ""
    width = 0
    height = 0
    fps = 0.0
    bitrate_kbps = 0.0
    if video_line:
        codec_match = re.search(r"Video:\s*([A-Za-z0-9_]+)", video_line)
        pix_match = re.search(r"\b(yuv[a-z0-9]+)", video_line)
        size_match = re.search(r"(\d{2,5})x(\d{2,5})", video_line)
        fps_match = re.search(r"(\d+(?:\.\d+)?)\s*fps", video_line)
        rate_match = re.search(r"(\d+(?:\.\d+)?)\s*kb/s", video_line)
        codec = codec_match.group(1).lower() if codec_match else ""
        pix_fmt = pix_match.group(1).lower() if pix_match else ""
        if size_match:
            width = int(size_match.group(1))
            height = int(size_match.group(2))
        if fps_match:
            fps = float(fps_match.group(1))
        if rate_match:
            bitrate_kbps = float(rate_match.group(1))
    return {
        "duration": duration,
        "codec": codec,
        "pix_fmt": pix_fmt,
        "width": width,
        "height": height,
        "fps": fps,
        "video_bitrate_kbps": bitrate_kbps,
    }


def _source_can_copy(info: dict, film_seconds: float) -> bool:
    """原片已经是交付规格，并且视频码率足以保住 11 Mbps 以上时，直接拷贝。"""
    return (
        info.get("codec") == "h264"
        and info.get("pix_fmt") == "yuv420p"
        and int(info.get("width") or 0) == FRAME_W
        and int(info.get("height") or 0) == FRAME_H
        and abs(float(info.get("fps") or 0.0) - float(FPS)) <= 0.05
        and abs(float(info.get("duration") or 0.0) - float(film_seconds)) <= 0.04
        and float(info.get("video_bitrate_kbps") or 0.0) >= 11000.0
    )


def normalize_single_video(source: Path, dest: Path, ffmpeg: str, film_seconds: float = FILM_SECONDS) -> Path:
    """规范到 720x1280。能保留接口原片时直接 copy，必须重编码时用高码率参数。"""
    dest.parent.mkdir(parents=True, exist_ok=True)
    info = probe_video_info(source, ffmpeg)
    if _source_can_copy(info, film_seconds):
        _run_ffmpeg(
            ffmpeg,
            [
                "-i", str(source),
                "-an",
                "-c:v", "copy",
                "-movflags", "+faststart",
                str(dest),
            ],
        )
        _log(
            "[normalize] 原片已符合交付规格，视频流直接 copy: "
            f"{info['video_bitrate_kbps']:.0f} kb/s -> {dest}"
        )
        return dest

    vf = (
        f"scale={FRAME_W}:{FRAME_H}:force_original_aspect_ratio=increase,"
        f"crop={FRAME_W}:{FRAME_H},fps={FPS},setsar=1"
    )
    _run_ffmpeg(
        ffmpeg,
        [
            "-i", str(source),
            "-an",
            "-vf", vf,
            "-t", f"{film_seconds:.3f}",
            *HQ_VIDEO_ARGS,
            "-movflags", "+faststart",
            str(dest),
        ],
    )
    _log(
        "[normalize] 原片需要重编码，已按 11.5M / slow 输出: "
        f"source={info['width']}x{info['height']} {info['video_bitrate_kbps']:.0f} kb/s -> {dest}"
    )
    return dest


def build_room_voice_mix(
    output_dir: Path,
    voiceover_text: str,
    ffmpeg: str,
    film_seconds: float = FILM_SECONDS,
    chime_at: Optional[float] = None,
) -> Path:
    """安静底噪加讲解。无线充在指定时刻写入 -26 dB 充电提示音。不把底噪抬到 -16 dB。"""
    bed_path = output_dir / "room_bed.wav"
    mix_path = output_dir / "timeline_mix.wav"
    synthesize_bed_wav(bed_path, film_seconds)
    bed, rate = _read_wav(bed_path)
    total = int(round(film_seconds * rate))
    mix = [0.0] * total
    for index in range(min(total, len(bed))):
        mix[index] = bed[index]
    bed_peak, bed_rms, _bed_idx = _peak_and_rms(mix)
    if _amp_to_db(bed_peak) > -48.0:
        raise RuntimeError(f"底噪峰值没有降到 -48 dB 以下: {_amp_to_db(bed_peak):.2f}")
    _write_wav(mix_path, mix, rate)
    _log(
        "[audio] 安静底噪: "
        f"peak={_amp_to_db(bed_peak):.2f} dB, rms={_amp_to_db(bed_rms):.2f} dB"
    )

    spoken = (voiceover_text or "").strip()
    voiced_path = mix_path
    if spoken:
        voice_wav = synthesize_voiceover_wav(spoken, output_dir, ffmpeg)
        voiced_path = output_dir / "timeline_voice_mix.wav"
        mix_voiceover_into_timeline(mix_path, voice_wav, voiced_path, film_seconds)
        _log(f"[voice] 讲解: {spoken}")

    if chime_at is None:
        return voiced_path

    timeline, rate = _read_wav(voiced_path)
    if len(timeline) < total:
        timeline = timeline + [0.0] * (total - len(timeline))
    chime_path = output_dir / "chime.wav"
    synthesize_chime_wav(chime_path, rate)
    chime, chime_rate = _read_wav(chime_path)
    if chime_rate != rate:
        raise RuntimeError("充电提示音采样率与时间线不一致")
    start = int(round(float(chime_at) * rate))
    for offset, sample in enumerate(chime):
        dest = start + offset
        if 0 <= dest < total:
            timeline[dest] += sample
    peak, rms, peak_index = _peak_and_rms(timeline)
    if spoken and peak > _db_to_amp(TARGET_PEAK_DB):
        scale = _db_to_amp(TARGET_PEAK_DB) / peak
        timeline = [sample * scale for sample in timeline]
        peak, rms, peak_index = _peak_and_rms(timeline)
    final_mix = output_dir / "timeline_chime_mix.wav"
    _write_wav(final_mix, timeline[:total], rate)
    _log(
        "[audio] 充电提示音已写入: "
        f"chime={float(chime_at):.3f}s, chime_peak={CHIME_PEAK_DB:.1f} dB, "
        f"peak={_amp_to_db(peak):.2f} dB @ {peak_index / float(rate):.3f}s, rms={_amp_to_db(rms):.2f} dB"
    )
    return final_mix


def _window_rms_db(samples, rate: int, start: float, end: float) -> float:
    left = max(0, int(round(start * rate)))
    right = min(len(samples), int(round(end * rate)))
    window = samples[left:right]
    if not window:
        return -120.0
    energy = sum(sample * sample for sample in window) / float(len(window))
    return _amp_to_db(energy ** 0.5)


def assert_quiet_room_tone(audio_path: Path, film_seconds: float) -> dict:
    """开场和片尾只能是很轻的空气声。大声底噪不能进入成片。"""
    samples, rate = _read_wav(audio_path)
    opening = _window_rms_db(samples, rate, 0.0, 0.40)
    tail = _window_rms_db(samples, rate, max(0.0, float(film_seconds) - 1.2), float(film_seconds))
    metrics = {"opening_rms_db": opening, "tail_rms_db": tail}
    if opening > QUIET_ROOM_RMS_MAX_DB or tail > QUIET_ROOM_RMS_MAX_DB:
        raise RuntimeError(
            "背景噪音没有降下来: "
            f"opening={opening:.2f} dB, tail={tail:.2f} dB, limit={QUIET_ROOM_RMS_MAX_DB:.1f} dB"
        )
    _log(
        "[audio] 开场和片尾底噪已压住: "
        f"opening={opening:.2f} dB, tail={tail:.2f} dB"
    )
    return metrics


def mux_audio(video_path: Path, audio_path: Path, final_path: Path, ffmpeg: str) -> Path:
    final_path.parent.mkdir(parents=True, exist_ok=True)
    _run_ffmpeg(
        ffmpeg,
        [
            "-i", str(video_path),
            "-i", str(audio_path),
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "192k",
            "-ar", str(AUDIO_RATE),
            "-ac", "1",
            "-shortest",
            "-movflags", "+faststart",
            str(final_path),
        ],
    )
    metrics = measure_media_audio(final_path, ffmpeg)
    _log(
        "[mux] 成片音轨: "
        f"peak={metrics['peak_db']:.2f} dB, rms={metrics['rms_db']:.2f} dB, peak_at={metrics['peak_at']:.3f}s"
    )
    if metrics["peak_db"] > PEAK_DB_MAX + 0.6:
        delta = TARGET_PEAK_DB - float(metrics["peak_db"])
        repaired = final_path.with_name(final_path.stem + "_gain.mp4")
        _run_ffmpeg(
            ffmpeg,
            [
                "-i", str(video_path),
                "-i", str(audio_path),
                "-filter:a", f"volume={delta:.3f}dB",
                "-c:v", "copy",
                "-c:a", "aac",
                "-b:a", "192k",
                "-ar", str(AUDIO_RATE),
                "-ac", "1",
                "-shortest",
                "-movflags", "+faststart",
                str(repaired),
            ],
        )
        shutil.move(str(repaired), str(final_path))
        metrics = measure_media_audio(final_path, ffmpeg)
        _log(
            "[mux] 回修后音轨: "
            f"peak={metrics['peak_db']:.2f} dB, rms={metrics['rms_db']:.2f} dB"
        )
    total_bitrate = _probe_total_bitrate(final_path, ffmpeg)
    _log(f"[mux] 成片总码率: {total_bitrate / 1_000_000:.2f} Mbps")
    return final_path


def _probe_total_bitrate(media_path: Path, ffmpeg: str) -> float:
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-i", str(media_path)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    text = (result.stderr or "") + (result.stdout or "")
    match = re.search(r"Duration:.*?bitrate:\s*(\d+)\s*kb/s", text, re.S)
    if not match:
        return 0.0
    return float(match.group(1)) * 1000.0


def generate_mode_c_hero_video(
    primary_image_path,
    api_key=None,
    output_dir="./output_hero_15s",
    endpoint: str = DEFAULT_ENDPOINT,
    model_id: str = DEFAULT_MODEL_ID,
    simulate: Optional[bool] = None,
    voiceover_text: str = "",
    product_name: str = "",
    category: str = "",
    selling_points: str = "",
    variant: str = "A",
    duration: int = 15,
) -> str:
    """按标准时长档单次生成商品成片。只使用一张参考图。"""
    film_seconds = float(normalize_mode_c_duration(duration))
    primary = Path(primary_image_path)
    if not primary.is_file():
        raise RuntimeError(f"正面参考图不存在: {primary}")

    out_dir = Path(output_dir)
    if not out_dir.is_absolute():
        out_dir = (Path.cwd() / out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    key = (api_key or "").strip()
    if simulate is None:
        simulate = not bool(key)
    if not simulate and not key:
        raise RuntimeError("真实渲染需要 API Key")

    charger = is_mode_c_charger_product(product_name, category, str(primary))
    prompt_info = prompt_report(
        compile_hero_prompt(product_name, category, selling_points, int(film_seconds), str(primary))
    )
    if not prompt_info["within_range"]:
        raise RuntimeError(f"提示词不合格: {prompt_info}")
    spoken = (voiceover_text or "").strip() or build_mode_c_voiceover(
        product_name, category, selling_points, variant, int(film_seconds)
    )

    ffmpeg = detect_ffmpeg()
    raw_path = out_dir / "hero_raw.mp4"
    silent_path = out_dir / "hero_silent.mp4"
    _log(f"[pipeline] 单镜头 {int(film_seconds)} 秒连续成片引擎启动")
    _log(f"[pipeline] 模式: {'本地模拟' if simulate else '接口渲染'}")
    _log(f"[pipeline] 正面图: {primary}")
    _log("[pipeline] 参考图数量: 1")
    _log("[pipeline] 视频拼接: 关闭")
    _log(f"[prompt] chars={prompt_info['chars']} words={prompt_info['words']}")
    _log(f"[prompt] {prompt_info['prompt']}")

    api_meta = {"api_calls": 0, "task_id": "", "model": model_id or DEFAULT_MODEL_ID}
    if simulate:
        _simulate_continuous_clip(primary, raw_path, ffmpeg, film_seconds)
    else:
        api_meta = render_hero_via_api(
            primary,
            prompt_info["prompt"],
            key,
            raw_path,
            endpoint=endpoint or DEFAULT_ENDPOINT,
            model_id=model_id or DEFAULT_MODEL_ID,
            seconds=int(film_seconds),
        )

    normalize_single_video(raw_path, silent_path, ffmpeg, film_seconds)
    chime_at = HERO_CHIME_AT if charger else None
    audio_path = build_room_voice_mix(out_dir, spoken, ffmpeg, film_seconds, chime_at=chime_at)
    room_metrics = assert_quiet_room_tone(audio_path, film_seconds)
    final_path = out_dir / FINAL_NAME
    mux_audio(silent_path, audio_path, final_path, ffmpeg)

    video_duration = probe_video_duration(final_path, ffmpeg)
    audio_metrics = measure_media_audio(final_path, ffmpeg)
    report = {
        "final_path": str(final_path.resolve()),
        "simulate": simulate,
        "duration": int(film_seconds),
        "variant": (variant or "A").upper(),
        "voiceover": spoken,
        "product_name": product_name,
        "category": category,
        "selling_points": selling_points,
        "prompt": prompt_info["prompt"],
        "prompt_chars": prompt_info["chars"],
        "prompt_words": prompt_info["words"],
        "reference_count": 1,
        "api_calls": api_meta.get("api_calls", 0),
        "task_id": api_meta.get("task_id", ""),
        "model": api_meta.get("model", model_id),
        "concat": False,
        "shot_count": 1,
        "snap_at": None,
        "chime_at": chime_at,
        "plan": f"continuous-{int(film_seconds)}s-hero",
        "video_duration": video_duration,
        "audio": {key: value for key, value in audio_metrics.items() if key != "samples"},
        "room_tone": room_metrics,
        "ffmpeg": ffmpeg,
    }
    report_path = out_dir / "assembly_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    _log(f"[pipeline] 成片时长 {video_duration:.3f}s")
    _log(f"[pipeline] API 调用次数 {report['api_calls']}")
    _log("[pipeline] 多段拼接 False")
    _log(f"[pipeline] 最终成片: {final_path.resolve()}")
    return str(final_path.resolve())


def run_mode_c_industrial_charger_pipeline(
    primary_image_path,
    side_gap_image_path=None,
    api_key=None,
    output_dir="./output_hero_15s",
    duration: int = 15,
    variant: str = "A",
    voiceover_text: str = "",
    product_name: str = "",
    category: str = "",
    selling_points: str = "",
    endpoint: str = DEFAULT_ENDPOINT,
    model_id: str = DEFAULT_MODEL_ID,
    simulate: Optional[bool] = None,
) -> str:
    """兼容旧入口。侧面图会被忽略，任意商品都走单镜头标准档。"""
    del side_gap_image_path
    return generate_mode_c_hero_video(
        primary_image_path,
        api_key=api_key,
        output_dir=output_dir,
        endpoint=endpoint,
        model_id=model_id,
        simulate=simulate,
        voiceover_text=voiceover_text,
        product_name=product_name,
        category=category,
        selling_points=selling_points,
        variant=variant,
        duration=duration,
    )
