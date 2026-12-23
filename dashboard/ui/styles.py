"""全站样式表（单一样式入口）。

设计原则：
* 只做“外观层”定制，不动 Streamlit 的交互机制（radio / slider / selectbox 全是原生组件）；
* 颜色、圆角、阴影全部来自 `tokens.py`，页面里不再出现裸颜色值；
* 所有布局用 CSS Grid / Flex 自适应，缩窄窗口时自动降列，不产生横向滚动。
"""
from __future__ import annotations

from dashboard.ui import tokens as T


def _icon(path_d: str) -> str:
    """把 24x24 线性图标转成 CSS mask，颜色跟随文字色。"""
    svg = (
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' "
        "stroke='black' stroke-width='1.7' stroke-linecap='round' stroke-linejoin='round'>"
        f"{path_d}</svg>"
    )
    return f"url(\"data:image/svg+xml;utf8,{svg}\")"


# 6 个导航图标（网格 / 柱状 / 地图 / 趋势 / 调度 / 文档），线性风格
NAV_ICONS = [
    "<rect x='3' y='3' width='7' height='7' rx='1.5'/><rect x='14' y='3' width='7' height='7' rx='1.5'/>"
    "<rect x='3' y='14' width='7' height='7' rx='1.5'/><rect x='14' y='14' width='7' height='7' rx='1.5'/>",
    "<path d='M4 20V10M10 20V4M16 20v-7M22 20H2'/>",
    "<path d='M9 3 3 5v16l6-2 6 2 6-2V3l-6 2-6-2Z'/><path d='M9 3v16M15 5v16'/>",
    "<path d='M3 17l5-6 4 3 5-7 4 4'/><path d='M3 21h18'/>",
    "<path d='M12 3v3M12 18v3M3 12h3M18 12h3'/><circle cx='12' cy='12' r='4'/>",
    "<path d='M7 3h7l4 4v14H7z'/><path d='M14 3v4h4'/><path d='M10 12h5M10 16h5'/>",
]


def _nav_icon_rules() -> str:
    rules = []
    for idx, d in enumerate(NAV_ICONS, start=1):
        rules.append(
            f'[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child({idx}) '
            f'label[data-testid="stRadioOption"]::before'
            f'{{-webkit-mask-image:{_icon(d)};mask-image:{_icon(d)};}}'
        )
    return "\n".join(rules)


CSS = f"""
<style>
/* ---------------------------------------------------------------- 基础 */
html, body, [class*="css"] {{font-family: {T.FONT_STACK};}}
.stApp {{background: {T.BG}; color: {T.TEXT};}}
.block-container {{padding: 2.2rem 2.4rem 3rem; max-width: 1380px;}}
h1, h2, h3, h4, h5 {{color: {T.TEXT}; font-family: {T.FONT_STACK}; letter-spacing: -.01em;}}
a {{color: {T.BLUE};}}
[data-testid="stHeader"] {{background: transparent; height: 0;}}
[data-testid="stToolbar"], [data-testid="stAppDeployButton"], [data-testid="stDecoration"] {{display: none;}}
#MainMenu, footer {{visibility: hidden;}}
hr {{border-color: {T.BORDER};}}

/* ---------------------------------------------------------------- 侧边栏 */
[data-testid="stSidebar"] {{
    background: {T.CARD};
    border-right: 1px solid {T.BORDER};
    min-width: 268px; max-width: 268px;
}}
[data-testid="stSidebar"] > div {{padding-top: .2rem;}}
[data-testid="stSidebarUserContent"] {{padding: 0 .85rem 1.2rem;}}
[data-testid="stSidebarCollapseButton"] button,
[data-testid="stSidebarCollapsedControl"] button {{color: {T.TEXT_2};}}

/* 品牌区 */
.ub-brand {{display:flex; align-items:center; gap:10px; padding: 18px 10px 14px;}}
.ub-brand .mark {{
    width: 34px; height: 34px; border-radius: 10px; flex: 0 0 34px;
    background: linear-gradient(135deg, {T.NAVY} 0%, {T.BLUE} 100%);
    display:flex; align-items:center; justify-content:center;
    box-shadow: 0 2px 6px rgba(23,50,77,.18);
}}
.ub-brand .mark svg {{width: 20px; height: 20px; stroke: #fff; fill: none; stroke-width: 1.8;}}
.ub-brand .name {{font-size: .95rem; font-weight: 680; color: {T.NAVY}; line-height: 1.15;}}
.ub-brand .sub {{font-size: .68rem; color: {T.TEXT_2}; margin-top: 2px; letter-spacing: .02em;}}
.ub-navlabel {{
    font-size: .68rem; font-weight: 650; color: #9AA6B8; letter-spacing: .1em;
    text-transform: uppercase; padding: 6px 12px 4px;
}}

/* 导航（原生 radio，只改外观） */
[data-testid="stSidebar"] [data-testid="stRadio"] [data-testid="stWidgetLabel"] {{display:none;}}
[data-testid="stSidebar"] [data-testid="stRadioGroup"] {{gap: 2px;}}
[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div {{padding: 0;}}
[data-testid="stSidebar"] label[data-testid="stRadioOption"] {{
    display: flex; align-items: center; gap: 10px;
    padding: 9px 12px; margin: 0; border-radius: 10px;
    color: {T.TEXT_2}; font-size: .86rem; font-weight: 520;
    cursor: pointer; transition: background .15s ease, color .15s ease;
    position: relative; border: 1px solid transparent; width: 100%;
}}
/* 隐藏原生圆点，只留自绘图标 */
[data-testid="stSidebar"] label[data-testid="stRadioOption"] > div > div:first-child {{display: none;}}
[data-testid="stSidebar"] label[data-testid="stRadioOption"] p {{
    font-size: .86rem; color: inherit; margin: 0; font-weight: inherit;
}}
[data-testid="stSidebar"] label[data-testid="stRadioOption"]::before {{
    content: ""; width: 18px; height: 18px; flex: 0 0 18px;
    background-color: currentColor; opacity: .7;
    -webkit-mask-repeat: no-repeat; mask-repeat: no-repeat;
    -webkit-mask-position: center; mask-position: center;
    -webkit-mask-size: 18px 18px; mask-size: 18px 18px;
}}
{_nav_icon_rules()}
[data-testid="stSidebar"] label[data-testid="stRadioOption"]:hover {{
    background: #F2F5FA; color: {T.NAVY};
}}
[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"] {{
    background: {T.TINT_BLUE}; color: {T.BLUE};
    border-color: #DCE7FB; font-weight: 640;
}}
[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"]::before {{opacity: 1;}}

/* 侧边栏内的分隔与状态卡 */
.ub-side-sep {{height: 1px; background: {T.BORDER}; margin: 14px 6px 12px;}}
.ub-status {{
    border: 1px solid {T.BORDER}; border-radius: {T.RADIUS_SM}px;
    background: linear-gradient(180deg, #FBFCFE 0%, #FFFFFF 100%);
    padding: 12px; display: flex; flex-direction: column; gap: 9px;
}}
.ub-status .row {{display:flex; align-items:flex-start; gap:8px; font-size: .72rem; color:{T.TEXT_2};}}
.ub-status .row b {{color: {T.TEXT}; font-weight: 600;}}
.ub-status .dot {{width:7px; height:7px; border-radius:50%; margin-top:5px; flex:0 0 7px;}}
.ub-status .dot.ok {{background:{T.SUCCESS}; box-shadow:0 0 0 3px {T.TINT_SUCCESS};}}
.ub-status .dot.bad {{background:{T.DANGER}; box-shadow:0 0 0 3px {T.TINT_DANGER};}}
.ub-foot {{font-size: .68rem; color: #9AA6B8; padding: 10px 6px 0; line-height: 1.6;}}

/* ---------------------------------------------------------------- 顶部标题区 */
.ub-head {{margin-bottom: 18px;}}
.ub-crumb {{font-size: .7rem; color: #9AA6B8; letter-spacing: .06em; text-transform: uppercase; margin-bottom: 6px;}}
.ub-head h1 {{
    font-size: 1.62rem !important; font-weight: 700; color: {T.NAVY};
    margin: 0 0 4px; line-height: 1.25;
}}
.ub-head .desc {{font-size: .86rem; color: {T.TEXT_2}; margin: 0;}}
.ub-meta {{display:flex; flex-wrap: wrap; gap: 8px; margin-top: 12px;}}
.ub-chip {{
    display:inline-flex; align-items:center; gap:6px;
    background: {T.CARD}; border: 1px solid {T.BORDER}; border-radius: 999px;
    padding: 4px 11px; font-size: .72rem; color: {T.TEXT_2}; white-space: nowrap;
}}
.ub-chip b {{color: {T.TEXT}; font-weight: 620;}}
.ub-chip .d {{width:6px;height:6px;border-radius:50%;background:{T.SUCCESS};}}

/* ---------------------------------------------------------------- 卡片与 KPI */
.ub-section {{display:flex; align-items:baseline; justify-content:space-between; gap:12px;
              margin: 22px 0 10px;}}
.ub-section h3 {{font-size: 1rem !important; font-weight: 660; color: {T.NAVY}; margin: 0;}}
.ub-section .hint {{font-size: .74rem; color: {T.TEXT_2};}}

.kpi-grid {{
    display: grid; gap: 12px;
    grid-template-columns: repeat(auto-fit, minmax(178px, 1fr));
}}
.kpi {{
    background: {T.CARD}; border: 1px solid {T.BORDER}; border-radius: {T.RADIUS}px;
    padding: 14px 16px 13px; box-shadow: {T.SHADOW};
    transition: box-shadow .18s ease, transform .18s ease, border-color .18s ease;
    position: relative; overflow: hidden;
}}
.kpi:hover {{box-shadow: {T.SHADOW_HOVER}; transform: translateY(-1px); border-color: #D9E3F1;}}
.kpi .top {{display:flex; align-items:center; justify-content:space-between; gap:8px;}}
.kpi .label {{font-size: .74rem; color: {T.TEXT_2}; font-weight: 520; letter-spacing: .01em;}}
.kpi .ico {{
    width: 26px; height: 26px; border-radius: 8px; display:flex; align-items:center;
    justify-content:center; background: {T.TINT_BLUE}; color: {T.BLUE}; flex: 0 0 26px;
}}
.kpi .ico svg {{width: 15px; height: 15px; stroke: currentColor; fill: none; stroke-width: 1.8;}}
.kpi .value {{
    font-size: 1.5rem; font-weight: 700; color: {T.NAVY}; line-height: 1.15;
    margin-top: 8px; white-space: nowrap; font-variant-numeric: tabular-nums;
    letter-spacing: -.02em;
}}
.kpi .value .unit {{font-size: .82rem; font-weight: 600; color: {T.TEXT_2}; margin-left: 3px;}}
.kpi.sm .value {{font-size: 1.13rem; letter-spacing: -.01em;}}
.kpi.sm .value .unit {{font-size: .74rem;}}
.kpi .hint {{font-size: .72rem; color: #97A2B4; margin-top: 5px;}}
.kpi .bar {{position:absolute; left:0; top:0; bottom:0; width:3px; background:{T.BLUE}; opacity:.9;}}
.kpi.teal .ico {{background:{T.TINT_TEAL}; color:{T.TEAL};}}
.kpi.teal .bar {{background:{T.TEAL};}}
.kpi.navy .ico {{background:{T.TINT_NAVY}; color:{T.NAVY};}}
.kpi.navy .bar {{background:{T.NAVY};}}

/* 通用面板 */
.ub-panel {{
    background:{T.CARD}; border:1px solid {T.BORDER}; border-radius:{T.RADIUS}px;
    padding: 6px 10px 2px; box-shadow: {T.SHADOW}; margin-bottom: 4px;
}}

/* 说明条 / 提示条 */
.ub-note {{
    background:{T.TINT_BLUE}; border-left:3px solid {T.BLUE}; border-radius: 8px;
    padding: 10px 14px; color:#2B4A72; font-size:.8rem; line-height:1.65;
}}
.ub-warn {{
    background:{T.TINT_WARNING}; border-left:3px solid {T.WARNING}; border-radius: 8px;
    padding: 10px 14px; color:#7A5320; font-size:.8rem; line-height:1.65;
}}
.ub-badge {{
    display:inline-block; padding: 2px 9px; border-radius: 999px; font-size:.7rem;
    font-weight: 620; letter-spacing:.01em;
}}
.ub-badge.ok {{background:{T.TINT_SUCCESS}; color:{T.SUCCESS};}}
.ub-badge.warn {{background:{T.TINT_WARNING}; color:#A9701F;}}
.ub-badge.bad {{background:{T.TINT_DANGER}; color:{T.DANGER};}}
.ub-badge.info {{background:{T.TINT_BLUE}; color:{T.BLUE};}}

/* ---------------------------------------------------------------- 控件 */
.stButton > button, .stDownloadButton > button {{
    border-radius: 10px; border: 1px solid {T.BORDER}; background: {T.CARD};
    color: {T.TEXT}; font-size: .82rem; font-weight: 560; padding: .42rem .9rem;
    box-shadow: 0 1px 1px rgba(23,50,77,.03); transition: all .15s ease;
}}
.stButton > button:hover, .stDownloadButton > button:hover {{
    border-color: #C9D8F2; color: {T.BLUE}; background: #FBFCFF;
}}
.stButton > button[kind="primary"] {{
    background: {T.BLUE}; border-color: {T.BLUE}; color: #fff;
}}
.stButton > button[kind="primary"]:hover {{background:#2A68E0; color:#fff;}}

[data-testid="stSelectbox"] > div > div, [data-baseweb="select"] > div {{
    border-radius: 10px !important; border-color: {T.BORDER} !important;
    background: {T.CARD} !important; font-size: .84rem !important;
}}
[data-baseweb="select"] [data-testid="stMarkdownContainer"] p {{font-size:.84rem;}}
[data-testid="stSlider"] [role="slider"] {{background: {T.BLUE} !important;}}
[data-testid="stSlider"] [data-baseweb="slider"] div[style*="background"] {{background: {T.BLUE};}}
[data-testid="stRadio"] > div[role="radiogroup"] {{gap: 14px;}}
.stSlider label p, .stSelectbox label p, .stRadio label p {{font-size: .76rem; color:{T.TEXT_2};}}

[data-testid="stDataFrame"] {{
    border: 1px solid {T.BORDER}; border-radius: {T.RADIUS_SM}px; overflow: hidden;
    background: {T.CARD};
}}
[data-testid="stMetricValue"] {{font-size: 1.3rem; color: {T.NAVY}; font-weight: 680;}}
[data-testid="stExpander"] {{
    border: 1px solid {T.BORDER}; border-radius: {T.RADIUS_SM}px; background: {T.CARD};
}}

/* Plotly 容器统一留白 */
[data-testid="stPlotlyChart"] {{border-radius: {T.RADIUS_SM}px; overflow: hidden;}}
.js-plotly-plot .plotly .modebar {{opacity: .25; transition: opacity .2s;}}
.js-plotly-plot:hover .plotly .modebar {{opacity: .85;}}

/* 内嵌 Markdown 报告（模型评价等）的排版约束：只收紧正文标题，不动页头与区块标题 */
[data-testid="stMarkdownContainer"] h1:not(.page-title) {{
    font-size: 1.05rem !important; color: {T.NAVY}; font-weight: 660;
    margin: 1.2em 0 .4em; letter-spacing: -.01em;
}}
[data-testid="stMarkdownContainer"] h2 {{
    font-size: 1rem !important; color: {T.NAVY}; font-weight: 650; margin: 1.1em 0 .35em;
}}
[data-testid="stMarkdownContainer"] h3:not(.sec-title) {{
    font-size: .92rem !important; color: {T.TEXT}; font-weight: 620; margin: 1em 0 .3em;
}}
[data-testid="stVerticalBlockBorderWrapper"] [data-testid="stMarkdownContainer"] p,
[data-testid="stVerticalBlockBorderWrapper"] [data-testid="stMarkdownContainer"] li {{
    font-size: .82rem; color: #48566B; line-height: 1.75;
}}
[data-testid="stMarkdownContainer"] table {{
    border-collapse: collapse; font-size: .78rem; margin: .4rem 0 1rem;
}}
[data-testid="stMarkdownContainer"] th {{
    background: #F7F9FC; color: {T.NAVY}; font-weight: 620; text-align: left;
}}
[data-testid="stMarkdownContainer"] th,
[data-testid="stMarkdownContainer"] td {{
    border: 1px solid {T.BORDER}; padding: 6px 10px;
}}

/* ---------------------------------------------------------------- 响应式 */
@media (max-width: 1280px) {{
    .block-container {{padding: 1.8rem 1.4rem 2.4rem;}}
}}
@media (max-width: 980px) {{
    .block-container {{padding: 1.4rem 1rem 2rem;}}
    .ub-head h1 {{font-size: 1.4rem !important;}}
    .kpi-grid {{grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));}}
}}
@media (max-width: 760px) {{
    /* 窄屏：整体改为「顶部导航 + 单列内容」，侧栏不再挤占横向空间 */
    [data-testid="stAppViewContainer"] {{flex-direction: column !important;}}
    [data-testid="stSidebar"] {{
        position: static !important; transform: none !important;
        width: 100% !important; min-width: 0 !important; max-width: none !important;
        height: auto !important; border-right: none !important;
        border-bottom: 1px solid {T.BORDER};
    }}
    [data-testid="stSidebarContent"] {{height: auto !important;}}
    [data-testid="stSidebarHeader"] {{display: none !important;}}
    [data-testid="stSidebarUserContent"] {{padding: .3rem .7rem .8rem;}}
    .ub-brand {{padding: 10px 2px 4px;}}
    .ub-brand .sub {{display: none;}}
    .ub-navlabel {{display: none;}}
    .ub-status, .ub-foot, .ub-side-sep {{display: none !important;}}
    [data-testid="stSidebar"] [data-testid="stRadioGroup"] {{
        flex-direction: row !important; flex-wrap: wrap !important; gap: 6px !important;
    }}
    [data-testid="stSidebar"] label[data-testid="stRadioOption"] {{
        padding: 6px 10px !important; font-size: .78rem !important;
    }}
    /* 主区回到正常文档流，排在顶部导航之下 */
    [data-testid="stMain"] {{
        position: static !important; inset: auto !important;
        width: 100% !important; height: auto !important; flex: 1 1 auto !important;
        overflow: visible !important;
    }}
}}
@media (max-width: 640px) {{
    .block-container {{padding: 1rem .8rem 1.6rem;}}
    .kpi-grid {{grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px;}}
    .kpi {{padding: 12px 12px 11px;}}
    .kpi .value {{font-size: 1.15rem;}}
    .kpi .hint {{display:none;}}
    .kpi .label {{font-size: .7rem;}}
    .ub-head h1 {{font-size: 1.22rem !important;}}
    .ub-head .desc {{font-size: .8rem;}}
    .ub-meta {{gap: 6px;}}
    .ub-chip {{font-size: .68rem; padding: 3px 9px;}}
    .ub-section {{flex-direction: column; align-items: flex-start; gap: 2px;}}
    .ub-section .hint {{text-align: left;}}
    /* 窄屏下横向多列改为纵向堆叠，避免图表被压扁 */
    [data-testid="stHorizontalBlock"] {{flex-direction: column !important; gap: .6rem;}}
    [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
    [data-testid="stHorizontalBlock"] > div[data-testid^="stColumn"] {{
        width: 100% !important; flex: 1 1 100% !important; min-width: 100% !important;
    }}
}}
</style>
"""
