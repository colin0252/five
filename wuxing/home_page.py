# wuxing/home_page.py
"""首页（星空版）：深蓝紫渐变星空 + 发光玻璃 + 八卦背景。

不改 ui.py，运行时替换 HomeScreen 的界面与三个渲染方法。
由 ui_2.install() 调用 install()。
"""

import math
import random
import traceback
from datetime import datetime
from threading import Thread

from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle, Triangle
from kivy.metrics import dp
from kivy.uix.popup import Popup
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

from . import ui as ui_mod
from .ui import (
    HomeScreen,
    font_args,
    format_birth_date,
    make_label,
    solar_to_lunar,
)

# ---------------- 配色 ----------------
NIGHT_TOP = (0.075, 0.080, 0.180, 1)
NIGHT_MID = (0.125, 0.115, 0.270, 1)
NIGHT_BOT = (0.180, 0.140, 0.330, 1)
GLASS_FILL = (0.42, 0.45, 0.72, 0.28)
GLASS_LINE = (0.78, 0.84, 1.00, 0.38)
GLASS_FILL_SOFT = (1.0, 1.0, 1.0, 0.10)
PANEL_DARK = (0.10, 0.10, 0.22, 1)
WHITE = (1, 1, 1, 1)
TXT_SUB = (0.78, 0.81, 0.92, 1)
TXT_DIM = (0.66, 0.70, 0.84, 1)

ELEM_GLOW = {
    "木": (0.48, 0.95, 0.64, 1),
    "火": (1.00, 0.44, 0.38, 1),
    "土": (1.00, 0.78, 0.40, 1),
    "金": (1.00, 0.87, 0.52, 1),
    "水": (0.45, 0.72, 1.00, 1),
}
ELEMENT_MAP = {
    "甲": "木", "乙": "木", "丙": "火", "丁": "火",
    "戊": "土", "己": "土", "庚": "金", "辛": "金",
    "壬": "水", "癸": "水", "子": "水", "丑": "土",
    "寅": "木", "卯": "木", "辰": "土", "巳": "火",
    "午": "火", "未": "土", "申": "金", "酉": "金",
    "戌": "土", "亥": "水",
}


def _glow_color(char):
    return ELEM_GLOW.get(ELEMENT_MAP.get(str(char), ""), (0.92, 0.95, 1.0, 1))


def _text(text, size, color=WHITE, bold=False, height=None, halign="left"):
    return make_label(
        text,
        font_size=dp(size),
        color=color,
        bold=bold,
        halign=halign,
        height=dp(height if height is not None else size + 12),
    )


