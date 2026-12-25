import streamlit as st
import pandas as pd
import io
import re
import os
import time
import json
import base64
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import quote
from openpyxl.styles import Font, Alignment, PatternFill

import requests
from PIL import Image, ImageEnhance

from backend.ops_log import read_ops_events, write_ops_event

# 页面基础配置
st.set_page_config(
    page_title="灵希海外 · 美区商业广告分镜与视觉资产编译系统 v3.3 PRO · 企业定型版",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Dark Cinema Theme
st.markdown(
    """
<style>
    .main-header { font-size: 24px; font-weight: 800; color: #00F2FE; margin-bottom: 2px; }
    .sub-header { font-size: 13px; color: #94A3B8; margin-bottom: 20px; }
    .metric-card {
        background: linear-gradient(135deg, #1E293B 0%, #0F172A 100%);
        border: 1px solid #334155;
        border-radius: 8px;
        padding: 12px 16px;
        margin-bottom: 12px;
    }
    .metric-title { color: #94A3B8; font-size: 11.5px; font-weight: 500; }
    .metric-value { color: #38BDF8; font-size: 21px; font-weight: 700; }
    .shot-box {
        background: linear-gradient(135deg, #0F172A 0%, #111827 100%);
        border: 1px solid #334155;
        border-left: 3px solid #00F2FE;
        border-radius: 8px;
        padding: 12px 14px;
        margin-bottom: 10px;
    }
    .shot-title { color: #38BDF8; font-size: 12px; font-weight: 700; margin-bottom: 6px; }
    .shot-desc { color: #CBD5E1; font-size: 12px; line-height: 1.5; font-family: ui-monospace, Consolas, monospace; }
    .weekly-drop {
        background: linear-gradient(135deg, #0F172A 0%, #1E293B 100%);
        border: 1px solid #F59E0B;
        border-radius: 10px;
        padding: 12px 14px;
        margin-bottom: 12px;
        color: #E2E8F0;
        font-size: 12px;
        line-height: 1.65;
    }
    .weekly-drop strong { color: #FBBF24; }
    .product-preview-card {
        background: linear-gradient(135deg, #0F172A 0%, #1E293B 100%);
        border: 1px solid #334155;
        border-radius: 12px;
        padding: 12px;
        margin-top: 8px;
    }
    .variant-label {
        color: #38BDF8;
        font-size: 13px;
        font-weight: 700;
        margin: 6px 0 8px 0;
    }
    .timeline-engine-card {
        background: linear-gradient(135deg, #082F49 0%, #0F172A 55%, #1E1B4B 100%);
        border: 1px solid #22D3EE;
        border-radius: 10px;
        padding: 12px 14px;
        margin: 8px 0 12px 0;
        color: #E0F2FE;
        font-size: 13px;
        line-height: 1.65;
        box-shadow: 0 0 18px rgba(34, 211, 238, 0.18);
    }
    .timeline-engine-card strong { color: #67E8F9; }
    .variant-film-note {
        color: #FDE68A;
        font-size: 12px;
        line-height: 1.55;
        margin: 6px 0 8px 0;
    }
</style>
""",
    unsafe_allow_html=True,
)

# ---------- 常量 / 预设 ----------
OPTICAL_CORE = (
    "Shot on Arri Alexa LF, 35mm anamorphic lens, T1.8 shallow depth of field, "
    "Kodak Vision3 250D color science, subtle organic film grain, practical lighting only"
)

GRADE_PRESETS = {
    "☀️ 加州午后暖阳": "California afternoon warm sunlight, soft golden practical key, gentle haze diffusion",
    "❄️ 北欧极简冷调": "Nordic minimal cool grade, soft north-window diffusion, restrained cyan shadows",
    "🎞️ 柯达复古250D胶片": "Kodak Vision3 250D color science, subtle organic film grain, vintage commercial warmth",
    "🎬 赛博霓虹夜景": "Cyberpunk neon night practicals, magenta-cyan rim separation, wet asphalt reflections",
    "☕ 温暖咖啡馆低饱和": "Warm cafe low-saturation grade, tungsten practicals, soft bounce fill, intimate contrast",
}

HOOK_ACTION_PRESETS = {
    "💥 暴力摔落/防水实测": "Slam-drop durability beat followed by an immediate waterproof stress test under practical light",
    "🖐️ 指尖微距轻叩ASMR": "Fingertip macro tapping ASMR beat with crisp tactile contact and controlled micro-parallax",
    "📦 沉浸式拆箱撕拉": "Immersive unboxing tear-open beat, package fiber tension, first product reveal in one continuous move",
    "⚡ 强反差使用前后痛点对比": "Hard before/after pain-point contrast cut: messy friction moment instantly solved by the product",
}

MODEL_ENGINES = {
    "Kling 1.5 Pro / 2.0 (可灵官方推荐)": (
        "Camera vector emphasis for Kling: controlled Dolly in, lateral Pan, and precise Rack focus transitions; "
        "keep motion vectors readable across cuts."
    ),
    "Runway Gen-3 Alpha": (
        "Runway Gen-3 optical alignment: explicit sensor framing, anamorphic squeeze cues, "
        "lens physics continuity, and film-color science discipline."
    ),
    "Minimax / Hailuo (海螺视频)": (
        "Hailuo/Minimax natural-action alignment: continuous verb-led action chains, micro-expression physics, "
        "and environment-grounded realism."
    ),
}

DEFAULT_MODEL = "Kling 1.5 Pro / 2.0 (可灵官方推荐)"

MOOD_MAP = {
    "好莱坞高级感 (Cinema Commercial Grade)": (
        "editorial luxury commercial grade, volumetric practical rim, high-end beauty contrast"
    ),
    "极简科技冷淡风 (Minimalist Tech & Studio Clean)": (
        "minimalist tech cold grade, clean aluminum speculars, desaturated cyan-gray studio palette"
    ),
    "TikTok 原生生活流 (Native TikTok Lifestyle & Morning Routine)": (
        "native TikTok lifestyle pacing, morning-routine practicals, soft window daylight, lived-in vanity environment"
    ),
    "硬核户外暴测风 (Extreme Outdoor & Rugged Durability)": (
        "extreme outdoor durability grade, harsh available sunlight, dust/water stress practicals, rugged contrast"
    ),
    "ASMR 沉浸感官风 (Tactile Sensory & Macro Textures)": (
        "tactile sensory macro grade, whisper-quiet cadence, crisp surface friction, soft Nordic diffusion"
    ),
    "✨ 自由全定制模式 (Custom Creative Prompt)": (
        "custom creative direction driven by client scene brief, flexible optical grade, production-note led environment"
    ),
}

FILM_STOCK_MAP = {
    "Kodak Vision3 250D (经典电影质感)": (
        "Kodak Vision3 250D color science, subtle organic film grain, classic cinematic warmth"
    ),
    "Fujifilm Eterna 500T (清冷高级写实)": (
        "Fujifilm Eterna 500T inspired cool realism, restrained teal shadows, refined commercial clarity"
    ),
    "Commercial Clean Digital (纯净商业数码高动态)": (
        "clean commercial digital HDR response, low-noise highlight roll-off, polished product speculars"
    ),
}

LIGHTING_PREF_MAP = {
    "体积柔光与自然漫反射 (Volumetric Soft)": (
        "volumetric soft key, natural diffusion, gentle bounce fill, low-contrast wrap"
    ),
    "高反差戏剧性边缘光 (Chiaroscuro Rim)": (
        "chiaroscuro contrast, dramatic rim separation, hard edge specular accents"
    ),
    "清晨/黄昏黄金时刻自然光 (Golden Hour Practical)": (
        "golden-hour practical sunlight, long warm rays, soft atmospheric haze"
    ),
}

CATEGORY_EN = {
    "美妆个护 (Beauty)": "Beauty & Personal Care",
    "3C数码 (Consumer Tech)": "Consumer Tech",
    "智能家居 (Smart Home)": "Smart Home",
    "户外车载 (Outdoor & Car)": "Outdoor & Car",
    "时尚穿戴 (Fashion)": "Fashion Wearables",
}

# ---------- Weekly Drop 历史空投资产归档 ----------
WEEKLY_DROP_OPTIONS = [
    "🔥 2026-W50 (当前活跃周 · 12月最新爆品)",
    "📦 2026-W49 (黑五狂欢 · 现象级爆单专场)",
    "📦 2026-W48 (感恩季 · 暖冬生活流高毛利)",
    "📦 2026-W45~W47 (Q4 科技与硬核户外专场)",
    "📦 2026-W41~W44 (秋季时尚穿戴与轻奢配饰)",
    "🌐 历史全景资产池 (全量 32 款已归档对标)",
]

WEEK_BUCKET_MAP = {
    WEEKLY_DROP_OPTIONS[0]: "W50",
    WEEKLY_DROP_OPTIONS[1]: "W49",
    WEEKLY_DROP_OPTIONS[2]: "W48",
    WEEKLY_DROP_OPTIONS[3]: "W45-W47",
    WEEKLY_DROP_OPTIONS[4]: "W41-W44",
    WEEKLY_DROP_OPTIONS[5]: "ALL",
}

WEEK_BATCH_TAGS = {
    "W50": "2026-W50-Enterprise",
    "W49": "2026-W49-BlackFriday",
    "W48": "2026-W48-Thanksgiving",
    "W45-W47": "2026-W45W47-TechOutdoor",
    "W41-W44": "2026-W41W44-FashionLuxury",
    "ALL": "2026-W41W50-ArchivePool",
}

ACTIVE_WEEK = "W50"
ARCHIVE_SPAN_LABEL = "2026-W41 至 W50"


def tiktok_video_search_url(en_name: str) -> str:
    """美区 TikTok 视频检索页：打开即可看到相关爆款成片，避免空账号主页。"""
    q = quote((en_name or "").strip())
    return f"https://www.tiktok.com/search/video?q={q}"


def youtube_shorts_search_url(en_name: str) -> str:
    q = quote(f"{(en_name or '').strip()} shorts review")
    return f"https://www.youtube.com/results?search_query={q}"


def bing_video_search_url(en_name: str) -> str:
    """国内网络环境下可打开的视频检索兜底。"""
    q = quote((en_name or "").strip())
    return f"https://www.bing.com/videos/search?q={q}"


def _p(
    cat,
    en,
    sell_zh,
    sell_en,
    aspect,
    duration,
    price,
    plays,
    link,
    week_bucket,
    tag="",
):
    return {
        "品类": cat,
        "英文名": en,
        "核心卖点": sell_zh,
        "selling_points": sell_en,
        "建议画幅": aspect,
        "建议时长": duration,
        "建议报价": price,
        "对标播放": plays,
        # 统一落到视频检索页；旧版 @账号主页大量失效，打开后找不到成片
        "对标链接": tiktok_video_search_url(en),
        "YouTube对标": youtube_shorts_search_url(en),
        "国内视频检索": bing_video_search_url(en),
        "标签": tag,
        "周次档": week_bucket,
        "批次标识": WEEK_BATCH_TAGS.get(week_bucket, "2026-W50-Enterprise"),
    }


DEFAULT_PRODUCTS = {
    # ===== W50 当前活跃周（12）=====
    "便携智能恒温睫毛夹 [W50最新入库]": _p(
        "美妆个护",
        "Portable Smart Thermostatic Eyelash Curler",
        "美妆黑马 @glamcurler · 10秒速热、持久卷翘不伤眼皮、极简铝合金外壳",
        "10-second rapid heat-up, lasting curl without lid trauma, minimal aluminum shell",
        "竖屏 9:16",
        15,
        "120元/条",
        "2.8M 播放 · W50 跑量黑马",
        "https://www.tiktok.com/@glamcurler",
        "W50",
        "[W50最新入库]",
    ),
    "车载无水冷雾香氛扩香器 [W50最新入库]": _p(
        "3C数码",
        "Car Waterless Cold-Mist Aroma Diffuser",
        "3C黑马 @aerovibe · 无水冷雾、车载磁吸固定、低噪扩香",
        "waterless cold-mist diffusion, magnetic car dock, ultra-low noise aroma output",
        "竖屏 9:16",
        15,
        "120元/条",
        "1.9M 播放 · W50 跑量黑马",
        "https://www.tiktok.com/@aerovibe",
        "W50",
        "[W50最新入库]",
    ),
    "折叠三合一磁吸旅行无线充": _p(
        "3C数码",
        "Foldable 3-in-1 Magnetic Travel Charging Station",
        "杂乱线材被替代、啪嗒折叠收纳、三设备磁吸同步充电",
        "cable clutter elimination, snap-fold pocket packing, magnetic 3-device sync charge",
        "竖屏 9:16",
        28,
        "120元/条",
        "1.8M 播放",
        "https://www.tiktok.com/@traveltech.daily",
        "W50",
    ),
    "极光猫眼渐变闪粉穿戴甲套装": _p(
        "美妆个护",
        "Aurora Cat-Eye Shimmer Press-On Nails Set",
        "磁吸极光反光变色、指尖随光线转动流光、玻璃质感顶涂",
        "magnetic aurora color shift, fingertip light-sweep shimmer, glass-like topcoat reflections",
        "竖屏 9:16",
        24,
        "120元/条",
        "3.1M 播放",
        "https://www.tiktok.com/@nailinspo.daily",
        "W50",
    ),
    "棋盘格多功能触屏斜跨小手机包": _p(
        "潮流箱包",
        "Checkerboard Touch-Screen Crossbody Phone Purse",
        "隔膜极速触屏回信息、雨天防水防丢、街头穿搭随手背",
        "through-window touch typing, rainproof anti-drop carry, street-style crossbody convenience",
        "竖屏 9:16",
        26,
        "120元/条",
        "95W 播放",
        "https://www.tiktok.com/@getpursephone",
        "W50",
    ),
    "全铝合金半导体挂脖无叶制冷风扇": _p(
        "3C数码",
        "Semiconductor Neck Cooling Air Conditioner",
        "暴晒出汗反差、陶瓷冷板结霜、热成像温降对比",
        "sun-sweat contrast beat, ceramic cold-plate frost bloom, thermal-imaging temperature drop split",
        "竖屏 9:16",
        25,
        "120元/条",
        "1.2M 播放",
        "https://www.tiktok.com/@summergadgets.us",
        "W50",
    ),
    "磁吸车载手机支架 Pro": _p(
        "3C数码",
        "Pro Magnetic Car Phone Mount",
        "单手磁吸就位、颠簸稳固、中控美学隐形安装",
        "one-hand magnetic dock, vibration-stable hold, stealth dashboard install aesthetic",
        "竖屏 9:16",
        20,
        "120元/条",
        "2.4M 播放",
        "https://www.tiktok.com/@cargadget.lab",
        "W50",
    ),
    "便携手持蒸汽挂烫机 Mini": _p(
        "创意家居",
        "Portable Handheld Mini Steam Iron",
        "出差皱衣急救、30秒出蒸汽、旅行收纳胶囊造型",
        "travel wrinkle rescue, 30-second steam ready, capsule packing form factor",
        "竖屏 9:16",
        22,
        "120元/条",
        "1.6M 播放",
        "https://www.tiktok.com/@travelhome.hacks",
        "W50",
    ),
    "智能可视黑头吸出仪": _p(
        "美妆个护",
        "Smart Visual Blackhead Vacuum Extractor",
        "高清可视化毛孔清洁、温和负压、事后护肤闭环",
        "HD pore-visual extraction, gentle suction control, post-care skincare loop",
        "竖屏 9:16",
        24,
        "120元/条",
        "3.4M 播放",
        "https://www.tiktok.com/@skincare.gadgetry",
        "W50",
    ),
    "桌面迷你暖风机取暖器": _p(
        "创意家居",
        "Desktop Mini PTC Space Heater",
        "工位脚底速暖、倾倒断电、冬日居家短视频刚需",
        "desk-side rapid foot warmth, tip-over auto cut-off, winter WFH short-form staple",
        "竖屏 9:16",
        20,
        "120元/条",
        "2.1M 播放",
        "https://www.tiktok.com/@winterdesk.warm",
        "W50",
    ),
    "不锈钢冰球威士忌速冷套装": _p(
        "创意家居",
        "Stainless Steel Whiskey Ice Sphere Set",
        "不稀释冰块、镜面不锈钢反光、男士礼物爆单",
        "non-diluting chill spheres, mirror stainless speculars, gifting unboxing payoff",
        "竖屏 9:16",
        18,
        "120元/条",
        "1.1M 播放",
        "https://www.tiktok.com/@barware.usa",
        "W50",
    ),
    "无线洁面仪声波刷头套装": _p(
        "美妆个护",
        "Sonic Cleansing Brush Head Kit",
        "早晚洁面仪式感、刷头更换微距、泡沫爆炸视觉",
        "AM/PM cleansing ritual pacing, brush-head swap macro, foam-burst visual payoff",
        "竖屏 9:16",
        22,
        "120元/条",
        "1.7M 播放",
        "https://www.tiktok.com/@cleanbeauty.tools",
        "W50",
    ),
    # ===== W49 黑五狂欢（4）=====
    "深层便携筋膜枪 [W49黑五]": _p(
        "3C数码",
        "Deep-Tissue Portable Massage Gun",
        "黑五健身恢复刚需、肌肉酸痛痛点反差、静音马达演示",
        "Black Friday recovery staple, sore-muscle pain-point contrast, quiet motor demo",
        "竖屏 9:16",
        25,
        "120元/条",
        "4.2M 播放 · 黑五爆单",
        "https://www.tiktok.com/@recoverylab.us",
        "W49",
        "[W49黑五]",
    ),
    "宠物自动恒温循环饮水机 [W49黑五]": _p(
        "创意家居",
        "Pet Auto Thermostatic Circulating Water Fountain",
        "宠物饮水健康焦虑、循环活水特写、恒温指示灯仪式",
        "pet hydration anxiety beat, circulating water close-up, thermostatic LED ritual",
        "竖屏 9:16",
        24,
        "120元/条",
        "3.6M 播放 · 黑五爆单",
        "https://www.tiktok.com/@petwell.tech",
        "W49",
        "[W49黑五]",
    ),
    "双向磁吸户外露营氛围灯 [W49黑五]": _p(
        "户外车载",
        "Dual Magnetic Outdoor Camping Ambient Lantern",
        "帐篷内外磁吸快装、暖色氛围、黑五露营季爆款",
        "dual magnetic tent mount, warm ambient wash, Black Friday camping season hero",
        "竖屏 9:16",
        26,
        "120元/条",
        "2.9M 播放 · 黑五爆单",
        "https://www.tiktok.com/@campglow.us",
        "W49",
        "[W49黑五]",
    ),
    "多功能厨房空气炸锅烤箱一体机 [W49黑五]": _p(
        "创意家居",
        "Multi-Function Air Fryer Oven Combo",
        "油炸罪恶感对比、一键健康脆皮、家庭聚餐收尾定格",
        "greasy-guilt contrast cut, one-touch crisp finish, family feast packshot hold",
        "横屏 16:9",
        35,
        "1,000元/条",
        "5.1M 播放 · 黑五爆单",
        "https://www.tiktok.com/@kitchenwins.us",
        "W49",
        "[W49黑五]",
    ),
    # ===== W48 感恩季暖冬（4）=====
    "无水火焰香薰氛围加湿器 [W48暖冬]": _p(
        "创意家居",
        "Realistic Flame Aroma Diffuser & Night Light",
        "关灯点亮火苗奇观、精油滴落触感、壁炉式暖色氛围",
        "lights-out flame illusion ignition, essential-oil drop tactility, fireplace warm ambience",
        "横屏 16:9",
        30,
        "1,000元/条",
        "4.5M 播放",
        "https://www.tiktok.com/@cozyhome.finds",
        "W48",
        "[W48暖冬]",
    ),
    "石墨烯智能发热围巾 [W48暖冬]": _p(
        "时尚穿戴",
        "Graphene Smart Heated Scarf",
        "通勤冻手冻脖痛点、三档温控微距、暖冬街拍生活流",
        "commute cold-neck pain point, three-level heat macro, warm-winter street lifestyle",
        "竖屏 9:16",
        22,
        "120元/条",
        "2.7M 播放",
        "https://www.tiktok.com/@warmwear.tech",
        "W48",
        "[W48暖冬]",
    ),
    "降噪睡眠耳塞 Pro [W48暖冬]": _p(
        "美妆个护",
        "Noise-Blocking Sleep Earplugs Pro",
        "伴侣打鼾痛点、柔软硅胶贴合微距、清晨好眠对比",
        "partner snore friction beat, soft silicone seal macro, morning rested contrast",
        "竖屏 9:16",
        20,
        "120元/条",
        "3.3M 播放",
        "https://www.tiktok.com/@sleepquiet.us",
        "W48",
        "[W48暖冬]",
    ),
    "智能恒温电热毯盖毯 [W48暖冬]": _p(
        "创意家居",
        "Smart Thermostatic Heated Throw Blanket",
        "沙发夜猫子取暖、APP温控特写、感恩季礼物包装",
        "sofa night-owl warmth, app thermostat close-up, Thanksgiving gift wrap reveal",
        "竖屏 9:16",
        24,
        "120元/条",
        "2.2M 播放",
        "https://www.tiktok.com/@cozytech.home",
        "W48",
        "[W48暖冬]",
    ),
    # ===== W45~W47 Q4 科技/硬核户外（6）=====
    "xTool桌面便携高精度激光雕刻机 [W45-W47]": _p(
        "外贸机械",
        "Desktop High-Speed Laser Engraver & Cutter",
        "蓝紫激光极速烧蚀真皮、轻创业副业故事、金属火花微距奇观",
        "violet-blue laser leather burn path, maker side-hustle workflow, macro metallic spark trails",
        "横屏 16:9",
        35,
        "1,000元/条",
        "33.7W 粉丝",
        "https://www.tiktok.com/@xtoolofficial",
        "W45-W47",
        "[W45-W47科技]",
    ),
    "车载大功率应急启动电源 [W45-W47]": _p(
        "户外车载",
        "High-Power Car Jump Starter Power Bank",
        "路边抛锚急救反差、钳口火花安全演示、多接口充电极速",
        "roadside breakdown rescue contrast, clamp-spark safety demo, multi-port rapid charge",
        "竖屏 9:16",
        28,
        "120元/条",
        "2.6M 播放",
        "https://www.tiktok.com/@roadrescue.tech",
        "W45-W47",
        "[W45-W47户外]",
    ),
    "IPX7便携重低音户外挂扣蓝牙音箱 [W45-W47]": _p(
        "3C数码",
        "Rugged IPX7 Waterproof Outdoor Bluetooth Speaker",
        "水下浸泡暴力实测、低音震膜水花共振、户外战术挂扣",
        "submersion stress test, passive radiator water splash resonance, tactical carabiner mount",
        "横屏 16:9",
        40,
        "1,000元/条",
        "81.3W 粉丝",
        "https://www.tiktok.com/@ankercharging",
        "W45-W47",
        "[W45-W47户外]",
    ),
    "战术级头戴强光手电筒 [W45-W47]": _p(
        "户外车载",
        "Tactical Headlamp High-Lumen Flashlight",
        "黑夜搜救光束切割、一键爆闪警示、头盔磁吸改装",
        "night-search beam cut, one-tap strobe warning, helmet magnetic retrofit",
        "竖屏 9:16",
        22,
        "120元/条",
        "1.4M 播放",
        "https://www.tiktok.com/@trailgear.us",
        "W45-W47",
        "[W45-W47户外]",
    ),
    "太阳能折叠充电板套装 [W45-W47]": _p(
        "户外车载",
        "Foldable Solar Charging Panel Kit",
        "营地断电焦虑、阳光展开充电、功率数字跳动特写",
        "campsite power anxiety beat, sun-unfold charge deploy, wattage digits tick macro",
        "竖屏 9:16",
        26,
        "120元/条",
        "1.8M 播放",
        "https://www.tiktok.com/@offgrid.power",
        "W45-W47",
        "[W45-W47科技]",
    ),
    "工业级桌面3D打印机入门套装 [W45-W47]": _p(
        "外贸机械",
        "Desktop Entry Industrial 3D Printer Kit",
        "耗材熔丝微距、层积生长延时、创客副业叙事",
        "filament melt macro, layer-growth time-lapse, maker side-hustle narrative",
        "横屏 16:9",
        38,
        "1,000元/条",
        "980K 播放",
        "https://www.tiktok.com/@makerbench.us",
        "W45-W47",
        "[W45-W47科技]",
    ),
    # ===== W41~W44 秋季时尚/轻奢（6）=====
    "法式粉嫩浮雕手工穿戴甲 [W41-W44]": _p(
        "美妆个护",
        "Handmade 3D Embossed Press-on Nails",
        "粉嫩法式浮雕、珍珠链条微距质感、指尖轻叩解压触感",
        "Y2K 3D relief textures, pearl chain micro-detail, acoustic nail tapping tactility",
        "竖屏 9:16",
        25,
        "120元/条",
        "2.2M 播放",
        "https://www.tiktok.com/@pressonnailco",
        "W41-W44",
        "[W41-W44时尚]",
    ),
    "巴洛克天然淡水珍珠锁骨链 [W41-W44]": _p(
        "轻奢珠宝",
        "Baroque Freshwater Pearl Choker Necklace",
        "锁骨自然光影、925银扣极速反光、法式复古高级感",
        "collarbone natural speculars, 925 silver clasp flash, French vintage elegance",
        "竖屏 9:16",
        25,
        "120元/条",
        "1.5M 播放",
        "https://www.tiktok.com/@clausmagicus",
        "W41-W44",
        "[W41-W44轻奢]",
    ),
    "莫比乌斯环微镶锆石情侣对戒 [W41-W44]": _p(
        "轻奢珠宝",
        "Mobius Strip Zircon Inlaid Couple Rings",
        "恋人牵手特写、925银莫比乌斯扭转弧度、烛光下锆石闪点",
        "intertwined hands close-up, 925 silver Mobius twist, candlelit zircon sparkle points",
        "竖屏 9:16",
        22,
        "120元/条",
        "88W 播放",
        "https://www.tiktok.com/@jewelrylovers_us",
        "W41-W44",
        "[W41-W44轻奢]",
    ),
    "秋冬羊绒混纺贝雷帽 [W41-W44]": _p(
        "时尚穿戴",
        "Autumn Cashmere-Blend Beret Hat",
        "街拍侧颜轮廓、羊绒绒面微距、法式穿搭叠搭",
        "street-side profile silhouette, cashmere nap macro, French layering outfit flow",
        "竖屏 9:16",
        20,
        "120元/条",
        "1.3M 播放",
        "https://www.tiktok.com/@autumfit.paris",
        "W41-W44",
        "[W41-W44时尚]",
    ),
    "钛钢极简开口手镯套装 [W41-W44]": _p(
        "轻奢珠宝",
        "Minimal Titanium Open Cuff Bracelet Set",
        "叠戴金属碰撞声ASMR、肤色冷暖对比、日常通勤特写",
        "stacked metal clink ASMR, warm-cool skin contrast, daily commute close coverage",
        "竖屏 9:16",
        18,
        "120元/条",
        "960K 播放",
        "https://www.tiktok.com/@minimalmetal.us",
        "W41-W44",
        "[W41-W44轻奢]",
    ),
    "复古方形防蓝光眼镜 [W41-W44]": _p(
        "时尚穿戴",
        "Vintage Square Blue-Light Blocking Glasses",
        "屏幕疲劳痛点、镜片镀膜反光、穿搭知识分子气质",
        "screen-fatigue pain point, lens coating flare, intellectual outfit character",
        "竖屏 9:16",
        20,
        "120元/条",
        "1.9M 播放",
        "https://www.tiktok.com/@eyeframe.daily",
        "W41-W44",
        "[W41-W44时尚]",
    ),
}

# 短关键词才能稳定命中真实成片；完整内部英文型号名容易搜空或跑偏
BENCHMARK_QUERIES = {
    "便携智能恒温睫毛夹 [W50最新入库]": "heated eyelash curler",
    "车载无水冷雾香氛扩香器 [W50最新入库]": "car aroma diffuser",
    "折叠三合一磁吸旅行无线充": "3 in 1 magnetic wireless charger",
    "极光猫眼渐变闪粉穿戴甲套装": "cat eye press on nails",
    "棋盘格多功能触屏斜跨小手机包": "touchscreen crossbody phone purse",
    "全铝合金半导体挂脖无叶制冷风扇": "neck air conditioner fan",
    "磁吸车载手机支架 Pro": "magnetic car phone mount",
    "便携手持蒸汽挂烫机 Mini": "portable garment steamer",
    "智能可视黑头吸出仪": "blackhead vacuum extractor",
    "桌面迷你暖风机取暖器": "desktop space heater",
    "不锈钢冰球威士忌速冷套装": "whiskey ice spheres",
    "无线洁面仪声波刷头套装": "sonic facial cleansing brush",
    "深层便携筋膜枪 [W49黑五]": "massage gun",
    "宠物自动恒温循环饮水机 [W49黑五]": "pet water fountain",
    "双向磁吸户外露营氛围灯 [W49黑五]": "camping lantern magnetic",
    "多功能厨房空气炸锅烤箱一体机 [W49黑五]": "air fryer oven",
    "无水火焰香薰氛围加湿器 [W48暖冬]": "flame aroma diffuser",
    "石墨烯智能发热围巾 [W48暖冬]": "heated scarf",
    "降噪睡眠耳塞 Pro [W48暖冬]": "sleep earplugs",
    "智能恒温电热毯盖毯 [W48暖冬]": "heated blanket",
    "xTool桌面便携高精度激光雕刻机 [W45-W47]": "xtool laser engraver",
    "车载大功率应急启动电源 [W45-W47]": "car jump starter",
    "IPX7便携重低音户外挂扣蓝牙音箱 [W45-W47]": "waterproof outdoor bluetooth speaker",
    "战术级头戴强光手电筒 [W45-W47]": "headlamp flashlight",
    "太阳能折叠充电板套装 [W45-W47]": "foldable solar panel charger",
    "工业级桌面3D打印机入门套装 [W45-W47]": "desktop 3d printer",
    "法式粉嫩浮雕手工穿戴甲 [W41-W44]": "press on nails",
    "巴洛克天然淡水珍珠锁骨链 [W41-W44]": "baroque pearl necklace",
    "莫比乌斯环微镶锆石情侣对戒 [W41-W44]": "couple rings",
    "秋冬羊绒混纺贝雷帽 [W41-W44]": "cashmere beret",
    "钛钢极简开口手镯套装 [W41-W44]": "titanium cuff bracelet",
    "复古方形防蓝光眼镜 [W41-W44]": "blue light glasses",
}


def benchmark_query_for(name: str, data: dict) -> str:
    return BENCHMARK_QUERIES.get(name) or (data.get("英文名") or name)


# ---------- 工具函数 ----------
def init_product_store():

    """同步 v3.3 周次归档资产；保留用户快速录入的新品。"""
    catalog_ver = "v3.3.2-benchmark-short-query"
    user_added = {}
    if "products" in st.session_state and st.session_state.get("catalog_ver") == catalog_ver:
        # 增量补齐缺字段，并强制刷新对标视频检索链
        for name, base in DEFAULT_PRODUCTS.items():
            if name not in st.session_state.products:
                st.session_state.products[name] = dict(base)
            else:
                for field in (
                    "selling_points",
                    "标签",
                    "周次档",
                    "批次标识",
                ):
                    if field in base:
                        st.session_state.products[name][field] = base[field]
        for name, data in st.session_state.products.items():
            q = benchmark_query_for(name, data)
            if q:
                data["对标检索词"] = q
                data["对标链接"] = tiktok_video_search_url(q)
                data["YouTube对标"] = youtube_shorts_search_url(q)
                data["国内视频检索"] = bing_video_search_url(q)
        return

    if "products" in st.session_state:
        for name, data in st.session_state.products.items():
            if data.get("对标播放") == "新品录入" and name not in DEFAULT_PRODUCTS:
                user_added[name] = dict(data)
                user_added[name].setdefault("周次档", ACTIVE_WEEK)
                user_added[name].setdefault("批次标识", batch_tag_for_week(ACTIVE_WEEK))

    st.session_state.products = {k: dict(v) for k, v in DEFAULT_PRODUCTS.items()}
    st.session_state.products.update(user_added)
    for name, data in st.session_state.products.items():
        q = benchmark_query_for(name, data)
        if q:
            data["对标检索词"] = q
            data["对标链接"] = tiktok_video_search_url(q)
            data["YouTube对标"] = youtube_shorts_search_url(q)
            data["国内视频检索"] = bing_video_search_url(q)
    st.session_state.catalog_ver = catalog_ver


def count_by_week(products: dict, week_bucket: str) -> int:
    if week_bucket == "ALL":
        return len(products)
    return sum(1 for v in products.values() if v.get("周次档") == week_bucket)


def filter_products_by_week(products: dict, week_bucket: str) -> dict:
    if week_bucket == "ALL":
        return dict(products)
    return {k: v for k, v in products.items() if v.get("周次档") == week_bucket}


def batch_tag_for_week(week_bucket: str) -> str:
    return WEEK_BATCH_TAGS.get(week_bucket, WEEK_BATCH_TAGS["W50"])


def pricing_label(duration: int, aspect: str) -> str:
    if "16:9" in aspect or duration >= 35:
        return "1,000元/条"
    return "120元/条"


def build_benchmark_matrix(en_name: str) -> dict:
    q = quote(en_name.strip())
    tag = re.sub(r"[^A-Za-z0-9]", "", en_name)
    return {
        "TikTok 爆款视频流": tiktok_video_search_url(en_name),
        "YouTube Shorts 流": youtube_shorts_search_url(en_name),
        "国内可打开视频检索": bing_video_search_url(en_name),
        "Instagram Reels 流": f"https://www.instagram.com/explore/tags/{tag}/",
    }


def contains_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text or ""))


