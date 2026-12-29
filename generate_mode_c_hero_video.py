# -*- coding: utf-8 -*-
"""模式 C 单镜头 15 秒连续成片引擎。

任意商品只提交一次视频生成，使用一张参考图。
产品全程留在原场景中，不再拆成多段再拼接。
音轨只保留商务底噪和英文讲解，峰值锁在 -16 dB。
"""

from __future__ import annotations

import base64
import json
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
    PEAK_DB_MIN,
    TARGET_PEAK_DB,
    detect_ffmpeg,
    measure_media_audio,
    mix_voiceover_into_timeline,
    probe_video_duration,
    synthesize_bed_wav,
    synthesize_voiceover_wav,
    _amp_to_db,
    _db_to_amp,
    _peak_and_rms,
    _read_wav,
    _run_ffmpeg,
    _write_wav,
)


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


def compile_hero_prompt(
    product_name: str = "",
    category: str = "",
    selling_points: str = "",
    duration: int = 15,
) -> str:
    """兼容旧入口。默认按通用模具编译。"""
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
                "-c:v", "libx264",
                "-pix_fmt", "yuv420p",
                "-an",
                "-movflags", "+faststart",
                str(output_path),
            ],
        )
    _log(f"[sim] 单镜头连续样片 {film_seconds:.1f}s -> {output_path}")
    return output_path


def normalize_single_video(source: Path, dest: Path, ffmpeg: str, film_seconds: float = FILM_SECONDS) -> Path:
    """把单条成片规范到目标时长和 720x1280。这里只处理这一条视频，不做多段拼接。"""
    dest.parent.mkdir(parents=True, exist_ok=True)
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
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            str(dest),
        ],
    )
    _log(f"[normalize] 单条视频已规范 -> {dest}")
    return dest


def build_room_voice_mix(output_dir: Path, voiceover_text: str, ffmpeg: str, film_seconds: float = FILM_SECONDS) -> Path:
    """底噪加可选讲解，不写入吸附声或提示音。峰值锁在 -16 dB。"""
    bed_path = output_dir / "room_bed.wav"
    mix_path = output_dir / "timeline_mix.wav"
    synthesize_bed_wav(bed_path, film_seconds)
    bed, rate = _read_wav(bed_path)
    total = int(round(film_seconds * rate))
    mix = [0.0] * total
    for index in range(min(total, len(bed))):
        mix[index] = bed[index] * 0.35
    peak, _rms, _idx = _peak_and_rms(mix)
    if peak > 1e-9:
        scale = _db_to_amp(TARGET_PEAK_DB) / peak
        mix = [sample * scale for sample in mix]
    _write_wav(mix_path, mix, rate)
    spoken = (voiceover_text or "").strip()
    if not spoken:
        peak, rms, peak_index = _peak_and_rms(mix)
        _log(
            "[audio] 仅底噪: "
            f"peak={_amp_to_db(peak):.2f} dB @ {peak_index / float(rate):.3f}s, rms={_amp_to_db(rms):.2f} dB"
        )
        return mix_path
    voice_wav = synthesize_voiceover_wav(spoken, output_dir, ffmpeg)
    voiced = output_dir / "timeline_voice_mix.wav"
    mix_voiceover_into_timeline(mix_path, voice_wav, voiced, film_seconds)
    _log(f"[voice] 讲解: {spoken}")
    return voiced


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
    if not (PEAK_DB_MIN - 0.6 <= metrics["peak_db"] <= PEAK_DB_MAX + 0.6):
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
    return final_path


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

    prompt_info = prompt_report(
        build_mode_c_generic_prompt(product_name, category, selling_points, int(film_seconds))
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
    audio_path = build_room_voice_mix(out_dir, spoken, ffmpeg, film_seconds)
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
        "chime_at": None,
        "plan": f"continuous-{int(film_seconds)}s-hero",
        "video_duration": video_duration,
        "audio": {key: value for key, value in audio_metrics.items() if key != "samples"},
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
