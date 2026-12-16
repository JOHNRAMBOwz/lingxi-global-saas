import streamlit as st
import pandas as pd
import io
import re
from urllib.parse import quote

# 页面基础配置
st.set_page_config(
    page_title="灵希海外 · 美区商业广告分镜与视觉资产编译系统",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# 简约科技深色主题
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
</style>
""",
    unsafe_allow_html=True,
)

# 调色 / 钩子：芯片文案 -> 纯英文工业描述（填入输入框，编译不再夹带中文）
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

# 默认标的库（10 款）— 含纯英文 selling_points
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
    },
}


def init_product_store():
    if "products" not in st.session_state:
        st.session_state.products = {k: dict(v) for k, v in DEFAULT_PRODUCTS.items()}
    else:
        # 兼容旧会话：补齐 selling_points
        for name, base in DEFAULT_PRODUCTS.items():
            if name in st.session_state.products and "selling_points" not in st.session_state.products[name]:
                st.session_state.products[name]["selling_points"] = base["selling_points"]


def pricing_label(duration: int, aspect: str) -> str:
    if "16:9" in aspect or duration >= 35:
        return "1,000元/条"
    return "120元/条"


def build_benchmark_matrix(en_name: str) -> dict:
    """基于英文品名生成海外多端真实检索流。"""
    q = quote(en_name.strip())
    tag = re.sub(r"[^A-Za-z0-9]", "", en_name)  # Instagram 无空格标签
    return {
        "TikTok 爆款流": f"https://www.tiktok.com/search?q={q}",
        "YouTube Shorts 流": f"https://www.youtube.com/results?search_query={q}+shorts",
        "Instagram Reels 流": f"https://www.instagram.com/explore/tags/{tag}/",
    }


def contains_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text or ""))


def to_english_directive(text: str, preset_map: dict) -> str:
    """芯片中文标签 / 已知中文 -> 英文；已是英文则原样；未知中文则降级为通用英文说明。"""
    raw = (text or "").strip()
    if not raw:
        return ""
    if raw in preset_map:
        return preset_map[raw]
    # 反向：若用户框里已是预设英文
    for en in preset_map.values():
        if raw == en:
            return en
    if contains_cjk(raw):
        # 尝试部分匹配芯片 key
        for zh, en in preset_map.items():
            # 去掉 emoji 后的中文片段
            zh_core = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9/]", "", zh)
            if zh_core and zh_core in raw.replace(" ", ""):
                return en
        return "Client-briefed practical on-set action as specified in the production notes"
    return raw


def aspect_en(aspect: str) -> str:
    if "9:16" in aspect:
        return "9:16 vertical commerce delivery"
    if "16:9" in aspect:
        return "16:9 horizontal premium delivery"
    if "1:1" in aspect:
        return "1:1 square social delivery"
    return "standard delivery framing"


def compile_deep_prompt(
    product_name: str,
    p_data: dict,
    style: str,
    hook_strategy: str,
    aspect: str,
    duration: int,
    custom_grade: str = "",
    custom_hook_action: str = "",
):
    """工业级分镜编译：输出 100% 纯净美式影视工业英文。"""
    en_name = p_data["英文名"]
    selling = (
        p_data.get("selling_points")
        or "core product functionality, tactile material response, practical demonstration clarity"
    )
    # 禁止中文卖点泄漏
    if contains_cjk(selling):
        selling = "core product functionality, tactile material response, practical demonstration clarity"

    hook_en = to_english_directive(custom_hook_action, HOOK_ACTION_PRESETS)
    grade_en = to_english_directive(custom_grade, GRADE_PRESETS)

    if hook_en:
        shot_1 = (
            f"Shot 1 [00:00-00:03, Opening Beat]: Practical on-set action for {en_name} — "
            f"{hook_en}. Captured with a 35mm anamorphic lens, "
            f"tight practical framing, natural light diffusion, locked-off then micro-push for urgency."
        )
    elif hook_strategy == "微距感官奇观 (Macro Wonder)":
        shot_1 = (
            f"Shot 1 [00:00-00:03, Opening Beat]: Extreme macro on {en_name} surface microstructure. "
            f"35mm anamorphic probe feel, hard edge speculars from a practical key, "
            f"subtle organic film grain, snap push into tactile detail."
        )
    elif hook_strategy == "痛点反差暴力实测 (Pain-Point Disruption)":
        shot_1 = (
            f"Shot 1 [00:00-00:03, Opening Beat]: Hard cut from a messy real-world friction beat "
            f"straight into {en_name} solving it. Handheld 24mm practical coverage, "
            f"harsh available light, high-contrast practical exposure, no stage softness."
        )
    elif hook_strategy == "ASMR 声学触觉 (Tactile ASMR)":
        shot_1 = (
            f"Shot 1 [00:00-00:03, Opening Beat]: Ultra-close tactile contact on {en_name}. "
            f"Fingers graze edges under soft Nordic diffusion, controlled micro-parallax, "
            f"quiet cadence, crisp material friction in frame."
        )
    else:
        shot_1 = (
            f"Shot 1 [00:00-00:03, Opening Beat]: Low-angle product reveal of {en_name} on a graded workbench. "
            f"Volumetric practical rim, slow slider move, Kodak Vision3 250D color science, "
            f"subtle organic film grain."
        )

    shot_2 = (
        f"Shot 2 [00:03-00:{min(duration, 15):02d}, Feature Demonstration]: Continuous tracking coverage of {en_name} "
        f"performing its core job ({selling}). Robotic slider / gimbal path, true material deformation, "
        f"honest specular response, practical bounce fill, 180-degree shutter motion cadence."
    )

    if style == "好莱坞商业电影 (Cinema Grade)":
        style_prompt = (
            "Arri Alexa Mini LF look, 35mm anamorphic lens compression, controlled rim separation, "
            "Kodak Vision3 250D color science, subtle organic film grain, editorial commercial grade"
        )
    elif style == "TikTok 原生真实实拍 (Native Practical)":
        style_prompt = (
            "Phone-native practical coverage, available window light, mild handheld micro-jitter, "
            "unpolished desk environment, natural skin and plastic response, social-feed pacing"
        )
    else:
        style_prompt = (
            "Macro probe perspective, soft diffused Nordic morning light, pastel practical bounce, "
            "whisper-quiet visual cadence, clear surface texture, restrained contrast curve"
        )

    if grade_en:
        style_prompt = f"{style_prompt}. Additional optical/color direction from client brief: {grade_en}"

    framing_prompt = (
        f"Delivery format {aspect_en(aspect)}. Target runtime {duration}s with intentional beat spacing. "
        f"Optical continuity preferred; practical lighting only; subtle organic film grain allowed."
    )

    full_prompt = (
        f"{shot_1} {shot_2} "
        f"Visual Grading: {style_prompt}. "
        f"Technical Delivery: {framing_prompt}"
    )
    return shot_1, shot_2, full_prompt


def apply_pill_to_input(pill_key: str, input_key: str, preset_map: dict, selected):
    """点击芯片后把对应英文工业描述写入可编辑输入框。"""
    last_key = f"_last_{pill_key}"
    if selected and st.session_state.get(last_key) != selected:
        st.session_state[input_key] = preset_map.get(selected, selected)
        st.session_state[last_key] = selected


def render_quick_add_form(prefix: str):
    """快速录入新标的（含多平台对标矩阵联想）。"""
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
            "选择写入标的库的对标链接（可多选，默认勾选 TikTok）",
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
            }
            st.success(f"已录入：{n_cn.strip()}")
            st.rerun()


# ---------- 会话初始化 ----------
init_product_store()

# ---------- 侧边栏 ----------
with st.sidebar:
    st.image("https://img.icons8.com/isometric/100/globe.png", width=48)
    st.markdown("### 灵希海外 · 决策中枢")
    st.caption("Commercial Storyboard & Visual Asset Compiler v3.1")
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
            st.caption("• 授权版本: 灵希海外 Enterprise v3.1")
            st.caption("• 算力节点: US-West-2 美区加速中枢")
            st.caption("• 引擎模式: 商业广告分镜时序逆向编译")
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
    cat_filter = st.selectbox(
        "🎯 目标出海品类筛选",
        ["全部品类", "美妆个护", "轻奢珠宝", "3C数码", "外贸机械", "潮流箱包", "创意家居"],
    )
    with st.expander("➕ 快速录入新标的", expanded=False):
        render_quick_add_form("side")

products = st.session_state.products

# ---------- 主标题 ----------
st.markdown(
    '<div class="main-header">⚡ 灵希海外 · 美区商业广告分镜与视觉资产编译系统</div>',
    unsafe_allow_html=True,
)
st.markdown(
    '<div class="sub-header">面向外贸工厂与出海商家的商业广告分镜标准化交付工作台</div>',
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
        """<div class="metric-card"><div class="metric-title">工业分镜模版</div><div class="metric-value">45 套</div></div>""",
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

tab1, tab2, tab3 = st.tabs(
    ["📊 美区爆品监控雷达", "🎬 商业广告分镜编译工作台", "📥 适配报价表一键导出"]
)

# ---------- TAB 1 ----------
with tab1:
    st.markdown("#### 🎯 实时爆款商品雷达流")
    st.caption("以下单品均经过美区 TikTok 真实播放量、完播率及挂车转化数据验证；点击「对标链接」可直达检索/账号页。")

    with st.expander("➕ 快速录入新标的（雷达页快捷入口）", expanded=False):
        render_quick_add_form("tab1")

    radar_list = []
    for k, v in products.items():
        if cat_filter == "全部品类" or v["品类"] == cat_filter:
            radar_list.append(
                {
                    "品类": v["品类"],
                    "单品名称": k,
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

# ---------- TAB 2 ----------
with tab2:
    st.markdown("#### 🎬 商业广告分镜与视觉资产编译工作台")
    st.caption("按影视工业流程配置标的、光学风格、开场节拍与交付时序，输出可执行拍摄指令。")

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
        st.caption("推荐调色芯片（点击填入，可继续自由改写）")
        if "custom_grade_input" not in st.session_state:
            st.session_state.custom_grade_input = ""
        grade_chip = st.pills(
            "调色预设",
            options=list(GRADE_PRESETS.keys()),
            key="grade_pills",
            label_visibility="collapsed",
        )
        apply_pill_to_input("grade_pills", "custom_grade_input", GRADE_PRESETS, grade_chip)
        custom_grade = st.text_input(
            "🎨 自定义调色与光影细节微调（选填，如：加州午后暖阳、复古冷调胶片）",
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
        st.caption("推荐开场动作芯片（点击填入，可继续自由改写）")
        if "custom_hook_input" not in st.session_state:
            st.session_state.custom_hook_input = ""
        hook_chip = st.pills(
            "钩子动作预设",
            options=list(HOOK_ACTION_PRESETS.keys()),
            key="hook_pills",
            label_visibility="collapsed",
        )
        apply_pill_to_input("hook_pills", "custom_hook_input", HOOK_ACTION_PRESETS, hook_chip)
        custom_hook_action = st.text_input(
            "⚡ 前3秒具体开场动作/台词脚本（选填，如：把商品狠狠摔在地毯上）",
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
            f"标的：{sel_name}（{prod_data['英文名']}）｜计费口径：{bill}｜"
            f"输出为纯英文工业拍摄指令，可直接复制交付。"
        )

# ---------- TAB 3 ----------
with tab3:
    st.markdown("#### 📥 适配【豆包海外视频报价表】数据导出中心")
    st.caption("将当前标的库按默认工业分镜配置打包为 Excel，便于对外报价。")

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

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        export_df.to_excel(writer, index=False, sheet_name="报价明细")
    excel_data = output.getvalue()

    st.download_button(
        label="📥 下载适配【豆包海外视频报价表】的标准 Excel (.xlsx)",
        data=excel_data,
        file_name="灵希AI_美区商业分镜拍摄指令导出表.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )
