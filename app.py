import streamlit as st
import pandas as pd
import io
import re
from urllib.parse import quote
from openpyxl.styles import Font, Alignment, PatternFill

# 页面基础配置
st.set_page_config(
    page_title="灵希海外 · 美区商业广告分镜与视觉资产编译系统 v3.2",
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
    "Kling 1.5 Pro / 2.0 (可灵推荐)": (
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

MOOD_MAP = {
    "好莱坞高级感 (Cinema Grade)": (
        "editorial luxury commercial grade, volumetric practical rim, high-end beauty contrast"
    ),
    "极简科技冷淡风 (Minimalist Tech)": (
        "minimalist tech cold grade, clean aluminum speculars, desaturated cyan-gray palette"
    ),
    "自然晨间生活流 (Morning Routine)": (
        "morning-routine lifestyle grade, soft window daylight, lived-in bathroom/vanity practicals"
    ),
}

CATEGORY_EN = {
    "美妆个护 (Beauty)": "Beauty & Personal Care",
    "3C数码 (Consumer Tech)": "Consumer Tech",
    "智能家居 (Smart Home)": "Smart Home",
    "户外车载 (Outdoor & Car)": "Outdoor & Car",
    "时尚穿戴 (Fashion)": "Fashion Wearables",
}

DEFAULT_PRODUCTS = {
    "法式粉嫩浮雕手工穿戴甲": {
        "品类": "美妆个护",
        "英文名": "Handmade 3D Embossed Press-on Nails",
        "核心卖点": "粉嫩法式浮雕、珍珠链条微距质感、指尖轻叩解压触感",
        "selling_points": "Y2K 3D relief textures, pearl chain micro-detail, acoustic nail tapping tactility",
        "建议画幅": "竖屏 9:16",
        "建议时长": 25,
        "建议报价": "120元/条",
        "对标播放": "2.2M 播放",
        "对标链接": "https://www.tiktok.com/@pressonnailco",
        "标签": "",
    },
    "巴洛克天然淡水珍珠锁骨链": {
        "品类": "轻奢珠宝",
        "英文名": "Baroque Freshwater Pearl Choker Necklace",
        "核心卖点": "锁骨自然光影、925银扣极速反光、法式复古高级感",
        "selling_points": "collarbone natural speculars, 925 silver clasp flash, French vintage elegance",
        "建议画幅": "竖屏 9:16",
        "建议时长": 25,
        "建议报价": "120元/条",
        "对标播放": "1.5M 播放",
        "对标链接": "https://www.tiktok.com/@clausmagicus",
        "标签": "",
    },
    "IPX7便携重低音户外挂扣蓝牙音箱": {
        "品类": "3C数码",
        "英文名": "Rugged IPX7 Waterproof Outdoor Bluetooth Speaker",
        "核心卖点": "水下浸泡暴力实测、低音震膜水花共振、户外战术挂扣",
        "selling_points": "submersion stress test, passive radiator water splash resonance, tactical carabiner mount",
        "建议画幅": "横屏 16:9",
        "建议时长": 40,
        "建议报价": "1,000元/条",
        "对标播放": "81.3W 粉丝",
        "对标链接": "https://www.tiktok.com/@ankercharging",
        "标签": "",
    },
    "xTool桌面便携高精度激光雕刻机": {
        "品类": "外贸机械",
        "英文名": "Desktop High-Speed Laser Engraver & Cutter",
        "核心卖点": "蓝紫激光极速烧蚀真皮、轻创业副业故事、金属火花微距奇观",
        "selling_points": "violet-blue laser leather burn path, maker side-hustle workflow, macro metallic spark trails",
        "建议画幅": "横屏 16:9",
        "建议时长": 35,
        "建议报价": "1,000元/条",
        "对标播放": "33.7W 粉丝",
        "对标链接": "https://www.tiktok.com/@xtoolofficial",
        "标签": "",
    },
    "棋盘格多功能触屏斜跨小手机包": {
        "品类": "潮流箱包",
        "英文名": "Checkerboard Touch-Screen Crossbody Phone Purse",
        "核心卖点": "隔膜极速触屏回信息、雨天防水防丢、街头穿搭随手背",
        "selling_points": "through-window touch typing, rainproof anti-drop carry, street-style crossbody convenience",
        "建议画幅": "竖屏 9:16",
        "建议时长": 26,
        "建议报价": "120元/条",
        "对标播放": "95W 播放",
        "对标链接": "https://www.tiktok.com/@getpursephone",
        "标签": "",
    },
    "折叠三合一磁吸旅行无线充": {
        "品类": "3C数码",
        "英文名": "Foldable 3-in-1 Magnetic Travel Charging Station",
        "核心卖点": "杂乱线材被替代、啪嗒折叠收纳、三设备磁吸同步充电",
        "selling_points": "cable clutter elimination, snap-fold pocket packing, magnetic 3-device sync charge",
        "建议画幅": "竖屏 9:16",
        "建议时长": 28,
        "建议报价": "120元/条",
        "对标播放": "1.8M 播放",
        "对标链接": "https://www.tiktok.com/@traveltech.daily",
        "标签": "",
    },
    "极光猫眼渐变闪粉穿戴甲套装": {
        "品类": "美妆个护",
        "英文名": "Aurora Cat-Eye Shimmer Press-On Nails Set",
        "核心卖点": "磁吸极光反光变色、指尖随光线转动流光、玻璃质感顶涂",
        "selling_points": "magnetic aurora color shift, fingertip light-sweep shimmer, glass-like topcoat reflections",
        "建议画幅": "竖屏 9:16",
        "建议时长": 24,
        "建议报价": "120元/条",
        "对标播放": "3.1M 播放",
        "对标链接": "https://www.tiktok.com/@nailinspo.daily",
        "标签": "",
    },
    "莫比乌斯环微镶锆石情侣对戒": {
        "品类": "轻奢珠宝",
        "英文名": "Mobius Strip Zircon Inlaid Couple Rings",
        "核心卖点": "恋人牵手特写、925银莫比乌斯扭转弧度、烛光下锆石闪点",
        "selling_points": "intertwined hands close-up, 925 silver Mobius twist, candlelit zircon sparkle points",
        "建议画幅": "竖屏 9:16",
        "建议时长": 22,
        "建议报价": "120元/条",
        "对标播放": "88W 播放",
        "对标链接": "https://www.tiktok.com/@jewelrylovers_us",
        "标签": "",
    },
    "无水火焰香薰氛围加湿器": {
        "品类": "创意家居",
        "英文名": "Realistic Flame Aroma Diffuser & Night Light",
        "核心卖点": "关灯点亮火苗奇观、精油滴落触感、壁炉式暖色氛围",
        "selling_points": "lights-out flame illusion ignition, essential-oil drop tactility, fireplace warm ambience",
        "建议画幅": "横屏 16:9",
        "建议时长": 30,
        "建议报价": "1,000元/条",
        "对标播放": "4.5M 播放",
        "对标链接": "https://www.tiktok.com/@cozyhome.finds",
        "标签": "",
    },
    "全铝合金半导体挂脖无叶制冷风扇": {
        "品类": "3C数码",
        "英文名": "Semiconductor Neck Cooling Air Conditioner",
        "核心卖点": "暴晒出汗反差、陶瓷冷板结霜、热成像温降对比",
        "selling_points": "sun-sweat contrast beat, ceramic cold-plate frost bloom, thermal-imaging temperature drop split",
        "建议画幅": "竖屏 9:16",
        "建议时长": 25,
        "建议报价": "120元/条",
        "对标播放": "1.2M 播放",
        "对标链接": "https://www.tiktok.com/@summergadgets.us",
        "标签": "",
    },
    # W50 最新入库黑马
    "便携智能恒温睫毛夹 [W50最新入库]": {
        "品类": "美妆个护",
        "英文名": "Portable Smart Thermostatic Eyelash Curler",
        "核心卖点": "美妆黑马 @glamcurler · 10秒速热、持久卷翘不伤眼皮、极简铝合金外壳",
        "selling_points": "10-second rapid heat-up, lasting curl without lid trauma, minimal aluminum shell",
        "建议画幅": "竖屏 9:16",
        "建议时长": 15,
        "建议报价": "120元/条",
        "对标播放": "W50 美区跑量黑马",
        "对标链接": "https://www.tiktok.com/@glamcurler",
        "标签": "[W50最新入库]",
    },
    "车载无水冷雾香氛扩香器 [W50最新入库]": {
        "品类": "3C数码",
        "英文名": "Car Waterless Cold-Mist Aroma Diffuser",
        "核心卖点": "3C黑马 @aerovibe · 无水冷雾、车载磁吸固定、低噪扩香",
        "selling_points": "waterless cold-mist diffusion, magnetic car dock, ultra-low noise aroma output",
        "建议画幅": "竖屏 9:16",
        "建议时长": 15,
        "建议报价": "120元/条",
        "对标播放": "W50 美区跑量黑马",
        "对标链接": "https://www.tiktok.com/@aerovibe",
        "标签": "[W50最新入库]",
    },
}


# ---------- 工具函数 ----------
def init_product_store():
    if "products" not in st.session_state:
        st.session_state.products = {k: dict(v) for k, v in DEFAULT_PRODUCTS.items()}
    else:
        for name, base in DEFAULT_PRODUCTS.items():
            if name not in st.session_state.products:
                st.session_state.products[name] = dict(base)
            else:
                for field in ("selling_points", "标签"):
                    if field not in st.session_state.products[name] and field in base:
                        st.session_state.products[name][field] = base[field]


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
    return MODEL_ENGINES.get(model_name, MODEL_ENGINES["Kling 1.5 Pro / 2.0 (可灵推荐)"])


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
    model_name: str = "Kling 1.5 Pro / 2.0 (可灵推荐)",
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
):
    """模式 B：客户新产品 4 镜头 / 15 秒工业级脚本。"""
    selling = to_english_directive(selling_raw, {})
    if not selling:
        selling = "key benefit demonstration as briefed by client"
    mood = MOOD_MAP.get(mood_label, MOOD_MAP["好莱坞高级感 (Cinema Grade)"])
    cat_en = CATEGORY_EN.get(category_label, "Consumer Product")
    align = model_suffix(model_name)

    shot_1 = (
        f"Shot 1 [00:00-00:03, Macro Hook / Pain Point]: Extreme opening hook for {en_name} "
        f"({cat_en}). Establish the friction or macro curiosity beat tied to ({selling}). "
        f"{OPTICAL_CORE}. {align}"
    )
    shot_2 = (
        f"Shot 2 [00:03-00:07, Mechanism / Product In Action]: Mechanism breakdown of {en_name} in action. "
        f"Show working principle and tactile operation for ({selling}). Smooth slider path, honest speculars. "
        f"{OPTICAL_CORE}."
    )
    shot_3 = (
        f"Shot 3 [00:07-00:11, Sensory Experience / Emotional Payoff]: Human-product sensory resonance. "
        f"Close coverage of user reaction and tactile payoff for {en_name}. Mood grade: {mood}. "
        f"{OPTICAL_CORE}."
    )
    shot_4 = (
        f"Shot 4 [00:11-00:15, Brand Packshot & CTA]: Clean commercial packshot of {en_name} with locked framing, "
        f"logo-safe negative space, and decisive CTA hold. {OPTICAL_CORE}. "
        f"Target runtime 15s vertical commerce delivery. {align}"
    )
    full = f"{shot_1} {shot_2} {shot_3} {shot_4}"
    return shot_1, shot_2, shot_3, shot_4, full


def build_watermarked_excel(export_df: pd.DataFrame, sheet_name: str = "报价明细") -> bytes:
    """豆包结构导出 + 企业版权水印头尾。"""
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        # 先写空表再手工排版水印 + 数据
        start_row = 3  # 0-index for pandas: header at row 4 visually after 3 watermark rows
        export_df.to_excel(writer, index=False, sheet_name=sheet_name, startrow=start_row)
        ws = writer.sheets[sheet_name]

        # 插入水印头（写在前三行）
        header_fill = PatternFill("solid", fgColor="0F172A")
        header_font = Font(bold=True, color="00F2FE", size=12)
        sub_font = Font(color="94A3B8", size=10)
        warn_font = Font(color="F59E0B", size=9)

        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(1, export_df.shape[1]))
        ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max(1, export_df.shape[1]))
        ws["A1"] = "【灵希海外 × Winston AIGC Lab 联合研发】企业商业提案专用分镜表"
        ws["A1"].font = header_font
        ws["A1"].alignment = Alignment(horizontal="left", vertical="center")
        ws["A2"] = "授权企业席位：LX-PRO-2026 · 项目批次：2026-W50-Enterprise"
        ws["A2"].font = sub_font

        # 表头行（pandas 写在 startrow+1）
        # 尾部说明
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
            <div>版本标识：v3.2 PRO · Weekly Drop 资产库持续同步中</div>
            <div>下期美区爆款资产同步倒计时：<strong>5 天</strong></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.image("https://img.icons8.com/isometric/100/globe.png", width=48)
    st.markdown("### 灵希海外 · 决策中枢")
    st.caption("Commercial Storyboard & Visual Asset Compiler v3.2")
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
            st.caption("• 授权版本: 灵希海外 Enterprise v3.2")
            st.caption("• 算力节点: US-West-2 美区加速中枢")
            st.caption("• 引擎模式: Weekly Drop + Custom 4-Shot Compiler")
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
        ["全部品类", "美妆个护", "轻奢珠宝", "3C数码", "外贸机械", "潮流箱包", "创意家居"],
    )
    with st.expander("➕ 快速录入新标的", expanded=False):
        render_quick_add_form("side")

