# wuxing/ui_3.py
"""增量补丁 3（在 ui_2 之后加载）：

1. 液态玻璃卡片边缘重做 —— 去掉外扩的大阴影/多层光晕，只保留内收的
   细边 + 顶部亮带，矮卡片（大运行等）自动简化，边缘不再"双线/被切"。
2. 暂时关闭 AI 解读 —— 详情页的「AI 解读」区 + 设置页的「AI 解读」区都隐藏。
3. 出生城市坐标修正 —— CitySheet 之前用「省序号」编假经纬度
   （江苏算成 41.5°N 118.4°E），现在改成各城市的真实经纬度。

main.py 的 PATCH_MODULES 末尾加 "wuxing.ui_3" 即可。
"""

import traceback

from kivy.metrics import dp

from . import ui as ui_mod


# ============================================================
# 1) 液态玻璃卡片：边缘重做
# ============================================================
def _patch_liquid_card():
    from . import ui_2

    LC = ui_2.LiquidCard

    def _build_glass(self):
        from kivy.graphics import Color, Line, RoundedRectangle

        canvas = self.canvas.before
        r = self._glass_radius

        if self._mini:
            canvas.add(Color(*self._base_color))
            self._body = RoundedRectangle(radius=[r])
            canvas.add(self._body)
            canvas.add(Color(1.0, 1.0, 1.0, 0.55))
            self._inner_light = Line(width=dp(1.0), joint="round")
            canvas.add(self._inner_light)
            canvas.add(Color(1.0, 1.0, 1.0, 0.85))
            self._border = Line(width=dp(1.0), joint="round")
            canvas.add(self._border)
            return

        # 1) 投影：只留 2 层、很小的外扩，避免边缘被 ScrollView 切平
        for pad, alpha in (
            (dp(4), 0.018),
            (dp(2), 0.028),
        ):
            canvas.add(Color(0.42, 0.52, 0.72, alpha))
            rect = RoundedRectangle(radius=[r + pad])
            canvas.add(rect)
            self._shadow.append((pad, rect))

        # 2) 外缘折射光晕（1 层，贴边）
        canvas.add(Color(0.58, 0.76, 1.0, 0.18))
        self._halo = RoundedRectangle(radius=[r + dp(1.2)])
        canvas.add(self._halo)

        # 3) 主体
        canvas.add(Color(*self._base_color))
        self._body = RoundedRectangle(radius=[r])
        canvas.add(self._body)

        # 4) 顶部亮带（圆角与主体一致，只在够高的卡片上显示）
        canvas.add(Color(1.0, 1.0, 1.0, 0.30))
        self._top = RoundedRectangle(radius=[r, r, dp(1), dp(1)])
        canvas.add(self._top)

        # 5) 底部冰蓝沉积
        canvas.add(Color(0.68, 0.83, 1.0, 0.10))
        self._bottom = RoundedRectangle(radius=[dp(1), dp(1), r, r])
        canvas.add(self._bottom)

        # 6) 内侧白色高光
        canvas.add(Color(1.0, 1.0, 1.0, 0.55))
        self._inner_light = Line(width=dp(1.0), joint="round")
        canvas.add(self._inner_light)

        # 7) 外缘亮边
        canvas.add(Color(1.0, 1.0, 1.0, 0.88))
        self._border = Line(width=dp(1.0), joint="round")
        canvas.add(self._border)

        self._bubbles = []

    def _sync_glass(self, *_):
        if not self._decor:
            return
        try:
            x, y = self.x, self.y
            w, h = self.width, self.height
            if w <= 0 or h <= 0:
                return
            r = self._glass_radius

            if getattr(self, "_mini", False):
                self._body.pos = (x, y)
                self._body.size = (w, h)
                self._inner_light.rounded_rectangle = (
                    x + dp(2.0),
                    y + dp(2.0),
                    max(0, w - dp(4.0)),
                    max(0, h - dp(4.0)),
                    max(0.0, r - dp(2.0)),
                )
                self._border.rounded_rectangle = (
                    x + dp(0.6),
                    y + dp(0.6),
                    max(0, w - dp(1.2)),
                    max(0, h - dp(1.2)),
                    r,
                )
                return

            small = min(w, h) <= dp(64)

            for pad, rect in self._shadow:
                if small:
                    rect.size = (0, 0)
                else:
                    rect.pos = (x - pad, y - pad)
                    rect.size = (w + pad * 2, h + pad * 2)

            self._halo.pos = (x - dp(1.2), y - dp(1.2))
            self._halo.size = (w + dp(2.4), h + dp(2.4))

            self._body.pos = (x, y)
            self._body.size = (w, h)

            # 矮卡片（大运行等）不画亮带，边缘干净
            if small or h < dp(80):
                self._top.size = (0, 0)
                self._bottom.size = (0, 0)
            else:
                top_h = min(h * 0.42, dp(30))
                self._top.pos = (x + dp(0.8), y + h - top_h - dp(0.8))
                self._top.size = (max(0, w - dp(1.6)), top_h)
                bottom_h = min(h * 0.25, dp(18))
                self._bottom.pos = (x + dp(0.8), y + dp(0.8))
                self._bottom.size = (max(0, w - dp(1.6)), bottom_h)

            self._inner_light.rounded_rectangle = (
                x + dp(2.0),
                y + dp(2.0),
                max(0, w - dp(4.0)),
                max(0, h - dp(4.0)),
                max(0.0, r - dp(2.0)),
            )
            self._border.rounded_rectangle = (
                x + dp(0.5),
                y + dp(0.5),
                max(0, w - dp(1.0)),
                max(0, h - dp(1.0)),
                r,
            )
        except Exception:
            pass

    LC._build_glass = _build_glass
    LC._sync_glass = _sync_glass