def to_english_directive(text: str, preset_map: dict) -> str:
    raw = (text or "").strip()
    if not raw:
        return ""
    if raw in preset_map:
        return preset_map[raw]
    for en in preset_map.values():
        if raw == en:
            return en
    if contains_cjk(raw):
        for zh, en in preset_map.items():
            zh_core = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9/]", "", zh)
            if zh_core and zh_core in raw.replace(" ", ""):
                return en
        # keep Latin / digits from brief, else generic English
        latin = re.sub(r"[\u4e00-\u9fff，。、；：！？【】（）]+", " ", raw).strip()
        latin = re.sub(r"\s+", " ", latin)
        if latin and len(latin) >= 4:
            return latin
        return "client-briefed product benefit demonstration as specified in production notes"
    return raw


def aspect_en(aspect: str) -> str:
    if "9:16" in aspect:
        return "9:16 vertical commerce delivery"
    if "16:9" in aspect:
        return "16:9 horizontal premium delivery"
    if "1:1" in aspect:
        return "1:1 square social delivery"
    return "standard delivery framing"


def model_suffix(model_name: str) -> str:
    return MODEL_ENGINES.get(model_name, MODEL_ENGINES[DEFAULT_MODEL])


def render_chip_grid(preset_map: dict, input_key: str, prefix: str, cols: int = 2):
    labels = list(preset_map.keys())
    for row_start in range(0, len(labels), cols):
        row = labels[row_start : row_start + cols]
        columns = st.columns(cols)
        for i, label in enumerate(row):
            with columns[i]:
                if st.button(label, key=f"{prefix}_chip_{row_start + i}", use_container_width=True):
                    st.session_state[input_key] = preset_map[label]
                    st.rerun()


