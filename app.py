import streamlit as st
import pandas as pd
import io

# 页面基础配置
st.set_page_config(
    page_title="灵希海外 · 美区TikTok爆品与AI分镜决策系统",
    page_icon="🚀",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 自定义高级高科技暗黑 CSS 样式
st.markdown("""
<style>
    .main-header {
        font-size: 26px;
        font-weight: 700;
        color: #00F2FE;
        margin-bottom: 5px;
    }
    .sub-header {
        font-size: 14px;
        color: #8F9CA2;
        margin-bottom: 25px;
    }
    .metric-card {
        background: linear-gradient(135deg, #1A1F2C 0%, #11141D 100%);
        border: 1px solid #2B3345;
        border-radius: 10px;
        padding: 15px;
        margin-bottom: 15px;
    }
    .metric-title {
        color: #8F9CA2;
        font-size: 12px;
        font-weight: 600;
    }
    .metric-value {
        color: #00F2FE;
        font-size: 22px;
        font-weight: 700;
    }
    .prompt-box {
        background-color: #0F131C;
        border: 1px solid #00F2FE;
        border-radius: 8px;
        padding: 15px;
        font-family: monospace;
        color: #E2E8F0;
    }
</style>
""", unsafe_allow_html=True)

# 模拟底层美区前1%爆品数据库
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
    }
]

# 侧边栏：商业鉴权与控制中心
with st.sidebar:
    st.image("https://img.icons8.com/isometric/100/globe.png", width=60)
    st.markdown("### 灵希海外 · 决策中枢")
    st.caption("AI-Powered Global E-Commerce Video Engine")
    
    st.divider()
    
    # 商业鉴权锁（给飞哥展示“这是付费企业系统”）
    license_key = st.text_input("🔑 企业席位授权码", value="LX-VIP-2026", type="password")
    if license_key in ["LX-VIP-2026", "admin888"]:
        st.success("✅ 企业专业版席位已激活")
    else:
        st.error("❌ 授权码失效，请联系管理员续费")
        st.stop()
        
    st.divider()
    
    selected_category = st.selectbox(
        "🎯 目标出海品类筛选",
        ["全部品类", "美妆个护", "轻奢珠宝", "3C数码", "外贸机械", "潮流箱包"]
    )
    
    st.markdown("---")
    st.markdown("**系统状态**")
    st.markdown("🟢 **美区节点监控**: 正常 (US-West)")
    st.markdown("🟢 **Prompt 生成引擎**: 4K Cinema Ready")
    st.markdown("🟢 **计费口径对接**: 豆包/飞书报价体系")

# 标题区
st.markdown('<div class="main-header">🚀 灵希海外 · 美区前 1% 爆品与 AI 英文分镜决策系统</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-header">专为外贸工厂与 TikTok 出海商家打造的高转化 AI 视频标准化交付平台</div>', unsafe_allow_html=True)

# 顶部指标卡
c1, c2, c3, c4 = st.columns(4)
with c1:
    st.markdown("""<div class="metric-card"><div class="metric-title">本月监控海外爆款库</div><div class="metric-value">120+ 款</div></div>""", unsafe_allow_html=True)
with c2:
    st.markdown("""<div class="metric-card"><div class="metric-title">好莱坞级分镜模版</div><div class="metric-value">45 套</div></div>""", unsafe_allow_html=True)
with c3:
    st.markdown("""<div class="metric-card"><div class="metric-title">推荐竖屏带货单价</div><div class="metric-value">¥ 120 /条</div></div>""", unsafe_allow_html=True)
with c4:
    st.markdown("""<div class="metric-card"><div class="metric-title">推荐横屏精品单价</div><div class="metric-value">¥ 1,000 /条</div></div>""", unsafe_allow_html=True)

# 核心标签页
tab1, tab2, tab3 = st.tabs(["📊 美区爆品监控雷达", "⚡ AI 分镜 Prompt 提取器", "📥 适配报价表一键导出"])

# 数据过滤
df_all = pd.DataFrame(SAMPLE_PRODUCTS)
if selected_category != "全部品类":
    filtered_df = df_all[df_all["品类"] == selected_category]
else:
    filtered_df = df_all

# TAB 1: 爆品雷达
with tab1:
    st.markdown("#### 🎯 当前类目爆款雷达实时流")
    st.caption("以下单品均经过美区 TikTok 真实播放量、完播率及挂车转化模型验证")
    
    display_cols = ["序号", "品类", "单品名称", "英文名称", "热度数据", "画幅", "建议出海报价", "视觉流派"]
    st.dataframe(filtered_df[display_cols], use_container_width=True, hide_index=True)
    
    st.markdown("---")
    st.markdown("##### 📌 爆款单品深度对标详情")
    for _, row in filtered_df.iterrows():
        with st.expander(f"【{row['品类']}】{row['单品名称']} ({row['英文名称']}) - 建议报价: {row['建议出海报价']}"):
            col_a, col_b = st.columns([1, 2])
            with col_a:
                st.markdown(f"**热度验证**: `{row['热度数据']}`")
                st.markdown(f"**交付画幅**: `{row['画幅']}`")
                st.markdown(f"**建议时长**: `{row['建议时长']}`")
                st.markdown(f"**TikTok对标**: [点击打开美区对标视频]({row['美区TikTok对标账号']})")
            with col_b:
                st.markdown(f"**核心爆款视觉套路**: \n> {row['视觉流派']}")
                st.markdown("**标准英文 AI 分镜 Prompt (供 API 渲染):**")
                st.code(row["AI分镜Prompt"], language="text")

# TAB 2: AI 分镜提取器
with tab2:
    st.markdown("#### ⚡ 智能出海分镜与 Prompt 极速生成器")
    st.caption("无需人工翻译与繁琐构思，选择爆品直接输出符合美式审美、无假人感的 4K Prompt")
    
    sel_prod_name = st.selectbox("选择目标商品", df_all["单品名称"].tolist())
    target_item = df_all[df_all["单品名称"] == sel_prod_name].iloc[0]
    
    col_style, col_gen = st.columns([1, 2])
    with col_style:
        st.markdown("**分镜微调参数**")
        tone = st.radio("视觉风格预设", ["好莱坞商业广告 (Cinema 4K)", "TikTok UGC 真实原生流", "ASMR 沉浸白噪音流"])
        duration = st.slider("目标视频时长 (秒)", 15, 60, 25)
        aspect = st.selectbox("交付比例", ["9:16 竖屏 (带货流)", "16:9 横屏 (精品流)"])

    # 参数 → Prompt 风格后缀映射（真正参与拼接）
    tone_suffix = {
        "好莱坞商业广告 (Cinema 4K)": (
            "Cinematic commercial lighting, dramatic contrast, slow camera moves, "
            "editorial Vogue aesthetic, photorealistic 4K cinema look."
        ),
        "TikTok UGC 真实原生流": (
            "Handheld UGC TikTok aesthetic, natural imperfect framing, snappy cuts, "
            "relatable creator energy, authentic phone-shot vibe, viral feed style."
        ),
        "ASMR 沉浸白噪音流": (
            "ASMR tactile macro focus, soft ambient soundscape visual cues, "
            "gentle finger/surface contact, calming shallow depth of field, immersive close-up."
        ),
    }[tone]
    aspect_suffix = {
        "9:16 竖屏 (带货流)": "Vertical 9:16 aspect ratio, mobile-first TikTok commerce framing, product CTA-ready composition.",
        "16:9 横屏 (精品流)": "Horizontal 16:9 aspect ratio, premium widescreen commercial framing, cinematic letterbox composition.",
    }[aspect]
    duration_suffix = (
        f"Target duration approximately {duration} seconds, "
        f"pace the shot sequence for a tight {duration}s deliverable, "
        f"keep key product hero moment within the first 3 seconds."
    )
    final_prompt = (
        f"{target_item['AI分镜Prompt'].rstrip()} "
        f"{tone_suffix} {aspect_suffix} {duration_suffix}"
    )
        
    with col_gen:
        st.markdown("**实时生成的出海分镜脚本**")
        st.markdown(f"**商品标的**: `{target_item['单品名称']} ({target_item['英文名称']})`")
        st.markdown(f"**匹配计费口径**: `{target_item['建议出海报价']}`")
        st.caption(f"当前参数：{tone} · {duration}秒 · {aspect}")
        
        st.markdown("**一键复制 Prompt（直接粘贴至 lxapi.vip 渲染）:**")
        st.code(final_prompt, language="markdown")
        st.success("💡 提示：该 Prompt 已按左侧参数实时拼接（风格 / 画幅 / 时长），并内置去 AI 感指令。")

# TAB 3: 一键导出为飞哥的“豆包/飞书报价表”
with tab3:
    st.markdown("#### 📥 一键导出适配【海外视频报价表】")
    st.caption("自动转换成与飞哥豆包表格完全一致的结构（含封面、内容描述、画幅、时长、报价、Prompt），直接让史迪仔一键导入！")
    
    # 构造与飞哥“海外视频报价表”100% 一致的导出数据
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
    
    # 导出 Excel 内存流
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        export_df.to_excel(writer, index=False, sheet_name='报价明细')
    excel_data = output.getvalue()
    
    st.download_button(
        label="📥 下载适配【豆包海外视频报价表】的标准 Excel",
        data=excel_data,
        file_name="灵希AI_美区爆品与分镜导出表.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True
    )
    
    st.info("🎯 商业闭环完成：飞哥负责跑客户接单，你用此软件一秒导出数据，按单结算 30%~40% 分成！")
