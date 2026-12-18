import streamlit as st
import pandas as pd
import io
import re
from urllib.parse import quote
from openpyxl.styles import Font, Alignment, PatternFill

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
        "对标链接": link,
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


# ---------- 工具函数 ----------
def init_product_store():
    """同步 v3.3 周次归档资产；保留用户快速录入的新品。"""
    catalog_ver = "v3.3-weekly-archive"
    user_added = {}
    if "products" in st.session_state and st.session_state.get("catalog_ver") == catalog_ver:
        # 增量补齐缺字段
        for name, base in DEFAULT_PRODUCTS.items():
            if name not in st.session_state.products:
                st.session_state.products[name] = dict(base)
            else:
                for field in ("selling_points", "标签", "周次档", "批次标识"):
                    if field in base:
                        st.session_state.products[name][field] = base[field]
        return

    if "products" in st.session_state:
        for name, data in st.session_state.products.items():
            if data.get("对标播放") == "新品录入" and name not in DEFAULT_PRODUCTS:
                user_added[name] = dict(data)
                user_added[name].setdefault("周次档", ACTIVE_WEEK)
                user_added[name].setdefault("批次标识", batch_tag_for_week(ACTIVE_WEEK))

    st.session_state.products = {k: dict(v) for k, v in DEFAULT_PRODUCTS.items()}
    st.session_state.products.update(user_added)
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
        "TikTok 爆款流": f"https://www.tiktok.com/search?q={q}",
        "YouTube Shorts 流": f"https://www.youtube.com/results?search_query={q}+shorts",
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
                "对标链接": primary,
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
    '<div class="sub-header">企业定型版 · Weekly Drop 历史空投归档 · 全自由交互工坊 · Custom 4-Shot 工业编译 · Kling/Runway/Hailuo 对齐</div>',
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

# ---------- 双模式切换 ----------
work_mode = st.radio(
    "工作模式",
    [
        "模式 A：美区高投产爆品对标库（内置预设资产）",
        "模式 B：✨ 客户新产品实时工业级编译（Custom Compiler）",
    ],
    horizontal=True,
)

# ==================== 模式 B：客户新产品 4 镜编译 ====================
if work_mode.startswith("模式 B"):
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
            "周次资产空投选择器 · 点击「对标链接」直达美区账号 · 任意往期爆品可一键载入分镜工作台"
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
                        "对标链接": v.get("对标链接") or "#",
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
                    "对标链接",
                    display_text="🔗 打开美区对标",
                    width="medium",
                )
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
                    "对标链接": v.get("对标链接", ""),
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
                    "对标链接",
                    display_text="🔗 打开美区对标",
                    width="medium",
                )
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