def compile_deep_prompt(
    product_name: str,
    p_data: dict,
    style: str,
    hook_strategy: str,
    aspect: str,
    duration: int,
    custom_grade: str = "",
    custom_hook_action: str = "",
    model_name: str = DEFAULT_MODEL,
):
    """库内标的工业级分镜编译：纯英文 + 大模型语法对齐。"""
    en_name = p_data["英文名"]
    selling = p_data.get("selling_points") or "core product functionality, tactile material response"
    if contains_cjk(selling):
        selling = "core product functionality, tactile material response, practical demonstration clarity"

    hook_en = to_english_directive(custom_hook_action, HOOK_ACTION_PRESETS)
    grade_en = to_english_directive(custom_grade, GRADE_PRESETS)

    if hook_en:
        shot_1 = (
            f"Shot 1 [00:00-00:03, Opening Beat]: Practical on-set action for {en_name} — {hook_en}. "
            f"{OPTICAL_CORE}, locked-off then micro-push for urgency."
        )
    elif hook_strategy == "微距感官奇观 (Macro Wonder)":
        shot_1 = (
            f"Shot 1 [00:00-00:03, Opening Beat]: Extreme macro on {en_name} surface microstructure. "
            f"{OPTICAL_CORE}, snap push into tactile detail."
        )
    elif hook_strategy == "痛点反差暴力实测 (Pain-Point Disruption)":
        shot_1 = (
            f"Shot 1 [00:00-00:03, Opening Beat]: Hard cut from a messy real-world friction beat "
            f"straight into {en_name} solving it. Handheld 24mm practical coverage, {OPTICAL_CORE}."
        )
    elif hook_strategy == "ASMR 声学触觉 (Tactile ASMR)":
        shot_1 = (
            f"Shot 1 [00:00-00:03, Opening Beat]: Ultra-close tactile contact on {en_name}. "
            f"Fingers graze edges under soft Nordic diffusion. {OPTICAL_CORE}."
        )
    else:
        shot_1 = (
            f"Shot 1 [00:00-00:03, Opening Beat]: Low-angle product reveal of {en_name} on a graded workbench. "
            f"Volumetric practical rim, slow slider move. {OPTICAL_CORE}."
        )

    shot_2 = (
        f"Shot 2 [00:03-00:{min(duration, 15):02d}, Feature Demonstration]: Continuous tracking coverage of {en_name} "
        f"performing its core job ({selling}). Robotic slider / gimbal path, true material deformation. {OPTICAL_CORE}."
    )

    if style == "好莱坞商业电影 (Cinema Grade)":
        style_prompt = "editorial commercial grade, controlled rim separation, high-end contrast curve"
    elif style == "TikTok 原生真实实拍 (Native Practical)":
        style_prompt = "phone-native practical coverage, available window light, mild handheld micro-jitter"
    else:
        style_prompt = "macro probe perspective, soft diffused Nordic morning light, restrained contrast curve"

    if grade_en:
        style_prompt = f"{style_prompt}. Additional optical/color direction: {grade_en}"

    framing_prompt = (
        f"Delivery format {aspect_en(aspect)}. Target runtime {duration}s. "
        f"Model alignment: {model_suffix(model_name)}"
    )

    full_prompt = (
        f"{shot_1} {shot_2} Visual Grading: {style_prompt}. "
        f"Technical Delivery: {framing_prompt}"
    )
    return shot_1, shot_2, full_prompt


def compile_custom_four_shot(
    en_name: str,
    zh_name: str,
    category_label: str,
    selling_raw: str,
    mood_label: str,
    model_name: str,
    custom_scene: str = "",
    film_stock: str = "Kodak Vision3 250D (经典电影质感)",
    lighting_pref: str = "体积柔光与自然漫反射 (Volumetric Soft)",
):
    """模式 B：客户新产品 4 镜头 / 15 秒工业级脚本（含自由场景/胶片/光影）。"""
    selling = to_english_directive(selling_raw, {})
    if not selling:
        selling = "key benefit demonstration as briefed by client"

    mood = MOOD_MAP.get(
        mood_label,
        MOOD_MAP["好莱坞高级感 (Cinema Commercial Grade)"],
    )
    # 自由全定制：若无自定义场景，仍用 mood 骨架；有场景则场景优先驱动环境
    scene_en = to_english_directive(custom_scene, {})
    if mood_label.startswith("✨") and scene_en:
        mood = f"custom creative grade anchored to client environment brief ({scene_en})"
    elif scene_en:
        mood = f"{mood}; environment brief: {scene_en}"

    film_en = FILM_STOCK_MAP.get(
        film_stock,
        FILM_STOCK_MAP["Kodak Vision3 250D (经典电影质感)"],
    )
    light_en = LIGHTING_PREF_MAP.get(
        lighting_pref,
        LIGHTING_PREF_MAP["体积柔光与自然漫反射 (Volumetric Soft)"],
    )
    optical = f"{OPTICAL_CORE}, {film_en}, {light_en}"
    env_hook = scene_en or "controlled commercial environment with readable product silhouette"
    cat_en = CATEGORY_EN.get(category_label, "Consumer Product")
    align = model_suffix(model_name)

    shot_1 = (
        f"Shot 1 [00:00-00:03, Macro Hook / Pain Point]: Extreme opening hook for {en_name} "
        f"({cat_en}) inside {env_hook}. Establish the friction or macro curiosity beat tied to ({selling}). "
        f"Mood: {mood}. {optical}. {align}"
    )
    shot_2 = (
        f"Shot 2 [00:03-00:07, Mechanism / Product In Action]: Mechanism breakdown of {en_name} in action "
        f"within {env_hook}. Show working principle and tactile operation for ({selling}). "
        f"Smooth slider path, honest speculars. {optical}."
    )
    shot_3 = (
        f"Shot 3 [00:07-00:11, Sensory Experience / Emotional Payoff]: Human-product sensory resonance "
        f"for {en_name} in {env_hook}. Close coverage of user reaction and tactile payoff. "
        f"Mood grade: {mood}. {optical}."
    )
    shot_4 = (
        f"Shot 4 [00:11-00:15, Brand Packshot & CTA]: Clean commercial packshot of {en_name} with locked framing, "
        f"logo-safe negative space, and decisive CTA hold under {light_en}. "
        f"Color science: {film_en}. {optical}. "
        f"Target runtime 15s vertical commerce delivery. {align}"
    )
    full = f"{shot_1} {shot_2} {shot_3} {shot_4}"
    return shot_1, shot_2, shot_3, shot_4, full


def build_watermarked_excel(
    export_df: pd.DataFrame,
    sheet_name: str = "报价明细",
    batch_id: str = "2026-W50-Enterprise",
) -> bytes:
    """豆包结构导出 + 企业版权水印头尾（携带周次批次标识）。"""
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        start_row = 3
        export_df.to_excel(writer, index=False, sheet_name=sheet_name, startrow=start_row)
        ws = writer.sheets[sheet_name]

        header_font = Font(bold=True, color="00F2FE", size=12)
        sub_font = Font(color="94A3B8", size=10)
        warn_font = Font(color="F59E0B", size=9)

        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(1, export_df.shape[1]))
        ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max(1, export_df.shape[1]))
        ws["A1"] = "【灵希海外 × Winston AIGC Lab 联合研发】企业商业提案专用分镜表 · v3.3 PRO"
        ws["A1"].font = header_font
        ws["A1"].alignment = Alignment(horizontal="left", vertical="center")
        ws["A2"] = f"授权企业席位：LX-PRO-2026 · 项目批次：{batch_id}"
        ws["A2"].font = sub_font

        tail_row = start_row + 1 + len(export_df) + 2
        ws.merge_cells(start_row=tail_row, start_column=1, end_row=tail_row, end_column=max(1, export_df.shape[1]))
        ws.cell(
            row=tail_row,
            column=1,
            value="本提案采用工业级光学镜头物理编译算法，严禁未经授权复制转售。",
        ).font = warn_font

        ws.row_dimensions[1].height = 22
        ws.row_dimensions[2].height = 18

    return output.getvalue()


# ---------- 模式 C：黑盒成片流水线（前端不展示 Prompt） ----------
def _mode_c_model_profile(model_id: str, family: str, version: str, dialect: str, payload: dict = None) -> dict:
    return {
        "id": model_id,
        "family": family,
        "version": version,
        "dialect": dialect,
        "payload": dict(payload or {}),
    }


SEEDANCE_MODE_C_LABEL = "seedance-2.5 (企业专有主力视频模型)"
MODE_C_DEFAULT_ENDPOINT = "https://www.aicost.me/v1"

VIDEO_API_MODELS = {
    SEEDANCE_MODE_C_LABEL: _mode_c_model_profile(
        "seedance-2.5",
        "seedance",
        "2.5",
        "Seedance 2.5 dialect: enterprise primary image-to-video model, single-shot 5s or 10s commercial motion",
        {"model": "seedance-2.5"},
    ),
    "Kling 2.6 (快手可灵 · 最新高动态商业旗舰)": _mode_c_model_profile(
        "kling-v2-6",
        "kling",
        "2.6",
        "Kling 2.6 flagship dialect: latest high-dynamic commercial I2V, native motion continuity, cinematic temporal coherence",
        {"model_name": "kling-v2-6", "mode": "pro", "cfg_scale": 0.55, "quality": "flagship-high-dynamic"},
    ),
    "Kling 2.0 Pro (快手可灵 · 超清电影级多视角)": _mode_c_model_profile(
        "kling-v2-0-pro",
        "kling",
        "2.0-pro",
        "Kling 2.0 Pro dialect: ultra-clear cinematic multi-view camera language, Pro-mode subject lock",
        {"model_name": "kling-v2-0-pro", "mode": "pro", "cfg_scale": 0.5, "quality": "cinematic-multiview"},
    ),
    "Kling 1.5 Pro (快手可灵 · 高投产商业图生视频)": _mode_c_model_profile(
        "kling-v1-5-pro",
        "kling",
        "1.5-pro",
        "Kling 1.5 Pro dialect: high-ROI commercial image-to-video, stable product identity, paid-social pacing",
        {"model_name": "kling-v1-5", "mode": "pro", "cfg_scale": 0.5, "quality": "commercial-i2v"},
    ),
    "Kling 1.0 (快手可灵 · 经典稳定版)": _mode_c_model_profile(
        "kling-v1-0",
        "kling",
        "1.0",
        "Kling 1.0 dialect: classic stable I2V, conservative camera motion, identity-preserving product hold",
        {"model_name": "kling-v1", "mode": "std", "cfg_scale": 0.45, "quality": "classic-stable"},
    ),
    "Runway Gen-3 Alpha Turbo (好莱坞极速商业版)": _mode_c_model_profile(
        "runway-gen3-alpha-turbo",
        "runway",
        "gen3-alpha-turbo",
        "Runway Gen-3 Alpha Turbo dialect: high-speed Hollywood commercial motion, turbo inference cadence",
        {"model": "gen3a_turbo", "speed": "turbo"},
    ),
    "Runway Gen-3 Alpha (好莱坞电影级标准版)": _mode_c_model_profile(
        "runway-gen3-alpha",
        "runway",
        "gen3-alpha",
        "Runway Gen-3 Alpha dialect: standard Hollywood cinematic grade, controlled camera inertia",
        {"model": "gen3a", "speed": "standard"},
    ),
    "Minimax Video-01 Director (海螺 · 导演机位控制版)": _mode_c_model_profile(
        "minimax-video-01-director",
        "minimax",
        "video-01-director",
        "Minimax Video-01 Director dialect: director-level camera blocking, explicit shot-size control",
        {"model": "video-01-director", "camera_control": True},
    ),
    "Minimax Video-01 Live (海螺 · 高动态物理动作版)": _mode_c_model_profile(
        "minimax-video-01-live",
        "minimax",
        "video-01-live",
        "Minimax Video-01 Live dialect: high-dynamic physical action, live-motion continuity",
        {"model": "video-01-live", "motion": "high-dynamic"},
    ),
    "Vidu 2.0 (生数科技 · 多镜头超长运镜版)": _mode_c_model_profile(
        "vidu-2-0",
        "vidu",
        "2.0",
        "Vidu 2.0 dialect: multi-shot ultra-long camera travel, extended temporal span",
        {"model": "vidu-2.0", "multi_shot": True},
    ),
    "Vidu 1.5 (生数科技 · 高帧率商用版)": _mode_c_model_profile(
        "vidu-1-5",
        "vidu",
        "1.5",
        "Vidu 1.5 dialect: high-frame-rate commercial motion, crisp product edges",
        {"model": "vidu-1.5", "fps_profile": "high"},
    ),
    "Luma Dream Machine 2.0 (超真实光学景深)": _mode_c_model_profile(
        "luma-dream-machine-2-0",
        "luma",
        "2.0",
        "Luma Dream Machine 2.0 dialect: hyper-real optical depth of field and volumetric focus falloff",
        {"model": "ray-2", "version": "2.0"},
    ),
    "Luma Dream Machine 1.5 (物理反光渲染)": _mode_c_model_profile(
        "luma-dream-machine-1-5",
        "luma",
        "1.5",
        "Luma Dream Machine 1.5 dialect: physical reflection rendering on metal, glass, and liquid surfaces",
        {"model": "ray-1.6", "version": "1.5"},
    ),
    "OpenAI Sora Enterprise (官方商业对齐规范)": _mode_c_model_profile(
        "openai-sora-enterprise",
        "sora",
        "enterprise",
        "OpenAI Sora Enterprise dialect: official commercial alignment, brand-safe multimodal consistency",
        {"model": "sora-enterprise", "alignment": "commercial"},
    ),
    "Pika 2.0 Turbo (Pika Labs · 电商特效增强版)": _mode_c_model_profile(
        "pika-2-0-turbo",
        "pika",
        "2.0-turbo",
        "Pika 2.0 Turbo dialect: ecommerce VFX enhancement, turbo stylized product interaction",
        {"model": "pika-2.0-turbo", "vfx": "ecommerce"},
    ),
    "Aliyun Wanx 2.1 (阿里通义万相 · 跨境电商专有版)": _mode_c_model_profile(
        "aliyun-wanx-2-1",
        "wanx",
        "2.1",
        "Aliyun Wanx 2.1 dialect: cross-border ecommerce proprietary render, catalog-safe packshot language",
        {"model": "wanx2.1-i2v", "scene": "cross-border-ecommerce"},
    ),
    "Tencent Hunyuan Video 1.5 (腾讯混元 · 4K写实版)": _mode_c_model_profile(
        "tencent-hunyuan-video-1-5",
        "hunyuan",
        "1.5",
        "Tencent Hunyuan Video 1.5 dialect: 4K photoreal commercial texture, broadcast-safe lighting",
        {"model": "hunyuan-video-1.5", "resolution": "4k"},
    ),
    "PixVerse V3.5 (爱诗科技 · 4K电商商业运镜)": _mode_c_model_profile(
        "pixverse-v3-5",
        "pixverse",
        "3.5",
        "PixVerse V3.5 dialect: 4K ecommerce commercial camera moves, product-hero framing",
        {"model": "v3.5", "resolution": "4k"},
    ),
    "Google Veo (DeepMind · 超长连贯性渲染)": _mode_c_model_profile(
        "google-veo",
        "veo",
        "veo",
        "Google Veo dialect: ultra-long temporal coherence, DeepMind cinematic continuity",
        {"model": "veo", "coherence": "long-form"},
    ),
}


def resolve_mode_c_model(model_label: str) -> dict:
    profile = VIDEO_API_MODELS.get(model_label)
    if isinstance(profile, dict) and profile.get("id"):
        resolved = dict(profile)
        resolved["label"] = model_label
        return resolved
    remote_id = (model_label or "").strip()
    if remote_id:
        return {
            "id": remote_id,
            "label": remote_id,
            "family": "aicost",
            "version": remote_id,
            "dialect": f"AICost gateway model {remote_id}: pass the marketplace model id unchanged",
            "payload": {},
        }
    resolved = dict(VIDEO_API_MODELS[SEEDANCE_MODE_C_LABEL])
    resolved["label"] = SEEDANCE_MODE_C_LABEL
    return resolved


def _clean_gateway_input(value: str) -> str:
    """去掉首尾空白、换行，以及粘贴时夹带的回车。"""
    return re.sub(r"[\r\n\t]+", "", value or "").strip()


def _clean_api_key(value: str) -> str:
    """API Key 不允许夹带空格或换行，避免 Bearer 头被污染后返回 401。"""
    return "".join(_clean_gateway_input(value).split())


def normalize_aicost_base(endpoint: str) -> str:
    base = _clean_gateway_input(endpoint).rstrip("/")
    if not base:
        return ""
    for suffix in ("/videos/generations", "/video/generations", "/videos", "/models"):
        if base.endswith(suffix):
            base = base[: -len(suffix)].rstrip("/")
    if not base.endswith("/v1"):
        base = f"{base}/v1"
    return base


def _swap_aicost_host(base: str) -> str:
    host_base = normalize_aicost_base(base)
    if "://www.aicost.me" in host_base:
        return host_base.replace("://www.aicost.me", "://api.aicost.me", 1)
    if "://api.aicost.me" in host_base:
        return host_base.replace("://api.aicost.me", "://www.aicost.me", 1)
    if "://aicost.me" in host_base:
        return host_base.replace("://aicost.me", "://api.aicost.me", 1)
    return ""


def aicost_candidate_bases(endpoint: str, preferred_base: str = "") -> list:
    bases = []
    for raw in (preferred_base, endpoint):
        base = normalize_aicost_base(raw)
        if base and base not in bases:
            bases.append(base)
        swapped = _swap_aicost_host(base)
        if swapped and swapped not in bases:
            bases.append(swapped)
    return bases


def _mask_secret(value: str) -> str:
    raw = (value or "").strip()
    if len(raw) <= 8:
        return "***"
    return f"{raw[:4]}...{raw[-4:]}"


def _redact_headers(headers: dict) -> dict:
    safe = dict(headers or {})
    auth = str(safe.get("Authorization") or "")
    if auth.lower().startswith("bearer "):
        safe["Authorization"] = f"Bearer {_mask_secret(auth[7:])}"
    elif auth:
        safe["Authorization"] = "***"
    return safe


def _truncate_payload_for_log(payload: dict) -> dict:
    logged = {}
    for key, value in (payload or {}).items():
        if isinstance(value, str) and (value.startswith("data:") or len(value) > 240):
            logged[key] = f"{value[:48]}...<truncated {len(value)} chars>"
        elif isinstance(value, list):
            logged[key] = [
                (f"{item[:48]}...<truncated {len(item)} chars>" if isinstance(item, str) and len(item) > 120 else item)
                for item in value
            ]
        else:
            logged[key] = value
    return logged


def append_mode_c_gateway_log(event: dict):
    logs = st.session_state.setdefault("mode_c_gateway_logs", [])
    logs.append(event)
    st.session_state.mode_c_gateway_logs = logs[-80:]
    write_ops_event(event)


def mode_c_ops_unlocked() -> bool:
    expected = os.environ.get("LINGXI_OPS_CODE", "LX-OPS-2026")
    typed = _clean_gateway_input(st.session_state.get("mode_c_ops_code", ""))
    return bool(typed) and typed == expected


def render_mode_c_ops_panel():
    if str(st.query_params.get("ops", "")).strip() != "1":
        return
    st.markdown("#### 内部调试台 / Internal Console")
    st.caption("此页只给内部查看。This page is not shown on the customer link.")
    st.text_input("内部调试码 / Internal code", type="password", key="mode_c_ops_code")
    if not mode_c_ops_unlocked():
        st.warning("请输入内部调试码。Enter the internal code.")
        return
    events = st.session_state.get("mode_c_gateway_logs") or read_ops_events(120)
    if not events:
        st.info("还没有内部日志。No internal logs yet.")
    else:
        st.json(events)


def _parse_aicost_model_ids(data) -> list:
    rows = []
    if isinstance(data, dict):
        rows = data.get("data") or data.get("models") or []
    elif isinstance(data, list):
        rows = data
    model_ids = []
    for item in rows:
        if isinstance(item, dict):
            mid = item.get("id") or item.get("model") or item.get("name")
            if mid:
                model_ids.append(str(mid).strip())
        elif isinstance(item, str) and item.strip():
            model_ids.append(item.strip())
    uniq = []
    seen = set()
    for mid in model_ids:
        if mid and mid not in seen:
            uniq.append(mid)
            seen.add(mid)
    return uniq


def fetch_aicost_model_ids(endpoint: str, api_key: str) -> dict:
    clean_key = _clean_api_key(api_key)
    headers = {
        "Authorization": f"Bearer {clean_key}",
        "Content-Type": "application/json",
    }
    bases = aicost_candidate_bases(endpoint)
    attempts = []
    last_log = {
        "action": "GET /models",
        "url": "",
        "headers": _redact_headers(headers),
    }
    last_error = "未配置可用网关"
    status_codes = []

    for idx, base in enumerate(bases):
        url = f"{base}/models"
        log = {
            "action": "GET /models",
            "url": url,
            "headers": _redact_headers(headers),
            "attempt": idx + 1,
            "base": base,
        }
        try:
            resp = requests.get(url, headers=headers, timeout=20)
            log["status_code"] = resp.status_code
            log["response_text"] = resp.text or ""
            try:
                data = resp.json()
            except Exception:
                data = {"raw_text": (resp.text or "")[:4000]}
            log["response"] = data
            attempts.append(log)
            last_log = log
            status_codes.append(resp.status_code)
            if resp.status_code < 400:
                models = _parse_aicost_model_ids(data)
                if models:
                    return {
                        "ok": True,
                        "models": models,
                        "log": log,
                        "attempts": attempts,
                        "base": base,
                        "error": "",
                        "status_codes": status_codes,
                        "both_unauthorized": False,
                    }
                last_error = "网关已连通，但未解析到模型 ID"
                continue
            last_error = f"HTTP {resp.status_code}"
            # 401/404 时继续尝试备用域名；其它错误也记录后继续容错
            if resp.status_code not in {401, 404} and idx == 0 and len(bases) == 1:
                break
        except Exception as exc:
            log["error"] = f"{type(exc).__name__}: {exc}"
            log["response_text"] = log["error"]
            attempts.append(log)
            last_log = log
            last_error = log["error"]

    both_unauthorized = len(status_codes) >= 2 and all(code == 401 for code in status_codes)
    if len(bases) < 2:
        both_unauthorized = status_codes == [401]
    return {
        "ok": False,
        "models": [],
        "log": last_log,
        "attempts": attempts,
        "base": "",
        "error": last_error,
        "status_codes": status_codes,
        "both_unauthorized": both_unauthorized,
    }

MODE_C_MODELS_URL = "https://www.aicost.me/v1/models"


def fetch_aicost_gateway_models(api_key: str) -> dict:
    """按客户技术要求，用填入的 API Key 拉取网关实际可用模型。"""
    headers = {
        "Authorization": f"Bearer {(api_key or '').strip()}",
    }
    try:
        resp = requests.get(MODE_C_MODELS_URL, headers=headers, timeout=20)
    except Exception as exc:
        return {
            "ok": False,
            "status_code": None,
            "text": f"{type(exc).__name__}: {exc}",
            "models": [],
        }
    response_text = resp.text or ""
    if resp.status_code == 200:
        try:
            models = [m["id"] for m in resp.json().get("data", [])]
        except Exception:
            return {
                "ok": False,
                "status_code": 200,
                "text": response_text,
                "models": [],
            }
        cleaned = []
        seen = set()
        for model_id in models:
            mid = str(model_id).strip()
            if mid and mid not in seen:
                cleaned.append(mid)
                seen.add(mid)
        return {
            "ok": bool(cleaned),
            "status_code": 200,
            "text": response_text,
            "models": cleaned,
        }
    return {
        "ok": False,
        "status_code": resp.status_code,
        "text": response_text,
        "models": [],
    }


MODE_C_DURATION_PRESETS = [
    "🎬 15 秒短视频精品广告 (4 组分镜时序拼接 · TikTok/Reels 高投产)",
    "🎬 30 秒深度种草解说 (8 组分镜时序拼接 · 痛点挖掘+背书)",
    "🎬 60 秒 / 1分钟完整全案 (15 组分镜时序级联 · 独立站/产品详情)",
    "🎬 120 秒 / 2分钟品牌微电影 (24 组分镜长篇故事 · YouTube/众筹大片)",
]
MODE_C_PRESET_SECONDS = {
    MODE_C_DURATION_PRESETS[0]: 15,
    MODE_C_DURATION_PRESETS[1]: 30,
    MODE_C_DURATION_PRESETS[2]: 60,
    MODE_C_DURATION_PRESETS[3]: 120,
}
MODE_C_SHOT_PLAN = {
    15: 4,
    30: 8,
    45: 12,
    60: 15,
    75: 17,
    90: 20,
    105: 22,
    120: 24,
}
MODE_C_SHOT_BEATS = [
    "hero packshot open with controlled slow push-in",
    "extreme macro pass across material grain and specular edges",
    "orbital rim-light wrap around the product silhouette",
    "lifestyle hand-in-frame practical use beat",
    "low-angle prestige pedestal move with volumetric shafts",
    "top-down commercial flat-lay transition into three-quarter view",
    "pain-point close-up then confident product resolution",
    "social-proof endorsement tableau with clean negative space",
    "feature explainer insert with precise mechanical detail",
    "environment establishing shot that relocates the hero product",
    "reflection and refraction study on glass, metal, or liquid surfaces",
    "kinetic whip-pan into a locked-off commercial beauty frame",
    "before-after match cut emphasizing the core benefit",
    "handheld native UGC texture with honest material response",
    "crane-down reveal from logo-safe sky into the product body",
    "split-second impact beat then settle into brand lockup framing",
    "detail montage of accessories, ports, textures, and finish",
    "emotional close portrait interaction without covering the SKU",
    "architectural wide that keeps the product as the vanishing-point anchor",
    "slow-motion particle, steam, or fabric response around the product",
    "comparison lineup with the hero SKU remaining sharpest",
    "CTA end-card approach with centered packshot and safe margins",
    "night-to-day lighting continuity pass across the same hero angle",
    "final seamless loop-ready beauty hold for paid social delivery",
]

MODE_C_VARIANTS = [
    ("A", "成片变体 #A (微距推轨镜头)"),
    ("B", "成片变体 #B (环绕光影运镜)"),
    ("C", "成片变体 #C (生活流真实交互)"),
]


def _product_en_token(product_name: str) -> str:
    raw = (product_name or "").strip()
    if "/" in raw:
        tail = raw.split("/")[-1].strip()
        if tail and not contains_cjk(tail):
            return tail
    latin = re.sub(r"[\u4e00-\u9fff，。、；：！？【】（）]+", " ", raw)
    latin = re.sub(r"\s+", " ", latin).strip(" /-")
    return latin or "featured consumer product"


def clamp_mode_c_duration(duration: int) -> int:
    value = int(duration or 15)
    value = max(15, min(120, value))
    stepped = int(round(value / 15.0) * 15)
    return max(15, min(120, stepped))


def shot_count_for_duration(duration: int) -> int:
    seconds = clamp_mode_c_duration(duration)
    if seconds in MODE_C_SHOT_PLAN:
        return MODE_C_SHOT_PLAN[seconds]
    return max(4, int(round(seconds / 5.0)))


def _compile_hidden_shot_timeline(duration: int, variant_code: str) -> str:
    n_shots = shot_count_for_duration(duration)
    seconds = clamp_mode_c_duration(duration)
    beats = []
    for idx in range(n_shots):
        beat = MODE_C_SHOT_BEATS[idx % len(MODE_C_SHOT_BEATS)]
        start = round(idx * seconds / n_shots, 2)
        end = round((idx + 1) * seconds / n_shots, 2)
        beats.append(
            f"Shot {idx + 1}/{n_shots} [{start:.2f}s-{end:.2f}s]: {beat}, "
            f"variant {variant_code} continuity lock, seamless match-cut"
        )
    return " || ".join(beats)