products = st.session_state.products

# ---------- 主标题 ----------
st.markdown(
    '<div class="main-header">⚡ 灵希海外 · 美区商业广告分镜与视觉资产编译系统 v3.2</div>',
    unsafe_allow_html=True,
)
st.markdown(
    '<div class="sub-header">企业定型版 · Weekly Drop 资产同步 · Custom 4-Shot 工业编译 · 大模型语法对齐</div>',
    unsafe_allow_html=True,
)

c1, c2, c3, c4 = st.columns(4)
with c1:
    st.markdown(
        f"""<div class="metric-card"><div class="metric-title">当前标的库容量</div><div class="metric-value">{len(products)} 款</div></div>""",
        unsafe_allow_html=True,
    )
with c2:
    st.markdown(
        """<div class="metric-card"><div class="metric-title">Weekly Drop</div><div class="metric-value">2026-W50</div></div>""",
        unsafe_allow_html=True,
    )
with c3:
    st.markdown(
        """<div class="metric-card"><div class="metric-title">竖屏带货计费口径</div><div class="metric-value">¥ 120 /条</div></div>""",
        unsafe_allow_html=True,
    )
with c4:
    st.markdown(
        """<div class="metric-card"><div class="metric-title">横屏精品计费口径</div><div class="metric-value">¥ 1,000 /条</div></div>""",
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
    st.caption("外贸客户临时提案专用 · 输出 4 镜头 / 15 秒纯英文工业脚本 · 防偷跑核心资产")

    b1, b2 = st.columns([1, 1])
    with b1:
        custom_zh = st.text_input("产品中文名称", value="便携加热睫毛夹")
        custom_en = st.text_input("产品英文名称", value="Heated Eyelash Curler")
        custom_cat = st.selectbox(
            "所属品类",
            list(CATEGORY_EN.keys()),
        )
    with b2:
        custom_sell = st.text_area(
            "核心视觉抓手 / 痛点卖点",
            value="10秒速热、持久卷翘不伤眼皮、极简铝合金外壳",
            height=100,
        )
        custom_mood = st.selectbox(
            "目标场景与情绪基调",
            list(MOOD_MAP.keys()),
        )

    if st.button("🚀 一键编译 4 镜头 / 15 秒工业级脚本", type="primary", use_container_width=True):
        if not custom_en.strip():
            st.error("请填写产品英文名称")
        else:
            s1, s2, s3, s4, full = compile_custom_four_shot(
                custom_en.strip(),
                custom_zh.strip(),
                custom_cat,
                custom_sell,
                custom_mood,
                model_name,
            )
            st.session_state.custom_compile = {
                "zh": custom_zh.strip(),
                "en": custom_en.strip(),
                "cat": custom_cat,
                "sell": custom_sell.strip(),
                "mood": custom_mood,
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
            f"标的：{cc['zh']} / {cc['en']}｜模型对齐：{cc['model']}｜计费口径建议：120元/条（15s 竖屏）"
        )

        # 一键导出豆包格式 Excel 提案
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
                    "对齐模型": cc["model"],
                    "Shot1": cc["s1"],
                    "Shot2": cc["s2"],
                    "Shot3": cc["s3"],
                    "Shot4": cc["s4"],
                    "商业分镜拍摄指令": cc["full"],
                }
            ]
        )
        excel_custom = build_watermarked_excel(custom_export, sheet_name="客户新品提案")
        st.download_button(
            label="📥 导出豆包格式 Excel 提案报价表（含水印防伪）",
            data=excel_custom,
            file_name=f"灵希海外_客户新品提案_{cc['en'].replace(' ', '_')}_W50.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )

# ==================== 模式 A：内置对标库 ====================
else:
    tab1, tab2, tab3 = st.tabs(
        ["📊 美区爆品监控雷达", "🎬 商业广告分镜编译工作台", "📥 适配报价表一键导出"]
    )

    with tab1:
        st.markdown("#### 🎯 实时爆款商品雷达流")
        st.caption("含 W50 最新入库黑马 · 点击「对标链接」可直达美区账号/检索页")

        with st.expander("➕ 快速录入新标的（雷达页快捷入口）", expanded=False):
            render_quick_add_form("tab1")

        radar_list = []
        for k, v in products.items():
            if cat_filter == "全部品类" or v["品类"] == cat_filter:
                tag = v.get("标签") or ""
                display_name = k if tag in k else f"{k} {tag}".strip()
                radar_list.append(
                    {
                        "品类": v["品类"],
                        "单品名称": display_name,
                        "英文名称": v["英文名"],
                        "核心对标数据": v["对标播放"],
                        "画幅": v["建议画幅"],
                        "建议出海报价": v["建议报价"],
                        "对标链接": v.get("对标链接") or "#",
                    }
                )
        radar_df = pd.DataFrame(radar_list)
        st.dataframe(
            radar_df,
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
                }
            else:
                sel_name = st.selectbox("目标出海商品（监控库）", list(products.keys()))
                prod_data = products[sel_name]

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
        st.markdown("#### 📥 适配【豆包海外视频报价表】数据导出中心")
        st.caption("企业水印防伪 · 授权席位 LX-PRO-2026 · 项目批次 2026-W50-Enterprise")

        export_rows = []
        for idx, (k, v) in enumerate(products.items(), start=1):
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
                    "视频封面/品类": v["品类"],
                    "视频内容": f"{k}：{v['核心卖点']}",
                    "画幅": v["建议画幅"],
                    "时长 (秒)": v["建议时长"],
                    "报价 (元)": int(str(v["建议报价"]).split("元")[0].replace(",", "")),
                    "计价口径": "元/30S",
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

        excel_data = build_watermarked_excel(export_df, sheet_name="报价明细")
        st.download_button(
            label="📥 下载适配【豆包海外视频报价表】的标准 Excel（含水印防伪）",
            data=excel_data,
            file_name="灵希海外_美区商业分镜提案_2026-W50-Enterprise.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
