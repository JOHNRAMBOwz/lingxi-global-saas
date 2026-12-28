# -*- coding: utf-8 -*-
"""独立支撑模块：逆向重写、合规网关、矩阵分发打包。

本文件不依赖、不修改 app.py，可单独导入使用。
无外部 LLM Key 时，逆向引擎走规则模板，保证离线闭环。
"""

from __future__ import annotations

import json
import os
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple, Union


JsonDict = Dict[str, Any]


# ---------------------------------------------------------------------------
# Module 4 · Safety & Compliance Gate
# ---------------------------------------------------------------------------

class ContentSafetyGate:
    """海外电商提示词/文案安全网关。"""

    # (pattern, replacement, category, note)
    _RULES: Tuple[Tuple[str, str, str, str], ...] = (
        (r"\b100\s*%\s*guarantee(?:d)?\b", "reliable real-world performance", "false_claim", "绝对化保证"),
        (r"\bguaranteed\s+results?\b", "consistent everyday results", "false_claim", "结果保证"),
        (r"\bmiracle(?:\s+cure)?\b", "practical upgrade", "false_claim", "奇迹疗效"),
        (r"\bcures?\b", "helps with", "medical_claim", "医疗治愈宣称"),
        (r"\bclinically\s+proven\b", "designed for daily use", "medical_claim", "未经验证的临床宣称"),
        (r"\bFDA\s+approved\b", "built to everyday product standards", "medical_claim", "未经核实的监管背书"),
        (r"\bnever\s+(?:fails?|dies?)\b", "built for repeated daily use", "absolute_claim", "绝对化用语"),
        (r"\bbest\s+(?:in\s+the\s+world|ever)\b", "a strong everyday choice", "absolute_claim", "绝对化用语"),
        (r"\b(?:#|No\.?\s*)1\b", "a popular pick", "absolute_claim", "绝对化排名"),
        (r"\bnumber\s+one\b", "a popular pick", "absolute_claim", "绝对化排名"),
        (r"\b100\s*%\s*(?:safe|waterproof|effective|perfect)\b", "rated for real bathroom moisture", "absolute_claim", "绝对化性能"),
        (r"百分之百(?:保证|有效|安全|防水)", "日常真实可用", "absolute_claim", "绝对化用语"),
        (r"奇迹(?:疗效|效果)?", "实用升级", "false_claim", "奇迹宣称"),
        (r"根治|包治|药到病除", "日常护理辅助", "medical_claim", "医疗治愈宣称"),
        (r"国家级|世界第一|全网第一|史上最强", "口碑向日常选择", "absolute_claim", "绝对化用语"),
        (r"绝对(?:有效|安全|不会坏)", "按说明正常使用更稳妥", "absolute_claim", "绝对化用语"),
        (r"\bclick\s+here\s+to\s+get\s+rich\b", "see the product details", "inducement", "极端诱导"),
        (r"稳赚不赔|一夜暴富", "查看商品详情", "inducement", "极端诱导"),
    )

    _TRADEMARKS: Tuple[str, ...] = (
        "Apple", "AirPods", "iPhone", "Dyson", "Sony", "Bose", "JBL", "Beats",
        "Samsung", "Xiaomi", "Huawei", "Anker", "Marshall", "Harman", "Philips",
        "Google", "Amazon", "Nike", "Adidas", "Lululemon", "Shark", "iRobot",
        "GoPro", "Canon", "Nikon", "Panasonic", "LG", "Dell", "Lenovo",
    )

    _VULGAR: Tuple[str, ...] = (
        "fuck", "shit", "bitch", "asshole", "bastard", "damn",
        "傻逼", "操你", "妈的", "去死",
    )

    _POLITICAL: Tuple[str, ...] = (
        "election fraud", "violent overthrow", "hate speech",
        "颠覆政权", "分裂国家", "恐怖主义",
    )

    def __init__(self, extra_banned: Optional[Iterable[str]] = None, extra_trademarks: Optional[Iterable[str]] = None):
        self._extra_banned = [item.strip() for item in (extra_banned or []) if str(item).strip()]
        self._trademarks = list(self._TRADEMARKS)
        for brand in extra_trademarks or []:
            brand = str(brand).strip()
            if brand and brand not in self._trademarks:
                self._trademarks.append(brand)

    def sanitize_prompt(self, text: str) -> Tuple[str, List[JsonDict]]:
        """过滤/替换高危词，返回 (清洗后文本, 拦截日志)。"""
        source = "" if text is None else str(text)
        cleaned = source
        logs: List[JsonDict] = []

        for pattern, replacement, category, note in self._RULES:
            cleaned, hits = self._replace_regex(cleaned, pattern, replacement, category, note)
            logs.extend(hits)

        for brand in self._trademarks:
            pattern = r"\b" + re.escape(brand) + r"\b"
            cleaned, hits = self._replace_regex(
                cleaned,
                pattern,
                "premium",
                "trademark",
                "竞品/知名商标保护",
                flags=re.IGNORECASE,
            )
            logs.extend(hits)

        for word in self._VULGAR:
            pattern = self._word_pattern(word)
            cleaned, hits = self._replace_regex(
                cleaned, pattern, "[filtered]", "vulgar", "低俗用语", flags=re.IGNORECASE
            )
            logs.extend(hits)

        for phrase in self._POLITICAL:
            pattern = self._word_pattern(phrase)
            cleaned, hits = self._replace_regex(
                cleaned, pattern, "[filtered]", "political", "政治敏感表述", flags=re.IGNORECASE
            )
            logs.extend(hits)

        for phrase in self._extra_banned:
            pattern = self._word_pattern(phrase)
            cleaned, hits = self._replace_regex(
                cleaned, pattern, "[filtered]", "custom", "自定义拦截词", flags=re.IGNORECASE
            )
            logs.extend(hits)

        cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
        return cleaned, logs

    def get_defensive_negative_prompt(self) -> str:
        """工业级负向提示词：杜绝假手、多指、原片 Logo 与模糊杂质。"""
        return (
            "deformed hands, extra fingers, missing fingers, fused fingers, mutated hands, "
            "six fingers, poorly drawn hands, human hands in frame, extra limbs, "
            "product morphing, shape drift, melted plastic, warped circular body, "
            "changing button layout, invented logos, brand logos, competitor logos, "
            "watermarks, readable trademarks, copied original-film graphics, "
            "celebrity faces, identifiable bystanders, landmark buildings, "
            "blurry, low resolution, compression artifacts, noise, banding, "
            "oversharpened CGI plastic, fake studio gloss, text artifacts, subtitles, "
            "duplicate product, extra gadgets, scene teleportation, jump-cut background swap"
        )

    @staticmethod
    def _word_pattern(term: str) -> str:
        if re.search(r"[\u4e00-\u9fff]", term):
            return re.escape(term)
        return r"\b" + re.escape(term) + r"\b"

    @staticmethod
    def _replace_regex(
        text: str,
        pattern: str,
        replacement: str,
        category: str,
        note: str,
        flags: int = re.IGNORECASE,
    ) -> Tuple[str, List[JsonDict]]:
        logs: List[JsonDict] = []

        def _sub(match: re.Match) -> str:
            logs.append(
                {
                    "term": match.group(0),
                    "replacement": replacement,
                    "category": category,
                    "note": note,
                    "span": [match.start(), match.end()],
                }
            )
            return replacement

        return re.sub(pattern, _sub, text, flags=flags), logs