def _blackbox_variant_directives(
    product_name: str,
    duration: int,
    aspect: str,
    n_variants: int,
    model_label: str = "",
) -> list:
    """后台静默组装多镜头时序指令；返回值仅供 API 调度，禁止回传前端展示。"""
    en_name = _product_en_token(product_name)
    seconds = clamp_mode_c_duration(duration)
    n_shots = shot_count_for_duration(seconds)
    profile = resolve_mode_c_model(model_label)
    dialect = profile.get("dialect") or ""
    model_id = profile.get("id") or "kling-v2-6"
    optical = (
        "Shot on Arri Alexa LF, 35mm anamorphic lens, T1.8 shallow depth of field, "
        "Kodak Vision3 250D color science, subtle organic film grain, volumetric lighting"
    )
    aspect_txt = "9:16 vertical TikTok/Reels framing" if "9:16" in aspect else "16:9 horizontal YouTube/DTC framing"
    packs = [
        (
            "A",
            f"Image-to-video of {en_name}. Variant A master: {n_shots}-shot commercial timeline, "
            f"extreme macro push-in language with seamless multi-shot concatenation. {optical}. "
            f"{aspect_txt}. Target runtime {seconds}s. Dispatch model {model_id}. {dialect}. "
            f"Timeline: {_compile_hidden_shot_timeline(seconds, 'A')}",
        ),
        (
            "B",
            f"Image-to-video of {en_name}. Variant B master: {n_shots}-shot commercial timeline, "
            f"orbital camera move with traveling rim light and seamless multi-shot concatenation. {optical}. "
            f"{aspect_txt}. Target runtime {seconds}s. Dispatch model {model_id}. {dialect}. "
            f"Timeline: {_compile_hidden_shot_timeline(seconds, 'B')}",
        ),
        (
            "C",
            f"Image-to-video of {en_name}. Variant C master: {n_shots}-shot commercial timeline, "
            f"native lifestyle interaction with seamless multi-shot concatenation. {optical}. "
            f"{aspect_txt}. Target runtime {seconds}s. Dispatch model {model_id}. {dialect}. "
            f"Timeline: {_compile_hidden_shot_timeline(seconds, 'C')}",
        ),
    ]
    return packs[: max(2, min(3, int(n_variants)))]


def _image_to_data_url(image_bytes: bytes, mime: str = "image/png") -> str:
    b64 = base64.b64encode(image_bytes).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _guess_mime(filename: str) -> str:
    lower = (filename or "").lower()
    if lower.endswith(".jpg") or lower.endswith(".jpeg"):
        return "image/jpeg"
    if lower.endswith(".webp"):
        return "image/webp"
    return "image/png"


def _extract_nested_value(payload, keys):
    stack = [payload]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            for k, v in cur.items():
                if str(k).lower() in keys and v:
                    return v
                stack.append(v)
        elif isinstance(cur, list):
            stack.extend(cur)
    return None


def _download_video_bytes(url: str, timeout: int = 45) -> bytes:
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    return resp.content


def _aicost_headers(api_key: str) -> dict:
    return {
        "Authorization": f"Bearer {_clean_gateway_input(api_key)}",
        "Content-Type": "application/json",
    }


def _aicost_seconds(duration: int, model_id: str) -> int:
    """按官网文档传 seconds；Seedance2.5 支持 1-30 秒。"""
    try:
        seconds = int(duration)
    except (TypeError, ValueError):
        seconds = 6
    seconds = max(1, seconds)
    model = (model_id or "").lower()
    if "minimax" in model or "hailuo" in model or "h3" in model:
        return min(15, max(5, seconds))
    if "wan3" in model or "wan-3" in model:
        return min(30, max(4, seconds))
    if "seedance" in model:
        return min(30, max(1, seconds))
    return min(30, seconds)


def _aicost_resolution(model_id: str) -> str:
    model = (model_id or "").lower()
    for token, value in (
        ("1440p", "1440P"),
        ("1080p", "1080p"),
        ("720p", "720p"),
        ("480p", "480p"),
        ("2k", "2k"),
        ("1k", "1k"),
    ):
        if token in model:
            return value
    return "720p"


def _extract_task_id(payload) -> str:
    if isinstance(payload, dict):
        for key in ("task_id", "id", "job_id", "generation_id"):
            value = payload.get(key)
            if value:
                return str(value)
    task_id = _extract_nested_value(payload, {"task_id", "id", "job_id", "generation_id"})
    return str(task_id) if task_id else ""


def _extract_video_url(payload) -> str:
    video_url = _extract_nested_value(
        payload, {"video_url", "url", "output_url", "download_url", "result_url", "video", "mp4_url"}
    )
    if isinstance(video_url, str) and video_url.startswith("http"):
        return video_url
    stack = [payload]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            stack.extend(cur.values())
        elif isinstance(cur, list):
            stack.extend(cur)
        elif isinstance(cur, str) and cur.startswith("http") and (".mp4" in cur.lower() or "video" in cur.lower()):
            return cur
    return ""


def _download_aicost_video(base: str, task_id: str, headers: dict, video_url: str = "") -> bytes:
    if video_url:
        try:
            return _download_video_bytes(video_url, timeout=60)
        except Exception:
            authed = requests.get(video_url, headers=headers, timeout=60)
            authed.raise_for_status()
            return authed.content
    content_url = f"{base}/videos/{task_id}/content"
    resp = requests.get(content_url, headers=headers, timeout=180)
    resp.raise_for_status()
    return resp.content


def _public_browser_video_url(url: str) -> str:
    """Return a result URL the browser can open directly, without the API key."""
    clean = (url or "").strip()
    if not clean.startswith("http"):
        return ""
    lowered = clean.lower().rstrip("/")
    if "/videos/" in lowered and lowered.endswith("/content"):
        return ""
    try:
        resp = requests.get(
            clean,
            timeout=12,
            stream=True,
            allow_redirects=True,
            headers={"Range": "bytes=0-0"},
        )
        status = resp.status_code
        ctype = (resp.headers.get("Content-Type") or "").lower()
        resp.close()
        if status not in (200, 206):
            return ""
        if "json" in ctype or "text/html" in ctype or "text/plain" in ctype:
            return ""
        return clean
    except Exception:
        return ""


def _submit_i2v_job(
    endpoint: str,
    api_key: str,
    model_profile: dict,
    image_bytes: bytes,
    mime: str,
    directive: str,
    duration: int,
    aspect: str,
) -> dict:
    headers = _aicost_headers(api_key)
    profile = model_profile if isinstance(model_profile, dict) else resolve_mode_c_model(str(model_profile or ""))
    model_id = _clean_gateway_input(profile.get("id") or "seedance2.5")
    image_data_url = _image_to_data_url(image_bytes, mime)
    model_lower = model_id.lower()
    payload = {
        "model": model_id,
        "prompt": directive,
        "seconds": _aicost_seconds(duration, model_id),
        "aspect_ratio": "9:16" if "竖屏" in aspect else "16:9",
        "resolution": _aicost_resolution(model_id),
    }
    if "minimax" in model_lower or "hailuo" in model_lower or model_lower.startswith("h3") or "-h3" in model_lower:
        payload["reference_images"] = [image_data_url]
    else:
        payload["images"] = [image_data_url]
    base = normalize_aicost_base(endpoint) or _clean_gateway_input(endpoint).rstrip("/")
    url = f"{base.rstrip('/')}/videos"
    logs = []
    log = {
        "action": "POST /v1/videos",
        "url": url,
        "headers": _redact_headers(headers),
        "payload": _truncate_payload_for_log(payload),
        "base": base,
    }
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=60)
        log["status_code"] = resp.status_code
        log["response_text"] = (resp.text or "")[:4000]
        ctype = (resp.headers.get("Content-Type") or "").lower()
        if "video/" in ctype or "octet-stream" in ctype:
            log["response"] = {"binary_video": True, "bytes": len(resp.content)}
            logs.append(log)
            return {
                "status": "done",
                "video_bytes": resp.content,
                "video_url": "",
                "logs": logs,
            }
        try:
            data = resp.json()
        except Exception:
            data = {"raw_text": (resp.text or "")[:2000]}
        log["response"] = data
        logs.append(log)
        if resp.status_code >= 400:
            raise RuntimeError(f"{url} -> HTTP {resp.status_code}: {(resp.text or '')[:800]}")
        video_url = _extract_video_url(data)
        task_id = _extract_task_id(data)
        if video_url:
            return {
                "status": "done",
                "video_bytes": _download_aicost_video(base, task_id, headers, video_url),
                "video_url": video_url,
                "logs": logs,
            }
        if task_id:
            return {
                "status": "queued",
                "task_id": str(task_id),
                "poll_base": base,
                "headers": headers,
                "logs": logs,
            }
        raise RuntimeError(f"{url} -> accepted without task id: {(resp.text or '')[:500]}")
    except RuntimeError:
        raise
    except Exception as exc:
        log["error"] = f"{type(exc).__name__}: {exc}"
        log["response_text"] = log["error"]
        logs.append(log)
        raise RuntimeError(f"{url} -> {type(exc).__name__}: {exc}") from exc


def _poll_i2v_job(job: dict, timeout_s: int = 900, interval_s: float = 3.0, progress_cb=None) -> dict:
    task_id = job["task_id"]
    base = (job.get("poll_base") or "").rstrip("/")
    headers = job["headers"]
    url = f"{base}/videos/{task_id}"
    logs = list(job.get("logs") or [])
    deadline = time.time() + timeout_s
    missing_hits = 0
    last_status = ""
    last_progress = None
    last_poll_log = None

    def _remember_poll(log: dict, status: str):
        nonlocal last_poll_log, last_status
        if status != last_status or not logs or logs[-1].get("action") != "GET /v1/videos/{task_id}":
            logs.append(log)
        else:
            last_poll_log = log
        last_status = status or last_status

    while time.time() < deadline:
        log = {
            "action": "GET /v1/videos/{task_id}",
            "url": url,
            "headers": _redact_headers(headers),
        }
        try:
            resp = requests.get(url, headers=headers, timeout=20)
            log["status_code"] = resp.status_code
            log["response_text"] = (resp.text or "")[:4000]
            try:
                data = resp.json()
            except Exception:
                data = {"raw_text": (resp.text or "")[:2000]}
            log["response"] = data
            if resp.status_code == 404:
                logs.append(log)
                missing_hits += 1
                if missing_hits >= 3:
                    raise RuntimeError(f"{url} -> HTTP 404: {(resp.text or '')[:500]}")
            elif resp.status_code >= 400:
                logs.append(log)
                raise RuntimeError(f"{url} -> HTTP {resp.status_code}: {(resp.text or '')[:500]}")
            else:
                missing_hits = 0
                status = ""
                if isinstance(data, dict):
                    status = str(data.get("status") or data.get("state") or data.get("task_status") or "").strip().lower()
                if not status:
                    status = str(_extract_nested_value(data, {"status", "state", "task_status"}) or "").strip().lower()
                if isinstance(data, dict):
                    last_progress = data.get("progress")
                    nested = data.get("data")
                    if last_progress is None and isinstance(nested, dict):
                        last_progress = nested.get("progress")
                video_url = ""
                if isinstance(data, dict):
                    for key in ("result_url", "video_url", "url", "download_url", "output_url"):
                        candidate = data.get(key)
                        if isinstance(candidate, str) and candidate.startswith("http"):
                            video_url = candidate
                            break
                    nested = data.get("data")
                    if not video_url and isinstance(nested, dict):
                        for key in ("result_url", "video_url", "url", "download_url", "output_url"):
                            candidate = nested.get(key)
                            if isinstance(candidate, str) and candidate.startswith("http"):
                                video_url = candidate
                                break
                if not video_url:
                    video_url = _extract_video_url(data)
                _remember_poll(log, status)
                if progress_cb:
                    progress_cb(status or "polling", last_progress)
                if status in {"failed", "error", "canceled", "cancelled", "failure"}:
                    raise RuntimeError(
                        str(
                            _extract_nested_value(data, {"fail_reason", "error_message", "error", "message"})
                            or "remote task failed"
                        )
                    )
                if status in {"succeeded", "completed", "success"}:
                    video_bytes = _download_aicost_video(base, task_id, headers, video_url)
                    logs.append(
                        {
                            "action": "GET /v1/videos/{task_id}/content",
                            "url": video_url or f"{base}/videos/{task_id}/content",
                            "headers": _redact_headers(headers),
                            "bytes": len(video_bytes),
                            "response_text": f"downloaded {len(video_bytes)} bytes",
                        }
                    )
                    return {"video_bytes": video_bytes, "video_url": video_url, "logs": logs}
        except RuntimeError:
            raise
        except Exception as exc:
            log["error"] = f"{type(exc).__name__}: {exc}"
            log["response_text"] = log["error"]
            logs.append(log)
        time.sleep(interval_s)
    if last_poll_log and (not logs or logs[-1] is not last_poll_log):
        logs.append(last_poll_log)
    raise RuntimeError(
        f"poll timeout after {timeout_s}s; task_id={task_id}; last status={last_status or 'unknown'}; progress={last_progress}"
    )