# ============================================================
# 2) 暂时关闭 AI 解读
# ============================================================
def _disable_ai():
    from .ui import DetailScreen, SettingsScreen

    # 详情页「命盘」页底部的 AI 解读区 → 不再渲染
    def _no_ai(self, chart=None, *args, **kwargs):
        return None

    DetailScreen.render_ai_section = _no_ai

    # 设置页里的「AI 解读」区块 → 进入设置页后移除
    def _hide_settings_ai(screen):
        if getattr(screen, "_ai_hidden", False):
            return
        label = getattr(screen, "ai_status_label", None)
        if label is None:
            return
        card = label.parent
        if card is None or card.parent is None:
            return
        content = card.parent
        kids = list(content.children)
        try:
            index = kids.index(card)
        except ValueError:
            return
        # 标题 label（在 children 里位于 card 之后）
        for item in kids[index + 1:]:
            text = str(getattr(item, "text", ""))
            if text.strip().startswith("AI"):
                content.remove_widget(item)
                break
        # 「保存配置」按钮所在的行（在 children 里位于 card 之前）
        for item in kids[:index]:
            for child in getattr(item, "children", []):
                if "保存配置" in str(getattr(child, "text", "")):
                    content.remove_widget(item)
                    break
        content.remove_widget(card)
        screen._ai_hidden = True

    original_pre_enter = SettingsScreen.on_pre_enter

    def pre_enter(self, *args):
        result = original_pre_enter(self, *args)
        try:
            _hide_settings_ai(self)
        except Exception:
            traceback.print_exc()
        return result

    SettingsScreen.on_pre_enter = pre_enter


# ============================================================
# 3) 出生城市坐标修正
# ============================================================
CITY_COORDS = {
    "北京市": (39.9042, 116.4074),
    "天津市": (39.0842, 117.2009),
    "石家庄市": (38.0428, 114.5149),
    "唐山市": (39.6303, 118.1802),
    "保定市": (38.8671, 115.4845),
    "上海市": (31.2304, 121.4737),
    "南京市": (32.0603, 118.7969),
    "苏州市": (31.2989, 120.5853),
    "南通市": (31.9802, 120.8943),
    "杭州市": (30.2741, 120.1551),
    "宁波市": (29.8683, 121.5440),
    "温州市": (27.9938, 120.6994),
    "广州市": (23.1291, 113.2644),
    "深圳市": (22.5431, 114.0579),
    "珠海市": (22.2707, 113.5767),
    "成都市": (30.5728, 104.0668),
    "绵阳市": (31.4675, 104.6796),
}

PROVINCE_COORDS = {
    "北京市": (39.9042, 116.4074),
    "天津市": (39.0842, 117.2009),
    "河北省": (38.0428, 114.5149),
    "上海市": (31.2304, 121.4737),
    "江苏省": (32.0603, 118.7969),
    "浙江省": (30.2741, 120.1551),
    "广东省": (23.1291, 113.2644),
    "四川省": (30.5728, 104.0668),
}


def _city_coords(city, province):
    if city in CITY_COORDS:
        return CITY_COORDS[city]
    if province in PROVINCE_COORDS:
        return PROVINCE_COORDS[province]
    return (39.9042, 116.4074)


def _patch_city_coords():
    from . import add_page

    def _confirm(self):
        try:
            province = add_page.PROVINCES[self._province]
            name = province[0]
            city = province[1][self._city]
            area = province[2][self._area]
            full = name + city + area if city != name else name + area
            lat, lon = _city_coords(city, name)
            self.dismiss()
            if self._on_pick is not None:
                self._on_pick(full, lat, lon, "Asia/Shanghai")
        except Exception:
            traceback.print_exc()

    add_page.CitySheet._confirm = _confirm


# ============================================================
# 安装
# ============================================================
def install():
    if getattr(ui_mod, "_ui3_installed", False):
        return

    try:
        _patch_liquid_card()
    except Exception:
        traceback.print_exc()

    try:
        _disable_ai()
    except Exception:
        traceback.print_exc()

    try:
        _patch_city_coords()
    except Exception:
        traceback.print_exc()

    ui_mod._ui3_installed = True

