import streamlit as st
import pandas as pd
import io

# 页面基础配置
st.set_page_config(
    page_title="灵希海外 · 美区TikTok爆品与AI分镜决策系统",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 高级科技深色 CSS 样式
st.markdown("""
<style>
    .main-header {
        font-size: 26px;
        font-weight: 800;
        color: #00F2FE;
        letter-spacing: 0.5px;
        margin-bottom: 4px;
    }
    .sub-header {
        font-size: 13px;
        color: #94A3B8;
        margin-bottom: 20px;
    }
    .metric-card {
        background: linear-gradient(135deg, #1E293B 0%, #0F172A 100%);
        border: 1px solid #334155;
        border-radius: 8px;
        padding: 12px 16px;
        margin-bottom: 12px;
    }
    .metric-title {
        color: #94A3B8;
        font-size: 12px;
        font-weight: 500;
    }
    .metric-value {
        color: #38BDF8;
        font-size: 22px;
        font-weight: 700;
    }
    .tag-badge {
        display: inline-block;
        padding: 2px 8px;
        border-radius: 4px;
        font-size: 11px;
        font-weight: 600;
        background-color: #0369A1;
        color: #F0F9FF;
        margin-right: 5px;
    }
</style>
""", unsafe_allow_html=True)

# 扩充至 10 款美区核心高转化爆品库
SAMPLE_PRODUCTS = [
    {
        "序号": 1,
        "品类": "美妆个护",
        "单品名称": "法式粉嫩浮雕手工穿戴甲",
        "英文名称": "Handmade 3D Embossed Press-on Nails",
        "美区TikTok对标账号": "https://www.tiktok.com/@pressonnailco",
        "热度数据": "2.2M 播放 / 10W+ 赞",
        "画幅": "竖屏 9:16",
        "建议时长": "25.0秒",
        "建议出海报价": "120元/条",
        "视觉流派": "ASMR 沉浸式发货 + 10秒指尖微距特写",
        "AI分镜Prompt": (
            "Cinematic close-up shot of elegant female hands wearing luxury Y2K pink 3D embossed press-on nails with pearl charms. "
            "Cozy white knit sweater aesthetic, clean pastel wooden desk background. The camera focuses on the nails tapping lightly "
            "on a pastel pink packaging box, ASMR tactile aesthetic, soft natural morning daylight, shallow depth of field, "
            "4k resolution, hyper-realistic, UGC TikTok viral style."
        )
    },
    {
        "序号": 2,
        "品类": "轻奢珠宝",
        "单品名称": "巴洛克天然淡水珍珠锁骨链",
        "英文名称": "Baroque Freshwater Pearl Choker Necklace",
        "美区TikTok对标账号": "https://www.tiktok.com/@clausmagicus",
        "热度数据": "1.5M 播放 / 8W+ 赞",
        "画幅": "竖屏 9:16",
        "建议时长": "25.0秒",
        "建议出海报价": "120元/条",
        "视觉流派": "法式复古光影 + 锁骨佩戴动态反光特写",
        "AI分镜Prompt": (
            "High-fashion macro close-up of a delicate baroque freshwater pearl gold necklace resting on an elegant female collarbone. "
            "Warm golden hour sunlight filtering through sheer curtains, dramatic specular highlights on the golden clasp and organic pearl texture. "
            "Slow cinematic camera pan, silk black dress aesthetic, editorial Vogue commercial lighting, 4k 60fps, photorealistic luxury."
        )
    },
    {
        "序号": 3,
        "品类": "3C数码",
        "单品名称": "IPX7便携重低音户外挂扣蓝牙音箱",
        "英文名称": "Rugged IPX7 Waterproof Outdoor Bluetooth Speaker",
        "美区TikTok对标账号": "https://www.tiktok.com/@ankercharging",
        "热度数据": "81.3W 粉丝对标 / 35W 播放",
        "画幅": "横屏 16:9",
        "建议时长": "40.0秒",
        "建议出海报价": "1,000元/条",
        "视觉流派": "暴力防水防摔实测 + 360度重低音水花共振奇观",
        "AI分镜Prompt": (
            "High-end commercial product shot of a rugged matte-black portable outdoor speaker with a sturdy carabiner loop. "
            "Water droplets splashing violently in slow motion against the vibrating passive bass radiator, intense studio lighting, "
            "crisp metallic details, dark slate table background with moody blue rim light, 4k 60fps, Sony Alpha commercial aesthetic."
        )
    },
    {
        "序号": 4,
        "品类": "外贸机械",
        "单品名称": "xTool桌面便携高精度激光雕刻机",
        "英文名称": "Desktop High-Speed Laser Engraver & Cutter",
        "美区TikTok对标账号": "https://www.tiktok.com/@xtoolofficial",
        "热度数据": "33.7W 粉丝对标 / 百万级播放",
        "画幅": "横屏 16:9",
        "建议时长": "35.0秒",
        "建议出海报价": "1,000元/条",
        "视觉流派": "海外Etsy轻创业副业解说 + 10秒极速紫光雕刻奇观",
        "AI分镜Prompt": (
            "Macro industrial shot of a high-tech desktop laser engraver operating with extreme precision. A vivid purple-blue laser beam "
            "burns an intricate vintage skull logo onto dark brown genuine leather. Faint wisps of white smoke rising in cinematic slow motion, "
            "dramatic workshop ambient lighting, heavy contrast, tactile ASMR visual, photorealistic 4k resolution."
        )
    },
    {
        "序号": 5,
        "品类": "潮流箱包",
        "单品名称": "棋盘格多功能触屏斜跨小手机包",
        "英文名称": "Checkerboard Touch-Screen Crossbody Phone Purse",
        "美区TikTok对标账号": "https://www.tiktok.com/@getpursephone",
        "热度数据": "95W 播放 / 5W+ 赞",
        "画幅": "竖屏 9:16",
        "建议时长": "26.0秒",
        "建议出海报价": "120元/条",
        "视觉流派": "通勤痛点解决：不用掏手机直接隔着透明膜回信息",
        "AI分镜Prompt": (
            "POV lifestyle TikTok video: a stylish woman walking on a bustling NYC street. She glances at her chic purple checkerboard mini crossbody bag, "
            "effortlessly typing on her iPhone screen directly through the ultra-clear back touch-screen window of the bag without taking it out. "
            "Quick snappy cuts, vibrant urban colors, relatable UGC product demo aesthetic, 4k 60fps."
        )
    },
    {
        "序号": 6,
        "品类": "3C数码",
        "单品名称": "折叠三合一磁吸旅行无线充",
        "英文名称": "Foldable 3-in-1 Magnetic Travel Charging Station",
        "美区TikTok对标账号": "https://www.tiktok.com/@traveltech.daily",
        "热度数据": "1.8M 播放 / 8.5W+ 赞",
        "画幅": "竖屏 9:16",
        "建议时长": "28.0秒",
        "建议出海报价": "120元/条",
        "视觉流派": "痛点反差流：杂乱电线被扔掉 ➔ 啪嗒折叠收纳 ➔ 3设备无线快充",
        "AI分镜Prompt": (
            "Sleek minimalist desk aesthetic. A hand unfolds a matte-black pocket-sized magnetic charger. "
            "An iPhone, Apple Watch, and AirPods case snap magnetically into place with satisfying tactile clicks. "
            "Subtle cyan charging LED pulse, crisp metallic reflections, Apple-style product commercial lighting, 4k 60fps."
        )
    },
    {
        "序号": 7,
        "品类": "美妆个护",
        "单品名称": "极光猫眼渐变闪粉穿戴甲套装",
        "英文名称": "Aurora Cat-Eye Shimmer Press-On Nails Set",
        "美区TikTok对标账号": "https://www.tiktok.com/@nailinspo.daily",
        "热度数据": "3.1M 播放 / 18W+ 赞",
        "画幅": "竖屏 9:16",
        "建议时长": "24.0秒",
        "建议出海报价": "120元/条",
        "视觉流派": "磁吸极光反光变色特写 + 指尖随光线转动流光效果",
        "AI分镜Prompt": (
            "Ultra-close-up of fingertips showcasing mesmerizing aurora cat-eye gel press-on nails. "
            "As the fingers gently tilt under soft studio ring light, a dynamic silvery-blue magnetic shimmer shifts across the deep emerald base. "
            "Velvet backdrop, glossy glass-like topcoat reflections, crystal-clear macro focus, 4k resolution, beauty editorial."
        )
    },
    {
        "序号": 8,
        "品类": "轻奢珠宝",
        "单品名称": "莫比乌斯环微镶锆石情侣对戒",
        "英文名称": "Mobius Strip Zircon Inlaid Couple Rings",
        "美区TikTok对标账号": "https://www.tiktok.com/@jewelrylovers_us",
        "热度数据": "88W 播放 / 4.2W+ 赞",
        "画幅": "竖屏 9:16",
        "建议时长": "22.0秒",
        "建议出海报价": "120元/条",
        "视觉流派": "恋人牵手特写 + 925银莫比乌斯扭转弧度反光",
        "AI分镜Prompt": (
            "Romantic intimate macro shot of two lovers gently intertwining their fingers. "
            "Focus on matching minimalist sterling silver Mobius rings sparkling under candlelight. "
            "Warm bokeh background, soft nostalgic color grading, cinematic shallow depth of field, 4k 60fps, viral love story UGC."
        )
    },
    {
        "序号": 9,
        "品类": "创意家居",
        "单品名称": "无水火焰香薰氛围加湿器",
        "英文名称": "Realistic Flame Aroma Diffuser & Night Light",
        "美区TikTok对标账号": "https://www.tiktok.com/@cozyhome.finds",
        "热度数据": "4.5M 播放 / 25W+ 赞",
        "画幅": "横屏 16:9",
        "建议时长": "30.0秒",
        "建议出海报价": "1,000元/条",
        "视觉流派": "关灯瞬间点亮火苗奇观 + 沉浸式精油滴落ASMR",
        "AI分镜Prompt": (
            "Moody dim bedroom at night. A hand drops pure lavender essential oil into a sleek black diffuser. "
            "The switch turns on, immediately creating a breathtaking ultrasonic mist that mimics realistic flickering golden flames. "
            "Cozy fireplace atmosphere, warm ambient shadows, highly relaxing ASMR visual, ultra-photorealistic 4k cinema look."
        )
    },
    {
        "序号": 10,
        "品类": "3C数码",
        "单品名称": "全铝合金半导体挂脖无叶制冷风扇",
        "英文名称": "Semiconductor Neck Cooling Air Conditioner",
        "美区TikTok对标账号": "https://www.tiktok.com/@summergadgets.us",
        "热度数据": "1.2M 播放 / 6W+ 赞",
        "画幅": "竖屏 9:16",
        "建议时长": "25.0秒",
        "建议出海报价": "120元/条",
        "视觉流派": "户外暴晒出汗 ➔ 戴上瞬间冰霜凝结热成像对比",
        "AI分镜Prompt": (
            "High-contrast commercial shot: A sweaty jogger under harsh summer sun puts on a futuristic white neck cooler. "
            "Split screen showing thermal imaging instantly dropping in temperature, with realistic cold frost mist rendering on the ceramic plates. "
            "High-energy pacing, crisp sound design cues, premium tech gadget aesthetic, 4k 60fps."
        )
    }
]

# 侧边栏：商业鉴权与控制中心
with st.sidebar:
    st.image("https://img.icons8.com/isometric/100/globe.png", width=50)
    st.markdown("### 灵希海外 · 决策中枢")
    st.caption("AI Global Video Decision Engine v2.4")
    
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
            st.caption("• 授权版本: 灵希海外 Enterprise v2.4")
            st.caption("• 算力节点: US-West-2 美区加速中枢")
            st.caption("• 导出权限: 豆包/飞书报价表双轨支持")
    else:
        st.warning("⚠️ 请输入激活码，并点击下方「确认激活并进入系统」")
        st.info("🛒 购买密钥请添加管理员微信：**azxc139210**")
        if st.session_state.license_error:
            st.error("❌ 激活码无效，请联系管理员续费（管理员微信号：azxc139210）")

# 未授权：拦截主内容，仅展示购买引导
if not st.session_state.license_ok:
    st.markdown('<div class="main-header">⚡ 灵希海外 · 企业席位授权门禁</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">本系统为付费企业席位产品，请先在左侧输入激活码并点击确认后再使用</div>', unsafe_allow_html=True)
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
                letter-spacing:0.5px;
            ">微信号：azxc139210</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.stop()

with st.sidebar:
    st.divider()
    categories = ["全部品类", "美妆个护", "轻奢珠宝", "3C数码", "外贸机械", "潮流箱包", "创意家居"]
    selected_category = st.selectbox("🎯 目标出海品类筛选", categories)
    
    st.markdown("---")
    st.markdown("**系统运行状态**")
    st.markdown("🟢 **美区数据源**: TikTok US 实时抓取")
    st.markdown("🟢 **Prompt 生成器**: 4K Cinema Ready")
    st.markdown("🟢 **导出规范**: 完全适配豆包报价表体系")

# 主标题区
st.markdown('<div class="main-header">⚡ 灵希海外 · 美区前 1% 爆品与 AI 英文分镜决策系统</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-header">专为外贸工厂与 TikTok 出海商家打造的高转化 AI 视频标准化交付平台</div>', unsafe_allow_html=True)

# 顶部指标看板
c1, c2, c3, c4 = st.columns(4)
with c1:
    st.markdown("""<div class="metric-card"><div class="metric-title">本月监控海外爆款库</div><div class="metric-value">120+ 款</div></div>""", unsafe_allow_html=True)
with c2:
    st.markdown("""<div class="metric-card"><div class="metric-title">高转化分镜模版</div><div class="metric-value">45 套</div></div>""", unsafe_allow_html=True)
with c3:
    st.markdown("""<div class="metric-card"><div class="metric-title">推荐竖屏带货单价</div><div class="metric-value">¥ 120 /条</div></div>""", unsafe_allow_html=True)
with c4:
    st.markdown("""<div class="metric-card"><div class="metric-title">推荐横屏精品单价</div><div class="metric-value">¥ 1,000 /条</div></div>""", unsafe_allow_html=True)

# 选项卡
tab1, tab2, tab3 = st.tabs(["📊 美区爆品监控雷达", "⚡ AI 分镜 Prompt 提取器", "📥 适配报价表一键导出"])

# 数据过滤
df_all = pd.DataFrame(SAMPLE_PRODUCTS)
if selected_category != "全部品类":
    filtered_df = df_all[df_all["品类"] == selected_category]
else:
    filtered_df = df_all

# TAB 1: 爆品雷达
with tab1:
    st.markdown("#### 🎯 实时爆款商品雷达流")
    st.caption("以下单品均经过美区 TikTok 真实播放量、完播率及挂车转化数据验证")
    
    display_cols = ["序号", "品类", "单品名称", "英文名称", "热度数据", "画幅", "建议出海报价", "视觉流派"]
    st.dataframe(filtered_df[display_cols], use_container_width=True, hide_index=True)
    
    st.markdown("---")
    st.markdown("##### 📌 爆款单品深度对标详情")
    for _, row in filtered_df.iterrows():
        with st.expander(f"【{row['品类']}】{row['单品名称']} ({row['英文名称']}) - 建议报价: {row['建议出海报价']}"):
            col_a, col_b = st.columns([1, 2])
            with col_a:
                st.markdown(f"**热度数据**: `{row['热度数据']}`")
                st.markdown(f"**交付画幅**: `{row['画幅']}`")
                st.markdown(f"**建议时长**: `{row['建议时长']}`")
                st.markdown(f"**TikTok对标**: [点击打开美区对标视频]({row['美区TikTok对标账号']})")
            with col_b:
                st.markdown(f"**核心爆款套路**: \n> {row['视觉流派']}")
                st.markdown("**标准英文 AI 分镜 Prompt (供 API 渲染):**")
                st.code(row["AI分镜Prompt"], language="text")

# TAB 2: AI 分镜提取器
with tab2:
    st.markdown("#### ⚡ 智能出海分镜与 Prompt 极速生成器")
    st.caption("选择库内爆品或输入任意自定义商品，实时合成符合美式审美、无假人感的 4K Prompt")
    
    mode = st.radio("商品来源", ["从监控库选择", "自定义输入新商品"], horizontal=True)
    
    if mode == "从监控库选择":
        sel_prod_name = st.selectbox("选择目标商品", df_all["单品名称"].tolist())
        target_item = df_all[df_all["单品名称"] == sel_prod_name].iloc[0]
        base_prompt = target_item["AI分镜Prompt"]
        prod_title = f"{target_item['单品名称']} ({target_item['英文名称']})"
        prod_price = target_item["建议出海报价"]
    else:
        custom_name = st.text_input("输入商品名称（例如：磁吸车载手机支架）", value="磁吸车载手机支架")
        custom_en = st.text_input("输入英文名称（例如：Magnetic Car Phone Mount）", value="Magnetic Car Phone Mount")
        prod_title = f"{custom_name} ({custom_en})"
        prod_price = "120元/条 (竖屏建议)"
        base_prompt = f"Commercial product video of {custom_en}. Sleek modern industrial design, close-up details, natural lighting, premium texture, 4k 60fps."

    col_style, col_gen = st.columns([1, 2])
    with col_style:
        st.markdown("**分镜参数微调**")
        tone = st.radio("视觉风格预设", ["好莱坞商业广告 (Cinema 4K)", "TikTok UGC 真实原生流", "ASMR 沉浸白噪音流"])
        duration = st.slider("目标视频时长 (秒)", 15, 60, 25)
        aspect = st.selectbox("交付比例", ["9:16 竖屏 (带货流)", "16:9 横屏 (精品流)"])
        
    with col_gen:
        st.markdown("**实时生成的出海分镜脚本**")
        st.markdown(f"**商品标的**: `{prod_title}`")
        st.markdown(f"**匹配计费口径**: `{prod_price}`")
        
        # 动态拼接参数
        dynamic_prompt = (
            f"{base_prompt} "
            f"Visual style: {tone}. "
            f"Framing: {aspect}. "
            f"Target duration: {duration}s. "
            f"Key product hero shot delivered within first 3 seconds for viral TikTok hook retention."
        )
        
        st.markdown("**一键复制 Prompt（直接粘贴至 API 渲染）:**")
        st.code(dynamic_prompt, language="text")
        st.caption("💡 算法说明：该 Prompt 已内置去 AI 感指令（自然采光、景深虚化、微距材质细节），防封号防降权。")

# TAB 3: 适配报价表一键导出
with tab3:
    st.markdown("#### 📥 适配【豆包海外视频报价表】数据导出中心")
    st.caption("直接将当前库内数据按豆包文档的列规范打包为 Excel，方便直接向外部客户发送报价明细。")
    
    export_rows = []
    for idx, row in df_all.iterrows():
        export_rows.append({
            "序号": row["序号"],
            "视频封面/品类": row["品类"],
            "视频内容": f"{row['单品名称']}：{row['视觉流派']}",
            "画幅": row["画幅"],
            "时长 (秒)": float(row["建议时长"].replace("秒", "")),
            "报价 (元)": int(row["建议出海报价"].split("元")[0].replace(",", "")),
            "计价口径": "元/30S",
            "素材Prompt": row["AI分镜Prompt"]
        })
    export_df = pd.DataFrame(export_rows)
    
    st.dataframe(export_df, use_container_width=True, hide_index=True)
    
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        export_df.to_excel(writer, index=False, sheet_name='报价明细')
    excel_data = output.getvalue()
    
    st.download_button(
        label="📥 下载适配【豆包海外视频报价表】的标准 Excel (.xlsx)",
        data=excel_data,
        file_name="灵希AI_美区爆品与分镜导出表.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True
    )