def _fit_cover(img: Image.Image, width: int, height: int) -> Image.Image:
    src = img.convert("RGB")
    scale = max(width / src.width, height / src.height)
    nw, nh = max(1, int(src.width * scale)), max(1, int(src.height * scale))
    src = src.resize((nw, nh), Image.Resampling.LANCZOS)
    left = max(0, (nw - width) // 2)
    top = max(0, (nh - height) // 2)
    return src.crop((left, top, left + width, top + height))


def _sandbox_fps(duration: int) -> int:
    seconds = clamp_mode_c_duration(duration)
    if seconds <= 30:
        return 8
    if seconds <= 60:
        return 6
    return 4


def render_sandbox_variant_mp4(image_bytes: bytes, variant_code: str, duration: int, aspect: str) -> bytes:
    """沙盒演示：基于上传产品图按多镜头时序拼接差异化运镜样片（不展示编译指令）。"""
    import numpy as np

    src = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    if "9:16" in aspect:
        out_w, out_h = 544, 960  # divisible by 16 for H.264
    else:
        out_w, out_h = 960, 544
    seconds = clamp_mode_c_duration(duration)
    n_shots = shot_count_for_duration(seconds)
    fps = _sandbox_fps(seconds)
    n_frames = max(fps * seconds, fps * 3)
    frames = []
    for i in range(n_frames):
        t = i / max(n_frames - 1, 1)
        shot_idx = min(n_shots - 1, int(t * n_shots))
        local_t = (t * n_shots) - shot_idx
        if variant_code == "A":
            zoom = 1.00 + 0.10 * shot_idx / max(n_shots - 1, 1) + 0.18 * local_t
            pan_x, pan_y = 0.50, 0.48 - 0.04 * local_t
            bright = 1.00 + 0.06 * local_t
        elif variant_code == "B":
            zoom = 1.10 + 0.05 * abs(0.5 - local_t)
            pan_x = 0.36 + 0.28 * ((shot_idx % 2) * 0.35 + local_t * 0.65)
            pan_y = 0.50
            bright = 0.96 + 0.10 * abs(0.5 - local_t) * 2
        else:
            zoom = 1.04 + 0.08 * local_t
            pan_x = 0.48 + 0.08 * local_t + 0.03 * (shot_idx % 3)
            pan_y = 0.54 - 0.08 * local_t
            bright = 1.02
        canvas_w = int(out_w * zoom)
        canvas_h = int(out_h * zoom)
        covered = _fit_cover(src, canvas_w, canvas_h)
        left = int((canvas_w - out_w) * pan_x)
        top = int((canvas_h - out_h) * pan_y)
        left = min(max(0, left), max(0, canvas_w - out_w))
        top = min(max(0, top), max(0, canvas_h - out_h))
        frame = covered.crop((left, top, left + out_w, top + out_h))
        frame = ImageEnhance.Brightness(frame).enhance(bright)
        frames.append(np.asarray(frame))

    fd, path = tempfile.mkstemp(suffix=".mp4")
    os.close(fd)
    try:
        try:
            import imageio.v2 as imageio

            imageio.mimsave(
                path,
                frames,
                fps=fps,
                codec="libx264",
                quality=7,
                macro_block_size=16,
            )
        except Exception:
            # 极端环境下退回逐帧 GIF，再由调用方兜底；优先保证有可播放文件
            gif_path = path.replace(".mp4", ".gif")
            pil_frames = [Image.fromarray(f) for f in frames]
            pil_frames[0].save(
                gif_path,
                save_all=True,
                append_images=pil_frames[1:],
                duration=int(1000 / fps),
                loop=0,
            )
            with open(gif_path, "rb") as gf:
                data = gf.read()
            try:
                os.remove(gif_path)
            except OSError:
                pass
            return data
        with open(path, "rb") as f:
            return f.read()
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def run_mode_c_pipeline(
    image_bytes: bytes,
    filename: str,
    product_name: str,
    duration: int,
    aspect: str,
    n_variants: int,
    endpoint: str,
    api_key: str,
    model_label: str,
    progress_cb=None,
) -> dict:
    duration = clamp_mode_c_duration(duration)
    shot_count = shot_count_for_duration(duration)
    model_profile = resolve_mode_c_model(model_label)
    directives = _blackbox_variant_directives(
        product_name, duration, aspect, n_variants, model_label=model_profile.get("label") or model_label
    )
    mime = _guess_mime(filename)
    use_live = bool(_clean_gateway_input(endpoint) and _clean_gateway_input(api_key))
    results = []
    live_ok = 0

    def _one(item):
        code, directive = item
        label = dict(MODE_C_VARIANTS)[code]
        if use_live:
            logs = []
            try:
                job = _submit_i2v_job(
                    _clean_gateway_input(endpoint),
                    _clean_gateway_input(api_key),
                    model_profile,
                    image_bytes,
                    mime,
                    directive,
                    duration,
                    aspect,
                )
                logs.extend(job.get("logs") or [])
                video_url = job.get("video_url") or ""
                if job.get("status") == "queued":
                    polled = _poll_i2v_job(job, timeout_s=900, interval_s=3.0)
                    video_bytes = polled["video_bytes"]
                    video_url = polled.get("video_url") or video_url
                    logs = polled.get("logs") or logs
                else:
                    video_bytes = job["video_bytes"]
                return {
                    "code": code,
                    "label": label,
                    "video_bytes": video_bytes,
                    "video_url": video_url,
                    "public_url": _public_browser_video_url(video_url),
                    "mime": "video/mp4",
                    "source": "live",
                    "logs": logs,
                }
            except Exception as exc:
                logs.append({"action": "LIVE_FALLBACK", "variant": code, "error": f"{type(exc).__name__}: {exc}"})
                video_bytes = render_sandbox_variant_mp4(image_bytes, code, duration, aspect)
                return {
                    "code": code,
                    "label": label,
                    "video_bytes": video_bytes,
                    "video_url": "",
                    "mime": "video/mp4" if video_bytes[:3] != b"GIF" else "image/gif",
                    "source": "sandbox-fallback",
                    "logs": logs,
                }
        video_bytes = render_sandbox_variant_mp4(image_bytes, code, duration, aspect)
        return {
            "code": code,
            "label": label,
            "video_bytes": video_bytes,
            "mime": "video/mp4" if video_bytes[:3] != b"GIF" else "image/gif",
            "source": "sandbox",
        }

    total = len(directives)
    with ThreadPoolExecutor(max_workers=total) as pool:
        futures = {pool.submit(_one, item): item[0] for item in directives}
        done = 0
        for fut in as_completed(futures):
            results.append(fut.result())
            done += 1
            if progress_cb:
                progress_cb(done / total)

    results.sort(key=lambda x: x["code"])
    live_ok = sum(1 for r in results if r["source"] == "live")
    gateway_logs = []
    for item in results:
        for event in item.get("logs") or []:
            tagged = dict(event)
            tagged["variant"] = item.get("code")
            gateway_logs.append(tagged)
    return {
        "results": results,
        "sandbox": (not use_live) or live_ok == 0,
        "live_ok": live_ok,
        "product_name": product_name,
        "duration": duration,
        "shot_count": shot_count,
        "aspect": aspect,
        "model": model_profile.get("label") or model_label,
        "model_id": model_profile.get("id"),
        "model_version": model_profile.get("version"),
        "gateway_logs": gateway_logs,
    }


MODE_C_DEMO_NONE = "不使用示范图 · 改为本地上传"
MODE_C_DEMO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo_assets")
MODE_C_DEMO_PRESETS = [
    {
        "label": "【3C旗舰】折叠三合一磁吸无线充 (极简金属质感·苹果风光影)",
        "filename": "mode_c_demo_charger.jpg",
        "product_name": "折叠三合一磁吸旅行无线充 / Foldable 3-in-1 Magnetic Travel Charging Station",
    },
    {
        "label": "【美妆轻奢】极光猫眼美甲与琥珀精华 (微距玻璃折射·丁达尔柔光)",
        "filename": "mode_c_demo_beauty.jpg",
        "product_name": "极光猫眼美甲与琥珀精华 / Aurora Cat-Eye Nails & Amber Serum",
    },
    {
        "label": "【户外硬核】IPX7 挂扣防水蓝牙音箱 (真实水珠水雾微距·高反差)",
        "filename": "mode_c_demo_speaker.jpg",
        "product_name": "IPX7便携重低音户外挂扣蓝牙音箱 / Rugged IPX7 Waterproof Outdoor Bluetooth Speaker",
    },
    {
        "label": "【时尚个护】便携智能恒温电热睫毛夹 (磨砂钛合金外壳·柔光背景)",
        "filename": "mode_c_demo_curler.jpg",
        "product_name": "便携智能恒温睫毛夹 / Portable Smart Thermostatic Eyelash Curler",
    },
]
MODE_C_DEMO_BY_LABEL = {item["label"]: item for item in MODE_C_DEMO_PRESETS}


def load_mode_c_demo_asset(label: str):
    preset = MODE_C_DEMO_BY_LABEL.get(label)
    if not preset:
        return None
    path = os.path.join(MODE_C_DEMO_DIR, preset["filename"])
    if not os.path.isfile(path):
        return None
    with open(path, "rb") as fh:
        image_bytes = fh.read()
    if not image_bytes:
        return None
    return {
        "bytes": image_bytes,
        "filename": preset["filename"],
        "product_name": preset["product_name"],
        "label": preset["label"],
        "path": path,
    }


def _on_mode_c_demo_asset_change():
    loaded = load_mode_c_demo_asset(st.session_state.get("mode_c_demo_asset", MODE_C_DEMO_NONE))
    if loaded:
        st.session_state.mode_c_product_name = loaded["product_name"]


def _sync_mode_c_model_id_from_select():
    profile = resolve_mode_c_model(st.session_state.get("mode_c_model_versions") or SEEDANCE_MODE_C_LABEL)
    st.session_state.mode_c_dispatch_model_id = profile.get("id") or "seedance-2.5"


def _sync_mode_c_duration_from_preset():
    preset = st.session_state.get("mode_c_duration_preset", MODE_C_DURATION_PRESETS[0])
    st.session_state.mode_c_duration_slider = MODE_C_PRESET_SECONDS.get(preset, 15)


def _sync_mode_c_preset_from_slider():
    seconds = clamp_mode_c_duration(st.session_state.get("mode_c_duration_slider", 15))
    for label, preset_seconds in MODE_C_PRESET_SECONDS.items():
        if preset_seconds == seconds:
            st.session_state.mode_c_duration_preset = label
            return


def render_mode_c_ui():
    st.markdown("#### ✨ 模式 C · 多模态黑盒全自动成片流水线")
    st.caption(
        "Blackbox Auto-Video Agent · 全矩阵 18 个独立商用视频版本 · 15 秒至 2 分钟多镜头时序调度 · 前端隐藏编译指令 · 并发输出 2–3 条成片"
    )

    if "mode_c_duration_slider" not in st.session_state:
        st.session_state.mode_c_duration_slider = 15
    if "mode_c_duration_preset" not in st.session_state:
        st.session_state.mode_c_duration_preset = MODE_C_DURATION_PRESETS[0]
    if "mode_c_demo_asset" not in st.session_state:
        st.session_state.mode_c_demo_asset = MODE_C_DEMO_NONE
    if "mode_c_product_name" not in st.session_state:
        st.session_state.mode_c_product_name = "便携磁吸无线充 / Foldable 3-in-1 Charging Stand"
    if not _clean_gateway_input(st.session_state.get("mode_c_endpoint", "")):
        st.session_state.mode_c_endpoint = MODE_C_DEFAULT_ENDPOINT
    if st.session_state.get("mode_c_direct_seedance_rev") != "seedance-2.5":
        st.session_state.mode_c_model_versions = SEEDANCE_MODE_C_LABEL
        st.session_state.mode_c_direct_seedance_rev = "seedance-2.5"
        st.session_state.mode_c_remote_models = []
        st.session_state.mode_c_models_fail_msg = ""
        st.session_state.mode_c_models_fail_tip = ""
        st.session_state.mode_c_fetch_debug = []
    if "mode_c_dispatch_model_id" not in st.session_state or not _clean_gateway_input(
        st.session_state.get("mode_c_dispatch_model_id", "")
    ):
        st.session_state.mode_c_dispatch_model_id = "seedance-2.5"

    with st.expander("🔐 企业视频大模型 API 配置面板", expanded=True):
        api_endpoint = st.text_input(
            "API 接口网关 (Endpoint Base URL)",
            placeholder="例如：https://www.aicost.me/v1",
            key="mode_c_endpoint",
        )
        api_key = st.text_input(
            "企业鉴权密钥 (API Key / Bearer Token)",
            value="",
            type="password",
            placeholder="在此填入贵司视频生成 API Key (sk-...)",
            key="mode_c_api_key",
        )
        st.caption("已默认对接 `https://www.aicost.me/v1`。可按填入的 API Key 拉取网关实际可用模型，再提交视频任务。")
        fetch_clicked = st.button(
            "🔄 自动拉取并对齐网关可用模型列表",
            use_container_width=True,
            key="mode_c_fetch_models",
        )
        if fetch_clicked:
            if not (api_key or "").strip():
                st.session_state.mode_c_models_fetch_status = None
                st.session_state.mode_c_models_fetch_text = "请先填入 API Key，再拉取网关可用模型列表。"
                st.session_state.mode_c_models_fetch_ok = ""
            else:
                fetched = fetch_aicost_gateway_models(api_key)
                st.session_state.mode_c_models_fetch_status = fetched.get("status_code")
                st.session_state.mode_c_models_fetch_text = fetched.get("text") or ""
                if fetched.get("ok") and fetched.get("models"):
                    models = fetched["models"]
                    st.session_state.mode_c_remote_models = models
                    preferred = "seedance-2.5" if "seedance-2.5" in models else models[0]
                    current_dispatch = _clean_gateway_input(st.session_state.get("mode_c_dispatch_model_id", ""))
                    chosen = current_dispatch if current_dispatch in models else preferred
                    st.session_state.mode_c_model_versions = chosen
                    st.session_state.mode_c_dispatch_model_id = chosen
                    st.session_state.mode_c_models_fetch_text = ""
                    st.session_state.mode_c_models_fetch_ok = (
                        f"已对齐网关可用模型，共 {len(models)} 款。下拉框已替换为网关返回的模型 ID。"
                    )
                else:
                    st.session_state.mode_c_models_fetch_ok = ""
                    if not st.session_state.mode_c_models_fetch_text:
                        st.session_state.mode_c_models_fetch_text = "网关未返回可用模型列表。"
                    write_ops_event(
                        {
                            "action": "FETCH_MODELS",
                            "status_code": st.session_state.mode_c_models_fetch_status,
                            "response_text": (st.session_state.mode_c_models_fetch_text or "")[:4000],
                        }
                    )

        if st.session_state.get("mode_c_models_fetch_ok"):
            st.success(st.session_state.mode_c_models_fetch_ok)
        fetch_status = st.session_state.get("mode_c_models_fetch_status")
        fetch_text = st.session_state.get("mode_c_models_fetch_text") or ""
        if fetch_text and not st.session_state.get("mode_c_models_fetch_ok"):
            st.error("模型列表获取失败，请检查密钥后重试。 / Failed to load models. Check the API key and try again.")

        remote_models = st.session_state.get("mode_c_remote_models") or []
        model_options = remote_models if remote_models else list(VIDEO_API_MODELS.keys())
        if st.session_state.get("mode_c_model_versions") not in model_options:
            st.session_state.mode_c_model_versions = (
                "seedance-2.5" if "seedance-2.5" in model_options else model_options[0]
            )
        api_model = st.selectbox(
            "调度视频模型选择",
            model_options,
            key="mode_c_model_versions",
            on_change=_sync_mode_c_model_id_from_select,
        )
        dispatch_model_id = st.text_input(
            "当前调度的模型 ID",
            placeholder="seedance-2.5",
            key="mode_c_dispatch_model_id",
            help="可直接改成 seedance、seedas、kling-v1、kling-v2 等网关模型 ID。提交任务时以该输入框为准。",
        )
        dispatch_model_id = _clean_gateway_input(dispatch_model_id) or "seedance-2.5"
        api_model = dispatch_model_id
        st.caption(f"提交视频任务时将直接使用模型 ID `{dispatch_model_id}`。")

    st.selectbox(
        "⚡ 一键载入企业级 4K 商业测试资产",
        [MODE_C_DEMO_NONE] + [item["label"] for item in MODE_C_DEMO_PRESETS],
        key="mode_c_demo_asset",
        on_change=_on_mode_c_demo_asset_change,
    )
    st.caption("现场测试可直接载入内置高清示范图，无需本地上传或外网拉图；选择后会自动填入中英文品名，并可立即启动成片。若同时上传本地图片，将优先使用本地上传。")

    demo_pack = load_mode_c_demo_asset(st.session_state.get("mode_c_demo_asset", MODE_C_DEMO_NONE))

    left, right = st.columns([1, 1.15])
    with left:
        uploaded = st.file_uploader(
            "核心产品图片上传",
            type=["png", "jpg", "jpeg", "webp"],
            key="mode_c_uploader",
        )
        if uploaded is not None:
            active_image_bytes = uploaded.getvalue()
            active_filename = uploaded.name
            preview_caption = "产品实拍 / 渲染图预览"
        elif demo_pack:
            active_image_bytes = demo_pack["bytes"]
            active_filename = demo_pack["filename"]
            preview_caption = "已载入企业级 4K 商业测试资产"
        else:
            active_image_bytes = None
            active_filename = ""
            preview_caption = ""

        if active_image_bytes:
            st.markdown('<div class="product-preview-card">', unsafe_allow_html=True)
            st.image(active_image_bytes, caption=preview_caption, use_container_width=True)
            st.markdown("</div>", unsafe_allow_html=True)
        else:
            st.info("请上传 PNG / JPG / WEBP 产品图，或上方一键载入 4K 商业测试资产。系统将在后台完成光学特征封装。")

    with right:
        product_name = st.text_input(
            "产品名称与型号",
            key="mode_c_product_name",
        )
        st.radio(
            "目标成片时长",
            MODE_C_DURATION_PRESETS,
            key="mode_c_duration_preset",
            on_change=_sync_mode_c_duration_from_preset,
        )
        st.slider(
            "自由时长微调（15 秒 – 120 秒，步长 15 秒）",
            min_value=15,
            max_value=120,
            step=15,
            key="mode_c_duration_slider",
            on_change=_sync_mode_c_preset_from_slider,
        )
        aspect = st.radio(
            "画幅比例",
            ["9:16 竖屏 (TikTok/Reels)", "16:9 横屏 (YouTube/独立站)"],
            horizontal=True,
            key="mode_c_aspect",
        )
        variant_label = st.radio(
            "并发生成变体数量",
            ["生成 2 条变体对比", "生成 3 条变体对比"],
            index=1,
            horizontal=True,
            key="mode_c_variants",
        )

    duration = clamp_mode_c_duration(st.session_state.mode_c_duration_slider)
    shot_count = shot_count_for_duration(duration)
    n_variants = 2 if variant_label.startswith("生成 2") else 3
    st.markdown(
        f'<div class="timeline-engine-card">⚡ 工业时序调度引擎状态：当前时长将自动在后台编译生成 <strong>{shot_count}</strong> 组连续运镜分镜并分发至算力集群并发渲染</div>',
        unsafe_allow_html=True,
    )

    launch = st.button(
        "🚀 启动多模态解析并全自动并发渲染成片",
        type="primary",
        use_container_width=True,
        key="mode_c_launch",
    )

    if launch:
        if not active_image_bytes:
            st.error("请先上传产品图片，或一键载入 4K 商业测试资产后再启动成片流水线。")
        elif not product_name.strip():
            st.error("请填写产品名称与型号。")
        else:
            live_ready = bool(_clean_gateway_input(api_endpoint) and _clean_gateway_input(api_key))
            if not live_ready:
                st.info("当前是演示模式，不会调用真实生成。 / Demo mode. Live generation is off.")

            status = st.empty()
            bar = st.progress(0)
            status.markdown("正在生成，请稍候。 / Generating, please wait.")

            if not live_ready:
                for remain in range(3, 0, -1):
                    bar.progress(int((4 - remain) / 3 * 40))
                    status.markdown(f"正在生成，请稍候。 / Generating, please wait. {remain}s")
                    time.sleep(1.0)

            def _cb(ratio):
                bar.progress(min(99, int(40 + ratio * 55) if not live_ready else int(ratio * 95)))

            spinner_text = (
                "正在生成，请稍候。单条最多等待 15 分钟。 / Generating, please wait. Up to 15 minutes per video."
                if live_ready
                else "正在生成演示样片。 / Preparing demo preview."
            )
            with st.spinner(spinner_text):
                pack = run_mode_c_pipeline(
                    image_bytes=active_image_bytes,
                    filename=active_filename,
                    product_name=product_name.strip(),
                    duration=duration,
                    aspect=aspect,
                    n_variants=n_variants,
                    endpoint=_clean_gateway_input(api_endpoint) or MODE_C_DEFAULT_ENDPOINT,
                    api_key=_clean_gateway_input(api_key),
                    model_label=api_model,
                    progress_cb=_cb,
                )
            if pack.get("gateway_logs"):
                for event in pack["gateway_logs"]:
                    append_mode_c_gateway_log(event)
            bar.progress(100)
            live_ok = int(pack.get("live_ok") or 0)
            total = len(pack.get("results") or [])
            if live_ready and live_ok == total and total:
                status.markdown("生成成功。 / Generation succeeded.")
            elif live_ready and live_ok:
                status.markdown("部分生成成功。 / Some videos succeeded.")
            elif live_ready:
                status.markdown("生成失败。 / Generation failed.")
            else:
                status.markdown("演示样片已就绪。 / Demo preview is ready.")
            st.session_state.mode_c_pack = pack

    if "mode_c_pack" in st.session_state:
        pack = st.session_state.mode_c_pack
        film_seconds = pack.get("duration", 15)
        live_ok = int(pack.get("live_ok") or 0)
        total = len(pack.get("results") or [])
        st.markdown("##### 成片结果 / Results")
        if pack.get("live_ok") or any(item.get("source") == "live" for item in pack.get("results") or []):
            if live_ok == total and total:
                st.success("生成成功，可以预览和下载。 / Generation succeeded. You can preview and download.")
            else:
                st.warning("部分生成成功。失败的条目没有成片。 / Some videos succeeded. Failed items have no film.")
        elif any(item.get("source") == "sandbox-fallback" for item in pack.get("results") or []):
            st.error("生成失败，请稍后重试。 / Generation failed. Please try again later.")
        else:
            st.info("当前展示的是演示样片，不是实盘成片。 / This is a demo preview, not a live film.")

        cols = st.columns(max(2, len(pack["results"])))
        for col, item in zip(cols, pack["results"]):
            with col:
                st.markdown(
                    f'<div class="variant-label">{item["label"]}</div>',
                    unsafe_allow_html=True,
                )
                source = item.get("source")
                if source == "sandbox-fallback":
                    st.error(f"变体 #{item['code']} 生成失败 / Variant #{item['code']} failed")
                    continue
                if source == "live":
                    st.success(f"变体 #{item['code']} 生成成功 / Variant #{item['code']} succeeded")
                else:
                    st.info(f"变体 #{item['code']} 演示样片 / Variant #{item['code']} demo preview")
                if item.get("mime") == "image/gif":
                    st.image(item["video_bytes"], use_container_width=True)
                    ext = "gif"
                else:
                    public_url = (item.get("public_url") or "").strip()
                    if public_url:
                        st.video(public_url)
                    else:
                        st.video(item["video_bytes"])
                    ext = "mp4"
                public_url = (item.get("public_url") or "").strip()
                if public_url and ext == "mp4":
                    st.link_button(
                        f"直接下载变体 #{item['code']} / Download #{item['code']}",
                        public_url,
                        use_container_width=True,
                    )
                    st.caption("浏览器会直接保存成片，不用再经过本页转发。 / The browser saves the film directly.")
                st.download_button(
                    label=(
                        f"备用下载变体 #{item['code']} / Backup download #{item['code']} ({ext.upper()})"
                        if public_url and ext == "mp4"
                        else f"下载变体 #{item['code']} / Download #{item['code']} ({ext.upper()})"
                    ),
                    data=item["video_bytes"],
                    file_name=f"lingxi_modeC_variant_{item['code']}_{film_seconds}s.{ext}",
                    mime=item.get("mime") or "video/mp4",
                    use_container_width=True,
                    key=f"mode_c_dl_{item['code']}",
                )

    render_mode_c_ops_panel()


def render_quick_add_form(prefix: str):

    n_cn = st.text_input("中文品名", key=f"{prefix}_cn")
    n_en = st.text_input("英文品名", key=f"{prefix}_en")
    n_cat = st.selectbox(
        "品类",
        ["美妆个护", "轻奢珠宝", "3C数码", "外贸机械", "潮流箱包", "创意家居"],
        key=f"{prefix}_cat",
    )
    n_sell_zh = st.text_input("核心卖点（中文备注）", key=f"{prefix}_sell_zh")
    n_sell_en = st.text_input(
        "English selling points（编译用，必填英文）",
        key=f"{prefix}_sell_en",
        placeholder="e.g. magnetic mount, one-hand dock, vibration-stable hold",
    )
    n_aspect = st.selectbox("建议画幅", ["竖屏 9:16", "横屏 16:9", "方图 1:1"], key=f"{prefix}_aspect")
    n_dur = st.number_input("建议时长(秒)", min_value=15, max_value=60, value=25, key=f"{prefix}_dur")

    matrix = {}
    if n_en.strip():
        matrix = build_benchmark_matrix(n_en.strip())
        st.markdown("**🔍 海外多端对标矩阵（自动联想）**")
        for label, url in matrix.items():
            st.markdown(f"- {label}: [{url}]({url})")
        selected_links = st.multiselect(
            "选择写入标的库的对标链接",
            options=list(matrix.keys()),
            default=["TikTok 爆款流"] if "TikTok 爆款流" in matrix else [],
            key=f"{prefix}_link_multi",
        )
    else:
        selected_links = []
        st.caption("输入英文品名后，将自动生成 TikTok / YouTube Shorts / Instagram Reels 检索流。")

    if st.button("写入标的库并立即生效", key=f"{prefix}_save", use_container_width=True):
        if not n_cn.strip() or not n_en.strip():
            st.error("请至少填写中文名与英文名")
        elif not n_sell_en.strip() or contains_cjk(n_sell_en):
            st.error("请填写纯英文 selling points（编译层禁止中文）")
        else:
            primary = matrix.get("TikTok 爆款流", "#")
            if selected_links:
                primary = matrix[selected_links[0]]
            extra = {k: matrix[k] for k in selected_links} if selected_links else matrix
            st.session_state.products[n_cn.strip()] = {
                "品类": n_cat,
                "英文名": n_en.strip(),
                "核心卖点": n_sell_zh.strip() or "待补充卖点",
                "selling_points": n_sell_en.strip(),
                "建议画幅": n_aspect,
                "建议时长": int(n_dur),
                "建议报价": pricing_label(int(n_dur), n_aspect),
                "对标播放": "新品录入",
                "对标链接": tiktok_video_search_url(n_en.strip()),
                "YouTube对标": youtube_shorts_search_url(n_en.strip()),
                "国内视频检索": bing_video_search_url(n_en.strip()),
                "对标矩阵": extra,
                "标签": "",
                "周次档": ACTIVE_WEEK,
                "批次标识": batch_tag_for_week(ACTIVE_WEEK),
            }
            st.success(f"已录入：{n_cn.strip()}")
            st.rerun()


# ---------- 会话初始化 ----------
init_product_store()

# ---------- 侧边栏 ----------
with st.sidebar:
    # Weekly Drop 看板
    st.markdown(
        """
        <div class="weekly-drop">
            <div><strong>🔥 2026年第50周 · 美区爆品资产包已动态同步</strong></div>
            <div>版本标识：v3.3 PRO · 企业定型版 · Weekly Drop 历史归档已上线</div>
            <div>下期美区爆款资产同步倒计时：<strong>5 天</strong></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.image("https://img.icons8.com/isometric/100/globe.png", width=48)
    st.markdown("### 灵希海外 · 决策中枢")
    st.caption("Commercial Storyboard & Visual Asset Compiler v3.3 PRO · 企业定型版")
    st.divider()

    st.markdown("#### 🔐 席位授权验证")
    if "license_ok" not in st.session_state:
        st.session_state.license_ok = False
    if "license_error" not in st.session_state:
        st.session_state.license_error = False

    valid_tokens = ["LX-PRO-2026", "LX-8888"]
    license_key = st.text_input(
        "🔑 企业席位激活码 (License Key)",
        value="",
        type="password",
        placeholder="请手动输入激活码",
        autocomplete="new-password",
        key="license_input",
    )
    confirm_clicked = st.button("✅ 确认激活并进入系统", type="primary", use_container_width=True)

    if confirm_clicked:
        if license_key.strip() in valid_tokens:
            st.session_state.license_ok = True
            st.session_state.license_error = False
        else:
            st.session_state.license_ok = False
            st.session_state.license_error = True

    if st.session_state.license_ok:
        st.markdown(
            """
            <div style="
                background: linear-gradient(135deg, #0F172A 0%, #1E293B 100%);
                border: 1px solid #334155;
                border-radius: 8px;
                padding: 12px 14px;
                margin: 8px 0 4px 0;
                color: #E2E8F0;
                font-size: 13px;
                font-weight: 600;
            ">
                🟢 灵希海外 · 尊享企业版席位已激活 (PRO-2026)
            </div>
            """,
            unsafe_allow_html=True,
        )
        with st.expander("查看席位权限与节点状态"):
            st.caption("• 授权版本: 灵希海外 Enterprise v3.3 PRO · 企业定型版")
            st.caption("• 算力节点: US-West-2 美区加速中枢")
            st.caption("• 引擎模式: Weekly Drop Archive + Custom 4-Shot Compiler")
    else:
        st.warning("⚠️ 请输入激活码，并点击「确认激活并进入系统」")
        st.info("🛒 购买密钥请添加管理员微信：**azxc139210**")
        if st.session_state.license_error:
            st.error("❌ 激活码无效，请联系管理员续费（管理员微信号：azxc139210）")

if not st.session_state.license_ok:
    st.markdown(
        '<div class="main-header">⚡ 灵希海外 · 企业席位授权门禁</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="sub-header">本系统为付费企业席位产品，请先在左侧输入激活码并点击确认后再使用</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        """
        <div style="
            background: linear-gradient(135deg, #0F172A 0%, #1E293B 100%);
            border: 1px solid #334155;
            border-radius: 10px;
            padding: 28px 24px;
            margin-top: 12px;
            color: #E2E8F0;
        ">
            <div style="font-size:18px;font-weight:700;margin-bottom:10px;">🔒 访问已锁定</div>
            <div style="color:#94A3B8;font-size:14px;line-height:1.7;">
                请在左侧输入激活码，然后点击「确认激活并进入系统」。<br/>
                如需开通席位，请添加管理员微信购买密钥：
            </div>
            <div style="
                margin-top:16px;
                display:inline-block;
                background:#0369A1;
                color:#F0F9FF;
                padding:10px 16px;
                border-radius:8px;
                font-size:16px;
                font-weight:700;
            ">微信号：azxc139210</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.stop()

with st.sidebar:
    st.divider()
    st.markdown("#### 🎯 目标视频大模型对齐引擎")
    model_name = st.selectbox(
        "选择编译对齐模型",
        list(MODEL_ENGINES.keys()),
        key="model_engine",
    )
    st.caption("切换模型后，输出英文指令将按该模型偏好做语法对齐。")

    st.divider()
    cat_filter = st.selectbox(
        "🎯 目标出海品类筛选",
        [
            "全部品类",
            "美妆个护",
            "轻奢珠宝",
            "3C数码",
            "外贸机械",
            "潮流箱包",
            "创意家居",
            "户外车载",
            "时尚穿戴",
        ],
    )
    with st.expander("➕ 快速录入新标的", expanded=False):
        render_quick_add_form("side")

products = st.session_state.products
w50_count = count_by_week(products, ACTIVE_WEEK)
archive_total = len(products)

# ---------- 主标题 ----------
st.markdown(
    '<div class="main-header">⚡ 灵希海外 · 美区商业广告分镜与视觉资产编译系统 v3.3 PRO · 企业定型版</div>',
    unsafe_allow_html=True,
)
st.markdown(
    '<div class="sub-header">企业定型版 · Weekly Drop 历史空投归档 · 全自由交互工坊 · Custom 4-Shot 工业编译 · Mode C 黑盒成片流水线</div>',
    unsafe_allow_html=True,
)

c1, c2, c3, c4 = st.columns(4)
with c1:
    st.markdown(
        f"""<div class="metric-card"><div class="metric-title">当前活跃标的</div><div class="metric-value">{w50_count} 款</div><div class="metric-title" style="margin-top:4px;">W50 当前周</div></div>""",
        unsafe_allow_html=True,
    )
with c2:
    st.markdown(
        f"""<div class="metric-card"><div class="metric-title">历史归档资产</div><div class="metric-value">{archive_total} 款</div><div class="metric-title" style="margin-top:4px;">连续追踪 10 周</div></div>""",
        unsafe_allow_html=True,
    )
with c3:
    st.markdown(
        f"""<div class="metric-card"><div class="metric-title">资产覆盖周期</div><div class="metric-value" style="font-size:16px;padding-top:6px;">{ARCHIVE_SPAN_LABEL}</div></div>""",
        unsafe_allow_html=True,
    )
with c4:
    st.markdown(
        """<div class="metric-card"><div class="metric-title">竖屏 / 横屏计费口径</div><div class="metric-value" style="font-size:18px;">¥120 · ¥1,000</div></div>""",
        unsafe_allow_html=True,
    )

# ---------- 三模式切换 ----------
work_mode = st.radio(
    "工作模式",
    [
        "模式 A：美区高投产爆品对标库",
        "模式 B：客户新产品工业级分镜编译",
        "✨ 模式 C：多模态全自动成片流水线（直连视频 API · 隐藏 Prompt · 一键成片）",
    ],
    horizontal=True,
)

# ==================== 模式 C：黑盒全自动成片 ====================
if "模式 C" in work_mode:
    render_mode_c_ui()

# ==================== 模式 B：客户新产品 4 镜编译 ====================
elif work_mode.startswith("模式 B"):
    st.markdown("#### ✨ 客户新产品实时工业级编译引擎")
    st.caption(
        "专有光学摄影参数编译引擎 · 支持全行业品类灵活定制 · 输出 4 镜头 / 15 秒纯英文工业脚本"
    )

    b1, b2 = st.columns([1, 1])
    with b1:
        custom_zh = st.text_input("产品中文名称", value="便携加热睫毛夹")
        custom_en = st.text_input("产品英文名称", value="Heated Eyelash Curler")
        custom_cat = st.selectbox("所属品类", list(CATEGORY_EN.keys()))
        custom_sell = st.text_area(
            "核心视觉抓手 / 痛点卖点",
            value="10秒速热、持久卷翘不伤眼皮、极简铝合金外壳",
            height=90,
        )

    with b2:
        st.markdown("**🎯 目标场景与情绪基调 · 全自由交互工坊**")
        custom_mood = st.selectbox(
            "预设基调与光影风格",
            list(MOOD_MAP.keys()),
        )
        custom_scene = st.text_area(
            "定制场景空间与光影描述（支持中英文，选填/自由创作）",
            value="",
            height=90,
            placeholder=(
                "例如：曼哈顿顶层公寓清晨阳光漫射，落地窗前大理石台面，"
                "自然柔光丁达尔效应，真实生活微距..."
            ),
        )
        st.caption("填写后将自动提炼为纯英文光学/场景参数，写入 Shot 1–4。")

        st.markdown("**🎞 电影级光学色彩微调**")
        film_stock = st.selectbox(
            "胶片色调方案",
            list(FILM_STOCK_MAP.keys()),
            index=0,
        )
        lighting_pref = st.selectbox(
            "光影质感偏好",
            list(LIGHTING_PREF_MAP.keys()),
            index=0,
        )

    if st.button("🚀 一键编译 4 镜头 / 15 秒工业级脚本", type="primary", use_container_width=True):
        if not custom_en.strip():
            st.error("请填写产品英文名称")
        else:
            if custom_mood.startswith("✨") and not custom_scene.strip():
                st.warning("已选择「自由全定制模式」，建议填写场景与光影描述以获得更精准编译。")
            s1, s2, s3, s4, full = compile_custom_four_shot(
                custom_en.strip(),
                custom_zh.strip(),
                custom_cat,
                custom_sell,
                custom_mood,
                model_name,
                custom_scene=custom_scene,
                film_stock=film_stock,
                lighting_pref=lighting_pref,
            )
            st.session_state.custom_compile = {
                "zh": custom_zh.strip(),
                "en": custom_en.strip(),
                "cat": custom_cat,
                "sell": custom_sell.strip(),
                "mood": custom_mood,
                "scene": custom_scene.strip(),
                "film": film_stock,
                "lighting": lighting_pref,
                "s1": s1,
                "s2": s2,
                "s3": s3,
                "s4": s4,
                "full": full,
                "model": model_name,
            }

    if "custom_compile" in st.session_state:
        cc = st.session_state.custom_compile
        st.markdown("##### 🎬 4-Shot / 15s Industrial Storyboard")
        for title, body in [
            ("⚡ Shot 1 (0-3s): Macro Hook / Pain Point", cc["s1"]),
            ("🎥 Shot 2 (3-7s): Mechanism / Product In Action", cc["s2"]),
            ("✋ Shot 3 (7-11s): Sensory Experience / Emotional Payoff", cc["s3"]),
            ("📦 Shot 4 (11-15s): Brand Packshot & CTA", cc["s4"]),
        ]:
            st.markdown(
                f"""
                <div class="shot-box">
                    <div class="shot-title">{title}</div>
                    <div class="shot-desc">{body}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.markdown("##### 📋 工业级 4K 商业分镜拍摄指令 (Commercial Storyboard Directives)")
        st.code(cc["full"], language="text")
        st.caption(
            f"标的：{cc['zh']} / {cc['en']}｜基调：{cc['mood']}｜胶片：{cc.get('film','')}｜"
            f"光影：{cc.get('lighting','')}｜模型对齐：{cc['model']}｜计费口径建议：120元/条（15s 竖屏）"
        )

        custom_export = pd.DataFrame(
            [
                {
                    "序号": 1,
                    "视频封面/品类": cc["cat"],
                    "视频内容": f"{cc['zh']}（{cc['en']}）：{cc['sell']}",
                    "画幅": "竖屏 9:16",
                    "时长 (秒)": 15,
                    "报价 (元)": 120,
                    "计价口径": "元/30S",
                    "情绪基调": cc["mood"],
                    "定制场景": cc.get("scene", ""),
                    "胶片色调": cc.get("film", ""),
                    "光影质感": cc.get("lighting", ""),
                    "对齐模型": cc["model"],
                    "Shot1": cc["s1"],
                    "Shot2": cc["s2"],
                    "Shot3": cc["s3"],
                    "Shot4": cc["s4"],
                    "商业分镜拍摄指令": cc["full"],
                }
            ]
        )
        excel_custom = build_watermarked_excel(
            custom_export,
            sheet_name="客户新品提案",
            batch_id=batch_tag_for_week(ACTIVE_WEEK),
        )
        st.download_button(
            label="📥 导出豆包格式 Excel 提案报价表（含水印防伪）",
            data=excel_custom,
            file_name=f"灵希海外_客户新品提案_{cc['en'].replace(' ', '_')}_W50.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )

# ==================== 模式 A：内置对标库 ====================
else:
    if "week_drop_choice" not in st.session_state:
        st.session_state.week_drop_choice = WEEKLY_DROP_OPTIONS[0]
    if "compiler_product" not in st.session_state:
        st.session_state.compiler_product = None

    tab1, tab2, tab3 = st.tabs(
        ["📊 美区爆品监控雷达", "🎬 商业广告分镜编译工作台", "📥 适配报价表一键导出"]
    )

    with tab1:
        st.markdown("#### 🎯 往期 Weekly Drop 历史空投资产归档中枢")
        st.caption(
            "周次资产空投选择器 · 对标链接直达美区视频检索页（可看到相关爆款成片）· "
            "若 TikTok 无法打开请用 YouTube / 国内视频检索列 · 任意往期爆品可一键载入分镜工作台"
        )

        week_choice = st.radio(
            "周次资产空投选择器",
            WEEKLY_DROP_OPTIONS,
            horizontal=False,
            key="week_drop_choice",
        )
        week_bucket = WEEK_BUCKET_MAP[week_choice]
        week_products = filter_products_by_week(products, week_bucket)
        active_batch = batch_tag_for_week(week_bucket if week_bucket != "ALL" else ACTIVE_WEEK)

        m1, m2, m3 = st.columns(3)
        with m1:
            st.metric("本档可见标的", f"{len(week_products)} 款")
        with m2:
            st.metric("项目批次标识", active_batch if week_bucket != "ALL" else WEEK_BATCH_TAGS["ALL"])
        with m3:
            st.metric("覆盖周期", ARCHIVE_SPAN_LABEL if week_bucket == "ALL" else week_bucket)

        with st.expander("➕ 快速录入新标的（雷达页快捷入口）", expanded=False):
            render_quick_add_form("tab1")

        radar_list = []
        for k, v in week_products.items():
            if cat_filter == "全部品类" or v["品类"] == cat_filter:
                tag = v.get("标签") or ""
                display_name = k if tag in k else f"{k} {tag}".strip()
                radar_list.append(
                    {
                        "周次档": v.get("周次档", ACTIVE_WEEK),
                        "品类": v["品类"],
                        "单品名称": display_name,
                        "英文名称": v["英文名"],
                        "核心对标数据": v["对标播放"],
                        "画幅": v["建议画幅"],
                        "建议出海报价": v["建议报价"],
                        "批次标识": v.get("批次标识", active_batch),
                        "对标链接": v.get("对标链接")
                        or tiktok_video_search_url(benchmark_query_for(k, v)),
                        "YouTube对标": v.get("YouTube对标")
                        or youtube_shorts_search_url(benchmark_query_for(k, v)),
                        "国内视频检索": v.get("国内视频检索")
                        or bing_video_search_url(benchmark_query_for(k, v)),
                        "_key": k,
                    }
                )
        radar_df = pd.DataFrame(radar_list)
        show_df = radar_df.drop(columns=["_key"]) if not radar_df.empty else radar_df
        st.dataframe(
            show_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "对标链接": st.column_config.LinkColumn(
                    "TikTok 视频对标",
                    display_text="▶ 打开 TikTok 成片检索",
                    width="medium",
                ),
                "YouTube对标": st.column_config.LinkColumn(
                    "YouTube Shorts",
                    display_text="▶ 打开 Shorts 检索",
                    width="medium",
                ),
                "国内视频检索": st.column_config.LinkColumn(
                    "国内视频检索",
                    display_text="▶ 打开可访问检索",
                    width="medium",
                ),
            },
        )

        if radar_list:
            st.markdown("##### 🚀 一键送入分镜编译工作台")
            pick_labels = [r["单品名称"] for r in radar_list]
            pick_map = {r["单品名称"]: r["_key"] for r in radar_list}
            picked = st.selectbox("选择本档爆品", pick_labels, key="radar_pick_to_compiler")
            if st.button("载入工作台并生成电影级分镜", type="primary", use_container_width=True):
                st.session_state.compiler_product = pick_map[picked]
                st.success(f"已载入工作台：{picked} · 请切换至「商业广告分镜编译工作台」查看")
                st.rerun()

    with tab2:
        st.markdown("#### 🎬 商业广告分镜与视觉资产编译工作台")
        st.caption(f"当前模型对齐：{model_name}")

        col_ctrl, col_view = st.columns([1, 2])
        with col_ctrl:
            st.markdown("**1. 标的选择**")
            use_custom_product = st.checkbox("自定义输入全新商品", value=False)
            if use_custom_product:
                sel_name = st.text_input("中文品名", value="磁吸车载手机支架")
                custom_en = st.text_input("英文品名", value="Magnetic Car Phone Mount")
                custom_sell = st.text_input(
                    "English selling points",
                    value="magnetic mount, one-hand dock, vibration-stable hold",
                )
                prod_data = {
                    "品类": "自定义",
                    "英文名": custom_en.strip() or "Custom Product",
                    "核心卖点": "",
                    "selling_points": custom_sell.strip()
                    or "core product functionality, tactile material response",
                    "建议画幅": "竖屏 9:16",
                    "建议时长": 25,
                    "建议报价": "120元/条",
                    "周次档": ACTIVE_WEEK,
                    "批次标识": batch_tag_for_week(ACTIVE_WEEK),
                }
            else:
                product_keys = list(products.keys())
                default_idx = 0
                if st.session_state.compiler_product in product_keys:
                    default_idx = product_keys.index(st.session_state.compiler_product)
                sel_name = st.selectbox(
                    "目标出海商品（监控库 / 含历史周次）",
                    product_keys,
                    index=default_idx,
                )
                prod_data = products[sel_name]
                st.caption(
                    f"周次档：{prod_data.get('周次档', ACTIVE_WEEK)} · "
                    f"批次：{prod_data.get('批次标识', batch_tag_for_week(ACTIVE_WEEK))}"
                )

            st.markdown("**2. 视觉风格系统**")
            p_style = st.radio(
                "光学风格预设",
                [
                    "好莱坞商业电影 (Cinema Grade)",
                    "TikTok 原生真实实拍 (Native Practical)",
                    "ASMR 沉浸感官 (Tactile Sensory)",
                ],
            )
            st.caption("推荐调色芯片（全部可见，点击填入，可继续自由改写）")
            if "custom_grade_input" not in st.session_state:
                st.session_state.custom_grade_input = ""
            render_chip_grid(GRADE_PRESETS, "custom_grade_input", "grade", cols=2)
            custom_grade = st.text_input(
                "🎨 自定义调色与光影细节微调（选填）",
                key="custom_grade_input",
            )

            st.markdown("**3. 前3秒黄金开场节拍**")
            p_hook = st.selectbox(
                "开场钩子策略",
                [
                    "微距感官奇观 (Macro Wonder)",
                    "痛点反差暴力实测 (Pain-Point Disruption)",
                    "ASMR 声学触觉 (Tactile ASMR)",
                    "高端低调开箱 (Luxury Reveal)",
                ],
            )
            st.caption("推荐开场动作芯片（全部可见，点击填入，可继续自由改写）")
            if "custom_hook_input" not in st.session_state:
                st.session_state.custom_hook_input = ""
            render_chip_grid(HOOK_ACTION_PRESETS, "custom_hook_input", "hook", cols=2)
            custom_hook_action = st.text_input(
                "⚡ 前3秒具体开场动作/台词脚本（选填）",
                key="custom_hook_input",
            )

            st.markdown("**4. 交付比例与时序**")
            p_aspect = st.selectbox(
                "交付画幅比例",
                [
                    "9:16 竖屏 (TikTok/Reels带货)",
                    "16:9 横屏 (独立站/亚马逊精品)",
                    "1:1 方图 (社交贴图)",
                ],
            )
            default_dur = int(prod_data.get("建议时长", 25))
            p_duration = st.slider("精准成片时长 (秒)", 15, 60, default_dur)
            bill = pricing_label(p_duration, p_aspect)
            st.info(f"匹配计费口径：**{bill}**")

        with col_view:
            s1, s2, final_p = compile_deep_prompt(
                sel_name,
                prod_data,
                p_style,
                p_hook,
                p_aspect,
                p_duration,
                custom_grade=custom_grade,
                custom_hook_action=custom_hook_action,
                model_name=model_name,
            )
            st.markdown("##### 🎬 镜头时序拆解表 (Shot-by-Shot)")
            st.markdown(
                f"""
            <div class="shot-box">
                <div class="shot-title">⚡ Shot 1: Opening Beat (0-3s)</div>
                <div class="shot-desc">{s1}</div>
            </div>
            <div class="shot-box">
                <div class="shot-title">🎥 Shot 2: Feature Demonstration</div>
                <div class="shot-desc">{s2}</div>
            </div>
            """,
                unsafe_allow_html=True,
            )
            st.markdown("##### 📋 工业级 4K 商业分镜拍摄指令 (Commercial Storyboard Directives)")
            st.code(final_p, language="text")
            st.caption(
                f"标的：{sel_name}（{prod_data['英文名']}）｜计费口径：{bill}｜模型：{model_name}"
            )

    with tab3:
        export_week_choice = st.session_state.get("week_drop_choice", WEEKLY_DROP_OPTIONS[0])
        export_bucket = WEEK_BUCKET_MAP.get(export_week_choice, ACTIVE_WEEK)
        export_products = filter_products_by_week(products, export_bucket)
        export_batch = (
            WEEK_BATCH_TAGS["ALL"]
            if export_bucket == "ALL"
            else batch_tag_for_week(export_bucket)
        )

        st.markdown("#### 📥 适配【豆包海外视频报价表】数据导出中心")
        st.caption(
            f"企业水印防伪 · 授权席位 LX-PRO-2026 · 项目批次 {export_batch} · "
            f"导出范围跟随雷达周次选择器"
        )

        export_rows = []
        for idx, (k, v) in enumerate(export_products.items(), start=1):
            aspect_export = (
                "9:16 竖屏 (TikTok/Reels带货)"
                if "9:16" in str(v.get("建议画幅", ""))
                else "16:9 横屏 (独立站/亚马逊精品)"
                if "16:9" in str(v.get("建议画幅", ""))
                else "1:1 方图 (社交贴图)"
            )
            _, _, p_text = compile_deep_prompt(
                k,
                v,
                "好莱坞商业电影 (Cinema Grade)",
                "微距感官奇观 (Macro Wonder)",
                aspect_export,
                int(v.get("建议时长", 25)),
                model_name=model_name,
            )
            export_rows.append(
                {
                    "序号": idx,
                    "周次档": v.get("周次档", ACTIVE_WEEK),
                    "视频封面/品类": v["品类"],
                    "视频内容": f"{k}：{v['核心卖点']}",
                    "画幅": v["建议画幅"],
                    "时长 (秒)": v["建议时长"],
                    "报价 (元)": int(str(v["建议报价"]).split("元")[0].replace(",", "")),
                    "计价口径": "元/30S",
                    "批次标识": v.get("批次标识", export_batch),
                    "对标链接": v.get("对标链接")
                    or tiktok_video_search_url(benchmark_query_for(k, v)),
                    "YouTube对标": v.get("YouTube对标")
                    or youtube_shorts_search_url(benchmark_query_for(k, v)),
                    "国内视频检索": v.get("国内视频检索")
                    or bing_video_search_url(benchmark_query_for(k, v)),
                    "对齐模型": model_name,
                    "商业分镜拍摄指令": p_text,
                }
            )
        export_df = pd.DataFrame(export_rows)
        st.dataframe(
            export_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "对标链接": st.column_config.LinkColumn(
                    "TikTok 视频对标",
                    display_text="▶ 打开 TikTok 成片检索",
                    width="medium",
                ),
                "YouTube对标": st.column_config.LinkColumn(
                    "YouTube Shorts",
                    display_text="▶ 打开 Shorts 检索",
                    width="medium",
                ),
                "国内视频检索": st.column_config.LinkColumn(
                    "国内视频检索",
                    display_text="▶ 打开可访问检索",
                    width="medium",
                ),
            },
        )

        excel_data = build_watermarked_excel(
            export_df, sheet_name="报价明细", batch_id=export_batch
        )
        st.download_button(
            label="📥 下载适配【豆包海外视频报价表】的标准 Excel（含水印防伪）",
            data=excel_data,
            file_name=f"灵希海外_美区商业分镜提案_{export_batch}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
