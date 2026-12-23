"""UI 设计令牌：全站唯一的颜色、字号、间距、圆角、阴影来源。

任何页面都不应再硬编码颜色；改这里就能整站同步。
"""
from __future__ import annotations

# ---------------------------------------------------------------- 品牌色
NAVY = "#17324D"          # 主色：深海军蓝（标题、品牌区、深色块）
BLUE = "#3478F6"          # 城市蓝：主操作、主数据系列
TEAL = "#16A6A1"          # 青绿色：对比系列、强调
BG = "#F5F7FA"            # 页面底色
CARD = "#FFFFFF"          # 卡片底色
TEXT = "#172033"          # 主文字
TEXT_2 = "#7A8699"        # 次级文字
BORDER = "#E7ECF2"        # 边框 / 分隔线
SUCCESS = "#2E9E6B"
WARNING = "#E2913A"
DANGER = "#D8514A"

# 图表分类色（与品牌一致，避免彩虹色）
PALETTE = [BLUE, TEAL, NAVY, "#8E9BB3", "#C9D3E4", "#6FA8FF"]

# ---------------------------------------------------------------- 语义色板
TINT_BLUE = "#EAF1FE"
TINT_TEAL = "#E4F5F4"
TINT_NAVY = "#E9EEF4"
TINT_SUCCESS = "#E7F5EE"
TINT_WARNING = "#FDF2E4"
TINT_DANGER = "#FCEAE9"

# ---------------------------------------------------------------- 尺寸
RADIUS = 14
RADIUS_SM = 10
SHADOW = "0 1px 2px rgba(23,50,77,.05), 0 1px 3px rgba(23,50,77,.04)"
SHADOW_HOVER = "0 4px 14px rgba(23,50,77,.08)"
GAP = 16

FONT_STACK = ('"Inter", "Segoe UI", -apple-system, BlinkMacSystemFont, '
              '"Microsoft YaHei", "PingFang SC", sans-serif')
FONT_MONO = '"SF Mono", "Cascadia Mono", Consolas, monospace'

APP_NAME = "UrbanBike Analytics"
APP_TAGLINE = "Citi Bike NYC · 出行需求分析与预测"
APP_VERSION = "1.1.0"
DATA_SOURCE = "Citi Bike 官方公开数据（Lyft / NYC DOT）"