# ---------------------------------------------------------------------------
# Module 1 · Viral Reverse Engine
# ---------------------------------------------------------------------------

class ViralReverseEngine:
    """爆款带货脚本逆向解构与新产品重写。无 LLM Key 时走规则模板。"""

    BEATS: Tuple[Tuple[str, str, str], ...] = (
        ("hook", "0-3s", "黄金抓人钩子"),
        ("pain", "3-12s", "真实痛点代入"),
        ("demo", "12-22s", "核心卖点演示"),
        ("cta", "22-30s", "强转化促单号召"),
    )

    def __init__(self, llm_api_key: Optional[str] = None, llm_base_url: Optional[str] = None, llm_model: Optional[str] = None):
        self.llm_api_key = (llm_api_key or os.environ.get("LINGXI_LLM_API_KEY") or os.environ.get("OPENAI_API_KEY") or "").strip()
        self.llm_base_url = (llm_base_url or os.environ.get("LINGXI_LLM_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        self.llm_model = llm_model or os.environ.get("LINGXI_LLM_MODEL") or "gpt-4o-mini"

    def deconstruct_and_rewrite(
        self,
        viral_script: str,
        new_product_name: str,
        product_selling_points: Union[str, Sequence[str]],
    ) -> JsonDict:
        """逆向老爆款四段论，并重构为新产品原创台词与分镜 Prompt。"""
        points = self._normalize_points(product_selling_points)
        beats = self.parse_four_act(viral_script)
        fallback = self._rewrite_with_rules(beats, new_product_name, points)
        if not self.llm_api_key:
            fallback["engine"] = "rule_fallback"
            fallback["llm_used"] = False
            return fallback

        try:
            llm_result = self._rewrite_with_llm(viral_script, beats, new_product_name, points)
            llm_result["engine"] = "llm"
            llm_result["llm_used"] = True
            llm_result["source_beats"] = beats
            return llm_result
        except Exception as exc:  # 离线/接口失败时必须仍能出稿
            fallback["engine"] = "rule_fallback"
            fallback["llm_used"] = False
            fallback["llm_error"] = str(exc)
            return fallback

    def parse_four_act(self, viral_script: str) -> JsonDict:
        """把爆款文案拆成四段销售节拍。"""
        text = (viral_script or "").strip()
        labeled = self._parse_labeled(text)
        if labeled:
            return labeled
        timed = self._parse_timed(text)
        if timed:
            return timed
        return self._parse_by_sentences(text)

    def _rewrite_with_rules(self, beats: JsonDict, product_name: str, points: Sequence[str]) -> JsonDict:
        point_text = "；".join(points) if points else "real materials, stable mounting, daily usability"
        lead = points[0] if points else "stable everyday performance"
        second = points[1] if len(points) > 1 else lead
        third = points[2] if len(points) > 2 else second
        speaker = self._is_speaker(product_name, points)

        if speaker:
            voiceover = {
                "hook": f"Hold on. A real shower can carry a soundtrack. This is the {product_name}.",
                "pain": "Most compact speakers fog up, slip off wet tile, and leave the bathroom silent halfway through a rinse.",
                "demo": (
                    "Watch droplets jump across the mounted body. "
                    f"{self._spoken_point(lead)}. {self._spoken_point(second)}."
                ),
                "cta": (
                    f"If you want {self._spoken_point(third)} in the same steamy room, "
                    "tap the cart and check the listing while this cut is up."
                ),
            }
            shots = {
                "hook": (
                    "9:16 vertical. Misty bathroom glass. The exact circular speaker is already mounted. "
                    "Slow push-in, water beads on the matte body. No hands."
                ),
                "pain": (
                    "Same misty bathroom. Hold on the mounted speaker as steam thickens. "
                    "Show moisture risk through droplets and glass fog, not through a person."
                ),
                "demo": (
                    "Macro on the circular button console and suction cup. Droplets tremble with bass. "
                    "Keep the product shape, button icons, and mount identical to the reference image."
                ),
                "cta": (
                    "Smooth pull-back hero hold of the same speaker locked in place. "
                    "Warm practical light, clean commercial finish, no added logos."
                ),
            }
        else:
            voiceover = {
                "hook": f"Stop scrolling. This is the {product_name}, built for a real daily problem.",
                "pain": "The old routine wastes time, and a weak gadget makes the same mess every day.",
                "demo": f"Here is the proof on camera: {self._spoken_point(lead)}. Then {self._spoken_point(second)}.",
                "cta": f"If you want {self._spoken_point(third)}, tap the cart and check out while this cut is still up.",
            }
            shots = {
                "hook": "9:16 vertical. Open on the exact product already in the reference environment. Slow push-in. No hands.",
                "pain": "Stay in the same environment. Show the use-case tension through light, texture, and product presence only.",
                "demo": "Closer view of real controls, edges, and materials from the reference image. Do not invent parts.",
                "cta": "Pull back to a stable hero hold of the same product in the same place. No logos added.",
            }

        storyboard = []
        lines = []
        for key, window, title in self.BEATS:
            storyboard.append(
                {
                    "beat": key,
                    "window": window,
                    "title": title,
                    "source_excerpt": beats.get(key, ""),
                    "voiceover": voiceover[key],
                    "visual_prompt": shots[key],
                }
            )
            lines.append(f"[{window} {title}] {voiceover[key]}")

        visual_prompt = " ".join(item["visual_prompt"] for item in storyboard)
        return {
            "product_name": product_name,
            "selling_points": list(points),
            "selling_point_text": point_text,
            "source_beats": beats,
            "storyboard": storyboard,
            "rewritten_script": "\n".join(lines),
            "voiceover": voiceover,
            "visual_prompt": visual_prompt,
        }

    def _rewrite_with_llm(
        self,
        viral_script: str,
        beats: JsonDict,
        product_name: str,
        points: Sequence[str],
    ) -> JsonDict:
        import requests

        prompt = {
            "task": "Rewrite a viral commerce script into an original 30s four-act script and storyboard.",
            "rules": [
                "Keep the four beats: 0-3s hook, 3-12s pain, 12-22s demo, 22-30s CTA.",
                "Do not copy the source wording. Do not mention competitor trademarks.",
                "No medical claims, no 100% guarantee, no miracle/cure language.",
                "Visual prompts: 9:16, no human hands, lock product identity to the reference image.",
                "Return JSON only with keys: rewritten_script, voiceover, storyboard, visual_prompt.",
            ],
            "product_name": product_name,
            "selling_points": list(points),
            "source_script": viral_script,
            "source_beats": beats,
        }
        resp = requests.post(
            f"{self.llm_base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.llm_api_key}", "Content-Type": "application/json"},
            json={
                "model": self.llm_model,
                "temperature": 0.4,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": "You write original short-form commerce scripts and return JSON only."},
                    {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
                ],
            },
            timeout=45,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        data = json.loads(content)
        required = ("rewritten_script", "voiceover", "storyboard", "visual_prompt")
        if any(key not in data for key in required):
            raise ValueError("LLM response missing required fields")
        data["product_name"] = product_name
        data["selling_points"] = list(points)
        return data

    def _parse_labeled(self, text: str) -> Optional[JsonDict]:
        mapping = {
            "hook": r"(?:hook|黄金.*?钩子|0\s*[-~到]\s*3s)",
            "pain": r"(?:pain|痛点|3\s*[-~到]\s*12s)",
            "demo": r"(?:demo|卖点|12\s*[-~到]\s*22s)",
            "cta": r"(?:cta|促单|号召|22\s*[-~到]\s*30s)",
        }
        found: JsonDict = {}
        for key, label in mapping.items():
            match = re.search(label + r"\s*[:：\-]\s*(.+)", text, flags=re.IGNORECASE)
            if match:
                found[key] = match.group(1).strip()
        return found if len(found) == 4 else None

    def _parse_timed(self, text: str) -> Optional[JsonDict]:
        chunks = re.findall(
            r"(?:\[|\()?(\d{1,2})\s*[-~到]\s*(\d{1,2})\s*s?(?:\]|\))?\s*[:：\-]?\s*(.+)",
            text,
            flags=re.IGNORECASE,
        )
        if len(chunks) < 4:
            return None
        beats = {key: "" for key, _, _ in self.BEATS}
        for start, end, line in chunks:
            start_i, end_i = int(start), int(end)
            if end_i <= 3 or start_i < 3:
                beats["hook"] = (beats["hook"] + " " + line).strip()
            elif start_i < 12:
                beats["pain"] = (beats["pain"] + " " + line).strip()
            elif start_i < 22:
                beats["demo"] = (beats["demo"] + " " + line).strip()
            else:
                beats["cta"] = (beats["cta"] + " " + line).strip()
        return beats if all(beats.values()) else None

    def _parse_by_sentences(self, text: str) -> JsonDict:
        sentences = [part.strip() for part in re.split(r"(?<=[。！？.!?])\s+|\n+", text) if part.strip()]
        if not sentences:
            sentences = [text or "Untitled viral clip"]
        if len(sentences) == 1:
            sentences = sentences * 4
        while len(sentences) < 4:
            sentences.append(sentences[-1])
        # 首句钩子，末句促单，中间按痛点/卖点对半。
        mid = sentences[1:-1]
        split_at = max(1, len(mid) // 2)
        return {
            "hook": sentences[0],
            "pain": " ".join(mid[:split_at]) or sentences[0],
            "demo": " ".join(mid[split_at:]) or sentences[-2],
            "cta": sentences[-1],
        }

    @staticmethod
    def _normalize_points(product_selling_points: Union[str, Sequence[str]]) -> List[str]:
        if isinstance(product_selling_points, str):
            raw = re.split(r"[;；|/,\n]+", product_selling_points)
        else:
            raw = [str(item) for item in product_selling_points]
        return [item.strip() for item in raw if str(item).strip()]

    @staticmethod
    def _spoken_point(point: str) -> str:
        text = (point or "").strip().rstrip(".")
        if not text:
            return "the same real-world detail stays visible"
        return text[0].upper() + text[1:] if text[0].islower() else text

    @staticmethod
    def _is_speaker(product_name: str, points: Sequence[str]) -> bool:
        blob = (product_name + " " + " ".join(points)).lower()
        return any(token in blob for token in ("speaker", "音箱", "bluetooth", "suction", "防水"))


# ---------------------------------------------------------------------------
# Module 3 · Multi-Platform Distributor
# ---------------------------------------------------------------------------

class MultiPlatformDistributor:
    """只生成分发元数据任务队列，不执行真实发帖。"""

    PLATFORMS: Tuple[str, ...] = ("tiktok_shop", "instagram_reels", "youtube_shorts")

    def package_for_distribution(
        self,
        product_info: Union[str, JsonDict],
        clean_script: Union[str, JsonDict],
        video_path: str,
    ) -> JsonDict:
        product = self._normalize_product(product_info)
        raw_script = self._script_text(clean_script)
        script_text = self._spoken_script(raw_script)
        hook_line = self._hook_line(raw_script)
        job_id = "LXDIST-" + datetime.now(timezone.utc).strftime("%Y%m%d") + "-" + uuid.uuid4().hex[:8].upper()
        created_at = datetime.now(timezone.utc).isoformat()

        tasks = [
            self._tiktok_task(product, hook_line or script_text, video_path),
            self._instagram_task(product, script_text, video_path),
            self._youtube_task(product, script_text, video_path),
        ]
        return {
            "queue_version": "1.0",
            "job_id": job_id,
            "created_at": created_at,
            "status": "queued",
            "consumer_hint": "adspower_rpa_or_official_open_api",
            "product": product,
            "video_path": video_path,
            "clean_script": script_text,
            "task_count": len(tasks),
            "tasks": tasks,
        }

    def _tiktok_task(self, product: JsonDict, script_text: str, video_path: str) -> JsonDict:
        name = product["name"]
        return self._task(
            platform="tiktok_shop",
            video_path=video_path,
            title=f"{name} | shower-ready sound",
            caption=(
                f"{name}: suction-cup mount, steam-ready body, bathroom bass you can actually hear. "
                f"{script_text.splitlines()[0] if script_text else ''} "
                "Tap the yellow cart for the current listing."
            ).strip(),
            hashtags=["#TikTokShop", "#ShowerSpeaker", "#BathroomFinds", "#WaterproofSpeaker", "#HomeUpgrade", "#FYP"],
            cart_cta="Tap the yellow cart to check the shower speaker listing.",
            pinned_comment="Linked in the yellow cart. Mount it on glass, pair Bluetooth, and keep the phone outside the splash zone.",
        )

    def _instagram_task(self, product: JsonDict, script_text: str, video_path: str) -> JsonDict:
        name = product["name"]
        return self._task(
            platform="instagram_reels",
            video_path=video_path,
            title=f"{name} bathroom demo",
            caption=(
                f"A quieter way to soundtrack the shower: {name}. "
                "Steam, droplets, and a locked product shot — no hand demo needed. "
                "Shop the link in bio or the product sticker."
            ),
            hashtags=["#Reels", "#BathroomInspo", "#ShowerRoutine", "#BluetoothSpeaker", "#HomeFinds", "#ProductDemo"],
            cart_cta="Use the product sticker or link in bio to open the listing.",
            pinned_comment="Product sticker is on this Reel. Glass-mount setup, steam-ready body, no extra gadgets required.",
        )

    def _youtube_task(self, product: JsonDict, script_text: str, video_path: str) -> JsonDict:
        name = product["name"]
        return self._task(
            platform="youtube_shorts",
            video_path=video_path,
            title=f"{name} | 30s bathroom sound test #Shorts",
            caption=(
                f"30-second look at the {name} in a real misty bathroom. "
                "Watch the droplets move with the bass, then open the product link below."
            ),
            hashtags=["#Shorts", "#ShowerSpeaker", "#Waterproof", "#BluetoothSpeaker", "#ProductReview"],
            cart_cta="Open the product link under this Short to view the listing.",
            pinned_comment="Product link is under the Short. Same mounted speaker as the reference shot, 30-second bathroom demo.",
        )

    @staticmethod
    def _task(
        platform: str,
        video_path: str,
        title: str,
        caption: str,
        hashtags: Sequence[str],
        cart_cta: str,
        pinned_comment: str,
    ) -> JsonDict:
        return {
            "task_id": platform.upper() + "-" + uuid.uuid4().hex[:6].upper(),
            "platform": platform,
            "status": "queued",
            "action": "publish_with_product_link",
            "video_path": video_path,
            "metadata": {
                "title": title,
                "caption": caption,
                "hashtags": list(hashtags),
                "hashtag_line": " ".join(hashtags),
                "cart_cta": cart_cta,
                "pinned_comment": pinned_comment,
            },
        }

    @staticmethod
    def _normalize_product(product_info: Union[str, JsonDict]) -> JsonDict:
        if isinstance(product_info, str):
            return {"name": product_info, "market": "US", "category": "consumer_electronics"}
        info = dict(product_info or {})
        info.setdefault("name", "Untitled Product")
        info.setdefault("market", "US")
        info.setdefault("category", "consumer_electronics")
        return info

    @staticmethod
    def _script_text(clean_script: Union[str, JsonDict]) -> str:
        if isinstance(clean_script, dict):
            return str(clean_script.get("rewritten_script") or clean_script.get("clean_script") or "")
        return str(clean_script or "")

    @staticmethod
    def _hook_line(script_text: str) -> str:
        for raw in str(script_text or "").splitlines():
            line = re.sub(r"^\[[^\]]+\]\s*", "", raw).strip()
            if line:
                return line
        spoken = MultiPlatformDistributor._spoken_script(script_text)
        return spoken.split(".")[0].strip()

    @staticmethod
    def _spoken_script(script_text: str) -> str:
        lines = []
        for raw in str(script_text or "").splitlines():
            line = re.sub(r"^\[[^\]]+\]\s*", "", raw).strip()
            if line:
                lines.append(line)
        return " ".join(lines)


def run_closed_loop(
    viral_script: str,
    product_info: JsonDict,
    video_path: str,
) -> JsonDict:
    """便捷串联：逆向重写 → 合规清洗 → 分发打包。"""
    gate = ContentSafetyGate()
    engine = ViralReverseEngine()
    distributor = MultiPlatformDistributor()

    inbound_clean, inbound_logs = gate.sanitize_prompt(viral_script)
    rewrite = engine.deconstruct_and_rewrite(
        viral_script=inbound_clean,
        new_product_name=product_info.get("name", "Untitled Product"),
        product_selling_points=product_info.get("selling_points", []),
    )

    clean_script, script_logs = gate.sanitize_prompt(rewrite.get("rewritten_script", ""))
    clean_visual, visual_logs = gate.sanitize_prompt(rewrite.get("visual_prompt", ""))
    negative_prompt = gate.get_defensive_negative_prompt()
    rewrite["rewritten_script"] = clean_script
    rewrite["visual_prompt"] = clean_visual
    rewrite["negative_prompt"] = negative_prompt

    queue = distributor.package_for_distribution(product_info, clean_script, video_path)
    sanitized_tasks = []
    dist_logs: List[JsonDict] = []
    for task in queue["tasks"]:
        meta = task["metadata"]
        for field in ("title", "caption", "cart_cta", "pinned_comment", "hashtag_line"):
            cleaned, logs = gate.sanitize_prompt(meta.get(field, ""))
            meta[field] = cleaned
            dist_logs.extend(logs)
        meta["hashtags"] = [gate.sanitize_prompt(tag)[0] for tag in meta.get("hashtags", [])]
        sanitized_tasks.append(task)
    queue["tasks"] = sanitized_tasks

    return {
        "inbound_clean": inbound_clean,
        "inbound_logs": inbound_logs,
        "rewrite": rewrite,
        "script_logs": script_logs,
        "visual_logs": visual_logs,
        "distribution_logs": dist_logs,
        "negative_prompt": negative_prompt,
        "queue": queue,
    }