# ============================================================
# 星空背景
# ============================================================
class StarryBackground(Widget):
    """深蓝紫渐变 + 星点 + 星云光晕 + 底部八卦图。"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(pos=self.rebuild, size=self.rebuild)
        self._seed = random.Random(20261213)

    def rebuild(self, *_):
        self.canvas.before.clear()
        x, y = self.x, self.y
        w, h = self.width, self.height
        if w <= 1 or h <= 1:
            return
        # 向上、向下各延伸 200dp，盖住状态栏与底部安全区
        top = 200
        bottom = 200
        x0, y0 = x, y - bottom
        ww, hh = w, h + top + bottom

        with self.canvas.before:
            # 1) 渐变：分 48 条水平色带
            steps = 48
            for i in range(steps):
                t = i / float(steps - 1)
                if t < 0.55:
                    k = t / 0.55
                    c = [
                        NIGHT_TOP[j] + (NIGHT_MID[j] - NIGHT_TOP[j]) * k
                        for j in range(3)
                    ]
                else:
                    k = (t - 0.55) / 0.45
                    c = [
                        NIGHT_MID[j] + (NIGHT_BOT[j] - NIGHT_MID[j]) * k
                        for j in range(3)
                    ]
                Color(c[0], c[1], c[2], 1)
                band_h = hh / steps
                Rectangle(pos=(x0, y0 + i * band_h), size=(ww, band_h + 1))

            # 2) 星云光晕（多层椭圆，低透明度）
            for cx, cy, rw, rh, rgb, alpha in (
                (0.18, 0.88, 0.90, 0.55, (0.32, 0.40, 0.85), 0.10),
                (0.82, 0.72, 0.85, 0.50, (0.62, 0.32, 0.85), 0.10),
                (0.62, 0.30, 1.10, 0.60, (0.72, 0.42, 0.88), 0.09),
                (0.30, 0.18, 0.90, 0.45, (0.35, 0.55, 0.90), 0.08),
            ):
                for scale, a in ((1.0, alpha * 0.7), (0.72, alpha), (0.46, alpha * 0.9)):
                    Color(rgb[0], rgb[1], rgb[2], a)
                    Ellipse(
                        pos=(
                            x0 + ww * (cx - rw * scale / 2),
                            y0 + hh * (cy - rh * scale / 2),
                        ),
                        size=(ww * rw * scale, hh * rh * scale),
                    )

            # 3) 星点
            for _ in range(150):
                sx = x0 + self._seed.random() * ww
                sy = y0 + self._seed.random() * hh
                size = dp(1.0 + self._seed.random() * 2.2)
                alpha = 0.18 + self._seed.random() * 0.72
                Color(1, 1, 1, alpha)
                Ellipse(pos=(sx, sy), size=(size, size))

            # 4) 底部八卦
            self._draw_bagua(x0 + ww * 0.5, y0 + hh * 0.185, min(ww, hh) * 0.34)

    def _draw_bagua(self, cx, cy, radius):
        # 外圈
        for k, alpha in ((1.00, 0.16), (0.86, 0.12), (0.52, 0.10)):
            Color(0.72, 0.76, 1.0, alpha)
            Line(circle=(cx, cy, radius * k), width=dp(1.2))
        # 24 道放射短线
        for i in range(24):
            angle = math.radians(i * 15)
            r1 = radius * 0.74
            r2 = radius * 0.90 if i % 3 else radius * 0.98
            Color(0.80, 0.84, 1.0, 0.20)
            Line(
                points=[
                    cx + math.cos(angle) * r1,
                    cy + math.sin(angle) * r1,
                    cx + math.cos(angle) * r2,
                    cy + math.sin(angle) * r2,
                ],
                width=dp(2.0),
            )
        # 太极（两个半圆 + 两个点）
        r = radius * 0.46
        Color(0.92, 0.94, 1.0, 0.16)
        Ellipse(pos=(cx - r, cy - r), size=(2 * r, 2 * r))
        Color(0.62, 0.66, 0.92, 0.20)
        Ellipse(pos=(cx - r * 0.52, cy), size=(r * 1.04, r * 1.04))
        Ellipse(pos=(cx - r * 0.52, cy - r), size=(r * 1.04, r * 1.04))
        Color(0.95, 0.96, 1.0, 0.55)
        Ellipse(
            pos=(cx - r * 0.20, cy + r * 0.34),
            size=(r * 0.30, r * 0.30),
        )
        Color(0.20, 0.22, 0.45, 0.75)
        Ellipse(
            pos=(cx - r * 0.10, cy - r * 0.62),
            size=(r * 0.30, r * 0.30),
        )


# ============================================================
# 通用玻璃面板
# ============================================================
class Panel(BoxLayout):
    def __init__(
        self,
        fill=GLASS_FILL,
        border=GLASS_LINE,
        radius=12,
        glow=None,
        **kwargs
    ):
        super().__init__(**kwargs)
        self._radius = dp(radius)
        with self.canvas.before:
            if glow is not None:
                Color(*glow)
                self._g1 = RoundedRectangle(radius=[self._radius + dp(5)])
                self._g2 = RoundedRectangle(radius=[self._radius + dp(2)])
            Color(*fill)
            self._bg = RoundedRectangle(radius=[self._radius])
            if border is not None:
                Color(*border)
                self._ln = Line(width=dp(1))
        self.bind(pos=self._sync, size=self._sync)
        self._sync()

    def _sync(self, *_):
        try:
            self._bg.pos = self.pos
            self._bg.size = self.size
            if hasattr(self, "_ln"):
                self._ln.rounded_rectangle = (
                    self.x + dp(0.5),
                    self.y + dp(0.5),
                    max(0, self.width - dp(1)),
                    max(0, self.height - dp(1)),
                    self._radius,
                )
            if hasattr(self, "_g2"):
                self._g2.pos = (self.x - dp(2), self.y - dp(2))
                self._g2.size = (self.width + dp(4), self.height + dp(4))
            if hasattr(self, "_g1"):
                self._g1.pos = (self.x - dp(5), self.y - dp(5))
                self._g1.size = (self.width + dp(10), self.height + dp(10))
        except Exception:
            pass


class CircleButton(BoxLayout):
    """发光圆形按钮。"""

    def __init__(
        self,
        text,
        diameter=44,
        fill=(0.35, 0.55, 0.95, 1),
        ring=(0.70, 0.85, 1.0, 0.75),
        font_size=None,
        on_release=None,
        **kwargs
    ):
        super().__init__(
            size_hint=(None, None),
            size=(dp(diameter), dp(diameter)),
            **kwargs
        )
        self._d = dp(diameter)
        self._fill = fill
        self._ring = ring
        with self.canvas.before:
            Color(ring[0], ring[1], ring[2], 0.14)
            self._halo = Ellipse()
            Color(ring[0], ring[1], ring[2], 0.35)
            self._halo2 = Ellipse()
            Color(*fill)
            self._bg = Ellipse()
            Color(*ring)
            self._ln = Line(width=dp(1.6))
        self.add_widget(
            _text(
                text,
                font_size if font_size else diameter * 0.40,
                WHITE,
                True,
                diameter - 8,
                "center",
            )
        )
        self.bind(pos=self._sync, size=self._sync)
        self._sync()
        self._on_release = on_release

    def _sync(self, *_):
        try:
            d = self._d
            cx, cy = self.center
            self._halo.pos = (cx - d * 0.66, cy - d * 0.66)
            self._halo.size = (d * 1.32, d * 1.32)
            self._halo2.pos = (cx - d * 0.56, cy - d * 0.56)
            self._halo2.size = (d * 1.12, d * 1.12)
            self._bg.pos = (self.x, self.y)
            self._bg.size = (d, d)
            self._ln.circle = (cx, cy, d / 2.0 - dp(0.8))
        except Exception:
            pass

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            if self._on_release is not None:
                try:
                    self._on_release()
                except Exception:
                    traceback.print_exc()
                return True
        return super().on_touch_down(touch)


class TapRow(BoxLayout):
    def __init__(self, on_tap=None, **kwargs):
        super().__init__(**kwargs)
        self._on_tap = on_tap

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            if self._on_tap is not None:
                try:
                    self._on_tap()
                except Exception:
                    traceback.print_exc()
                return True
        return super().on_touch_down(touch)


# ============================================================
# 各区块
# ============================================================
def _header(home):
    wrap = BoxLayout(
        orientation="vertical",
        size_hint_y=None,
        height=dp(62),
        padding=[dp(10), dp(8), dp(10), dp(2)],
    )
    panel = Panel(
        orientation="horizontal",
        padding=[dp(8), dp(7), dp(8), dp(7)],
        spacing=dp(8),
        fill=(0.30, 0.34, 0.62, 0.35),
        border=(0.72, 0.80, 1.0, 0.35),
        radius=10,
    )
    panel.add_widget(
        CircleButton(
            "我",
            diameter=38,
            fill=(0.55, 0.62, 0.92, 0.25),
            ring=(0.88, 0.92, 1.0, 0.85),
            font_size=14,
            on_release=home.open_settings,
        )
    )
    search = TextInput(
        hint_text="搜索名字、标签",
        font_size=dp(13),
        multiline=False,
        halign="center",
        background_normal="",
        background_active="",
        background_color=(0.42, 0.46, 0.72, 0.22),
        foreground_color=WHITE,
        cursor_color=WHITE,
        hint_text_color=(0.80, 0.84, 0.95, 1),
        padding=[dp(10), dp(9), dp(10), dp(9)],
        **font_args()
    )
    search.bind(text=home.on_search_text)
    home.search_input = search
    panel.add_widget(search)
    panel.add_widget(
        CircleButton(
            "…",
            diameter=38,
            fill=(0.55, 0.62, 0.92, 0.25),
            ring=(0.88, 0.92, 1.0, 0.85),
            font_size=16,
            on_release=lambda: setattr(home.manager, "current", "more"),
        )
    )
    wrap.add_widget(panel)
    return wrap


def _now_panel(home):
    wrap = TapRow(
        orientation="horizontal",
        size_hint_y=None,
        height=dp(146),
        padding=[dp(14), dp(6), dp(10), dp(2)],
        spacing=dp(4),
        on_tap=lambda: home.open_current_chart(),
    )
    tag = Panel(
        orientation="vertical",
        size_hint=(None, None),
        size=(dp(78), dp(128)),
        padding=[dp(4), dp(10), dp(4), dp(10)],
        fill=(0.965, 0.972, 0.985, 1),
        border=(1, 1, 1, 0.85),
        radius=8,
        glow=(0.85, 0.90, 1.0, 0.25),
    )
    tag.add_widget(
        _text("即\n时\n局", 20, (0.15, 0.16, 0.20, 1), False, 108, "center")
    )
    wrap.add_widget(tag)

    grid = GridLayout(cols=4, spacing=dp(0), size_hint_y=None, height=dp(128))
    home.pillar_cells = []
    for name in ("年", "月", "日", "时"):
        col = BoxLayout(orientation="vertical", spacing=dp(0))
        col.add_widget(_text(name, 13, TXT_DIM, False, 24, "center"))
        gan = _text("—", 30, WHITE, True, 46, "center")
        zhi = _text("—", 30, WHITE, True, 46, "center")
        col.add_widget(gan)
        col.add_widget(zhi)
        grid.add_widget(col)
        home.pillar_cells.append((gan, zhi))
    wrap.add_widget(grid)
    return wrap


def _date_row(home):
    row = BoxLayout(
        orientation="horizontal",
        size_hint_y=None,
        height=dp(26),
        padding=[dp(16), dp(0), dp(16), dp(2)],
    )
    home.lunar_label = _text("农历：--", 10.5, TXT_DIM, False, 22)
    home.greg_label = _text("公历：--", 10.5, TXT_DIM, False, 22, "right")
    row.add_widget(home.lunar_label)
    row.add_widget(home.greg_label)
    return row


def _icon_row(home):
    row = BoxLayout(
        orientation="horizontal",
        size_hint_y=None,
        height=dp(104),
        padding=[dp(6), dp(10), dp(6), dp(6)],
    )
    items = (
        ("奇", "奇门遁甲", (0.32, 0.52, 0.98, 1), (0.55, 0.72, 1.0, 0.85), "qimen"),
        ("罗", "罗盘", (0.94, 0.26, 0.26, 1), (1.0, 0.55, 0.55, 0.85), "compass"),
        ("签", "标签管理", (0.98, 0.78, 0.26, 1), (1.0, 0.90, 0.55, 0.85), "tags"),
        ("日", "日记", (0.30, 0.58, 0.98, 1), (0.55, 0.75, 1.0, 0.85), "diary"),
    )
    for glyph, title, fill, ring, action in items:
        col = BoxLayout(orientation="vertical", spacing=dp(2))
        holder = BoxLayout(
            orientation="horizontal", size_hint_y=None, height=dp(62)
        )
        holder.add_widget(Widget())
        holder.add_widget(
            CircleButton(
                glyph,
                diameter=54,
                fill=fill,
                ring=ring,
                font_size=21,
                on_release=lambda t=title, a=action: home.on_icon_action(t, a),
            )
        )
        holder.add_widget(Widget())
        col.add_widget(holder)
        col.add_widget(_text(title, 9.5, (0.86, 0.88, 0.96, 1), False, 18, "center"))
        row.add_widget(col)
    return row


def _avatar(gender):
    female = gender == "女"
    holder = BoxLayout(
        orientation="vertical",
        size_hint=(None, None),
        size=(dp(46), dp(46)),
    )
    circle = BoxLayout(orientation="vertical")
    with circle.canvas.before:
        Color(0.55, 0.82, 0.95, 0.20)
        circle._halo = Ellipse()
        Color(0.60, 0.85, 0.98, 0.26)
        circle._bg = Ellipse()
        Color(0.78, 0.95, 1.0, 0.55)
        circle._ln = Line(width=dp(1.2))
    circle.add_widget(
        _text("女" if female else "男", 14, (0.86, 0.96, 1.0, 1), False, 40, "center")
    )

    def _sync(w, *_):
        cx, cy = w.center
        d = min(w.width, w.height)
        w._halo.pos = (cx - d * 0.62, cy - d * 0.62)
        w._halo.size = (d * 1.24, d * 1.24)
        w._bg.pos = (w.x, w.y)
        w._bg.size = (d, d)
        w._ln.circle = (cx, cy, d / 2.0 - dp(0.6))

    circle.bind(pos=_sync, size=_sync)
    holder.add_widget(circle)
    try:
        _sync(circle)
    except Exception:
        pass
    return holder


def _list_row(home, key, item):
    row = TapRow(
        orientation="horizontal",
        size_hint_y=None,
        height=dp(68),
        padding=[dp(14), dp(10), dp(16), dp(10)],
        spacing=dp(12),
        on_tap=lambda: home.open_detail(key),
    )
    row.add_widget(_avatar(item.get("gender", "男")))
    row.add_widget(
        _text(str(item.get("name", "未命名时间局")), 17, WHITE, False, 34)
    )
    row.add_widget(
        _text(
            format_birth_date(str(item.get("time", ""))),
            16,
            (0.84, 0.87, 0.95, 1),
            False,
            34,
            "right",
        )
    )
    return row


def _divider():
    line = Widget(size_hint_y=None, height=dp(1))
    with line.canvas.before:
        Color(0.75, 0.80, 1.0, 0.22)
        rect = Rectangle(pos=line.pos, size=line.size)
    line.bind(
        pos=lambda w, v: setattr(rect, "pos", v),
        size=lambda w, v: setattr(rect, "size", v),
    )
    return line


# ============================================================
# 安装
# ============================================================
def install():
    if getattr(HomeScreen, "_home_page_patched", False):
        return

    original_init = HomeScreen.__init__
    original_refresh_list = HomeScreen.refresh_list
    original_update_time = HomeScreen.update_current_time
    original_set_current = HomeScreen.set_current_result

    def __init__(self, **kwargs):
        original_init(self, **kwargs)
        self._starry_ok = False
        saved_pillar_cells = getattr(self, "pillar_cells", None)
        try:
            root = self._build_starry_ui()
        except Exception:
            # 星空界面构建失败时保留原版界面，保证 App 能打开
            traceback.print_exc()
            self._starry_ok = False
            if saved_pillar_cells is not None:
                self.pillar_cells = saved_pillar_cells
            return
        self.clear_widgets()
        self._starry_ok = True
        self.add_widget(root)
        try:
            self.refresh_list()
        except Exception:
            traceback.print_exc()

    def _build_starry_ui(self):
        # 旧布局里被其它方法引用的隐藏 label
        self.solar_label = make_label("", font_size=dp(1), height=dp(0))
        self.location_hint = make_label("", font_size=dp(1), height=dp(0))
        self.count_label = make_label("", font_size=dp(1), height=dp(0))

        root = FloatLayout()
        root.add_widget(StarryBackground(size_hint=(1, 1), pos_hint={"x": 0, "y": 0}))

        page = BoxLayout(
            orientation="vertical",
            size_hint=(1, 1),
            pos_hint={"x": 0, "y": 0},
            padding=[0, 0, 0, 0],
            spacing=0,
        )
        page.add_widget(_header(self))
        page.add_widget(_now_panel(self))
        page.add_widget(_date_row(self))
        page.add_widget(_icon_row(self))

        # 列表：外层玻璃面板（放在 ScrollView 里，占满剩余高度）
        wrap = BoxLayout(
            orientation="vertical",
            padding=[dp(12), dp(2), dp(12), dp(8)],
            size_hint_y=None,
        )
        wrap.bind(minimum_height=wrap.setter("height"))
        self.list_panel = Panel(
            orientation="vertical",
            padding=[dp(0), dp(2), dp(0), dp(2)],
            size_hint_y=None,
            height=dp(60),
            fill=(1, 1, 1, 0.10),
            border=(0.82, 0.88, 1.0, 0.30),
            radius=12,
        )
        self.list_layout = GridLayout(cols=1, spacing=dp(0), size_hint_y=None)
        self.list_layout.bind(
            minimum_height=self.list_layout.setter("height")
        )
        self.list_layout.bind(
            minimum_height=lambda w, v: setattr(
                self.list_panel, "height", v + dp(4)
            )
        )
        self.list_panel.add_widget(self.list_layout)
        wrap.add_widget(self.list_panel)

        scroll = ScrollView(do_scroll_x=False, bar_width=dp(0))
        scroll.add_widget(wrap)
        page.add_widget(scroll)

        root.add_widget(page)

        fab = CircleButton(
            "+",
            diameter=64,
            fill=(0.96, 0.45, 0.45, 1),
            ring=(1.0, 0.72, 0.72, 0.85),
            font_size=30,
            on_release=self.open_add,
        )
        fab.pos_hint = {"x": 0.06, "y": 0.055}
        root.add_widget(fab)

        # 调试信息写进 wuxing_error.log，排查空白页用（不影响界面）
        def _dbg(_dt):
            try:
                from kivy.core.window import Window

                print(
                    "[starry] win=%s root=%s page=%s scroll=%s wrap=%s "
                    "list=%s items=%d"
                    % (
                        Window.size,
                        root.size,
                        page.size,
                        scroll.size,
                        wrap.size,
                        self.list_layout.size,
                        len(self.list_layout.children),
                    )
                )
            except Exception:
                pass

        Clock.schedule_once(_dbg, 1.5)

        return root

    def update_current_time(self, _dt):
        if not getattr(self, "_starry_ok", False):
            return original_update_time(self, _dt)
        now = self.get_location_now()
        lunar_text = "--"
        if now is not None and solar_to_lunar is not None:
            try:
                lunar_text = solar_to_lunar(now)
            except Exception:
                lunar_text = "--"
        if now is None:
            self.lunar_label.text = "农历：" + lunar_text
            self.greg_label.text = "公历：--"
            return
        self.lunar_label.text = "农历：" + lunar_text
        self.greg_label.text = "公历：" + now.strftime("%Y-%m-%d %H:%M")

    def set_current_result(self, request_id, pillars, birth, solar, error):
        if not getattr(self, "_starry_ok", False):
            return original_set_current(self, request_id, pillars, birth, solar, error)
        if request_id != self._chart_request_id:
            return
        if error or not pillars:
            return
        for index, (_name, pillar) in enumerate(pillars):
            try:
                gan_label, zhi_label = self.pillar_cells[index]
            except Exception:
                continue
            gan_label.text = pillar.gan
            gan_label.color = _glow_color(pillar.gan)
            zhi_label.text = pillar.zhi
            zhi_label.color = _glow_color(pillar.zhi)

    def refresh_list(self):
        if not getattr(self, "_starry_ok", False):
            return original_refresh_list(self)
        self.list_layout.clear_widgets()
        items = self.filtered_items()
        if not items:
            searching = False
            try:
                searching = bool(self.search_input.text.strip())
            except Exception:
                searching = False
            self.list_layout.add_widget(
                _text(
                    "没有匹配的时间局" if searching else "还没有保存的时间局",
                    12,
                    TXT_DIM,
                    False,
                    70,
                    "center",
                )
            )
            return
        for index, (key, item) in enumerate(items):
            if index:
                self.list_layout.add_widget(_divider())
            self.list_layout.add_widget(_list_row(self, key, item))

    def _toast(text):
        content = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(8))
        content.add_widget(
            _text(text, 13, WHITE, False, 60, "center")
        )
        popup = Popup(
            title="提示",
            content=content,
            size_hint=(0.8, 0.28),
            title_font=font_args().get("font_name"),
        )
        Clock.schedule_once(lambda _dt: popup.dismiss(), 1.6)
        popup.open()

    def open_current_chart(self, *_):
        """点即时局 → 直接打开当前时刻的排盘详情。"""
        if self.current_latitude is None or self.current_longitude is None:
            _toast("请先在「我的 → 设置」里设置位置")
            return
        zone = None
        try:
            from .ui import safe_zone

            zone = safe_zone(self.timezone_name)
        except Exception:
            zone = None
        if zone is None:
            _toast("时区未就绪，请稍后重试")
            return
        moment = datetime.now(zone)
        latitude = self.current_latitude
        longitude = self.current_longitude
        timezone_name = self.timezone_name
        gender = self.current_gender
        solar_mode = self.solar_mode

        def work():
            try:
                from . import ui as ui_mod

                chart = ui_mod.build_chart(
                    moment,
                    float(longitude),
                    gender,
                    latitude=float(latitude),
                    timezone_info=timezone_name,
                    solar_mode=solar_mode,
                )
                error = None
            except Exception as exc:
                chart = None
                error = str(exc)
            Clock.schedule_once(
                lambda _dt: _show(chart, error), 0
            )

        def _show(chart, error):
            if error or chart is None:
                _toast("排盘失败：" + str(error))
                return
            try:
                detail = self.manager.get_screen("detail")
                detail._current_key = None
                detail._current_chart = chart
                detail._current_gender = chart.sex
                detail._detail_tab = "detail"
                detail.title_label.text = "即时局"
                detail.time_label.text = moment.strftime("%Y-%m-%d %H:%M")
                detail.render_detail(chart)
                self.manager.current = "detail"
            except Exception:
                traceback.print_exc()
                _toast("打开详情失败")

        Thread(target=work, daemon=True).start()

    # 顶部/底部安全区是 ui.py 的 BoxLayout padding（不属于 Screen），
    # 把窗口底色改成夜空色，让 padding 区域不再是白边
    try:
        from kivy.core.window import Window
        from kivy.graphics import Color as _KColor
        from kivy.graphics import Rectangle as _KRect

        original_pre_enter = HomeScreen.on_pre_enter
        original_on_leave = HomeScreen.on_leave
        night_state = {"strips": None}

        def _add_night_strips():
            if night_state["strips"]:
                return
            try:
                top = ui_mod.safe_top() if hasattr(ui_mod, "safe_top") else dp(50)
                bottom = (
                    ui_mod.safe_bottom() if hasattr(ui_mod, "safe_bottom") else dp(18)
                )
                with Window.canvas.after:
                    _KColor(0.075, 0.080, 0.180, 1)
                    r1 = _KRect(
                        pos=(0, Window.height - top), size=(Window.width, top)
                    )
                    _KColor(0.180, 0.140, 0.330, 1)
                    r2 = _KRect(pos=(0, 0), size=(Window.width, bottom))
                night_state["strips"] = (r1, r2)
            except Exception:
                traceback.print_exc()

        def _remove_night_strips():
            strips = night_state.get("strips")
            if not strips:
                return
            try:
                for r in strips:
                    Window.canvas.after.remove(r)
            except Exception:
                pass
            night_state["strips"] = None

        def _pre_enter(self, *args):
            try:
                Window.clearcolor = (0.075, 0.080, 0.180, 1)
            except Exception:
                pass
            _add_night_strips()
            return original_pre_enter(self, *args)

        def _on_leave(self, *args):
            _remove_night_strips()
            try:
                Window.clearcolor = ui_mod.BG
            except Exception:
                pass
            return original_on_leave(self, *args)

        HomeScreen.on_pre_enter = _pre_enter
        HomeScreen.on_leave = _on_leave
    except Exception:
        traceback.print_exc()

    HomeScreen.__init__ = __init__
    HomeScreen._build_starry_ui = _build_starry_ui
    HomeScreen.update_current_time = update_current_time
    HomeScreen.set_current_result = set_current_result
    HomeScreen.refresh_list = refresh_list
    HomeScreen.open_current_chart = open_current_chart
    HomeScreen._home_page_patched = True

