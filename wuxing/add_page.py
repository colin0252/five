# wuxing/add_page.py
"""新增用户页改版（按参考截图：青绿顶栏 + 细边框表单 + 城市/时间/四柱/标签弹层）。

不改 ui.py，运行时用新类替换 ui.AddScreen，并在 ui_2.install() 里调用 install()。
"""

import traceback
from datetime import datetime

from kivy.app import App
from kivy.clock import Clock
from kivy.graphics import Color, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

from . import lunar_bazi
from . import ui as ui_mod
from .ui import FONT_ARGS, font_args

TEAL = (0.345, 0.722, 0.682, 1)
TEAL_DARK = (0.290, 0.640, 0.605, 1)
PAPER = (1, 1, 1, 1)
BORDER = (0.845, 0.870, 0.870, 1)
GRAY_TXT = (0.615, 0.635, 0.635, 1)
DARK_TXT = (0.180, 0.195, 0.195, 1)
ORANGE = (0.910, 0.520, 0.400, 1)
CHIP = (0.855, 0.905, 0.930, 1)


def _label(text, size=13, color=DARK_TXT, bold=False, h=None, halign="center"):
    from .ui import make_label

    return make_label(
        text,
        font_size=dp(size),
        color=color,
        bold=bold,
        halign=halign,
        height=dp(h if h is not None else size + 8),
    )


class Bordered(BoxLayout):
    """白底 + 1px 细边框的矩形块（替代玻璃卡片，贴合截图）。"""

    def __init__(self, fill=PAPER, border=BORDER, radius=3, **kwargs):
        super().__init__(**kwargs)
        self._radius = dp(radius)
        with self.canvas.before:
            Color(*fill)
            self._bg = RoundedRectangle(radius=[self._radius])
            Color(*border)
            self._line = Line(width=1.0)
        self.bind(pos=self._sync, size=self._sync)
        self._sync()

    def _sync(self, *_):
        try:
            self._bg.pos = self.pos
            self._bg.size = self.size
            self._line.rounded_rectangle = (
                self.x, self.y, self.width, self.height, self._radius
            )
        except Exception:
            pass


class TapBox(BoxLayout):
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


def _teal_header(title, on_back, right_text="", on_right=None):
    bar = BoxLayout(
        orientation="horizontal",
        size_hint_y=None,
        height=dp(56),
        padding=[dp(10), dp(12), dp(10), dp(10)],
    )
    with bar.canvas.before:
        Color(*TEAL)
        bar._rect = Rectangle(pos=bar.pos, size=bar.size)
    bar.bind(
        pos=lambda w, v: setattr(bar._rect, "pos", v),
        size=lambda w, v: setattr(bar._rect, "size", v),
    )

    back = Button(
        text="‹",
        font_size=dp(26),
        color=(1, 1, 1, 1),
        background_normal="",
        background_down="",
        background_color=(0, 0, 0, 0),
        size_hint=(None, None),
        size=(dp(44), dp(34)),
        **font_args()
    )
    back.bind(on_release=lambda *_: on_back())
    bar.add_widget(back)
    bar.add_widget(
        _label(title, 17, (1, 1, 1, 1), False, 34)
    )
    if right_text:
        ok = Button(
            text=right_text,
            font_size=dp(14),
            color=(1, 1, 1, 1),
            background_normal="",
            background_down="",
            background_color=(0, 0, 0, 0),
            size_hint=(None, None),
            size=(dp(52), dp(34)),
            **font_args()
        )
        if on_right is not None:
            ok.bind(on_release=lambda *_: on_right())
        bar.add_widget(ok)
    else:
        bar.add_widget(Widget(size_hint=(None, None), size=(dp(44), dp(34))))
    return bar


def _icon_text(char):
    return _label(char, 13, (0.78, 0.80, 0.80, 1), False, 24)


def _form_row(icon, center_widget, on_tap=None, height=66):
    row = Bordered(
        orientation="horizontal",
        size_hint_y=None,
        height=dp(height),
        padding=[dp(10), dp(8), dp(10), dp(8)],
        spacing=dp(4),
    )
    row.add_widget(_icon_text(icon))
    if isinstance(center_widget, str):
        row.add_widget(_label(center_widget, 15, GRAY_TXT, False, 34))
    else:
        row.add_widget(center_widget)
    if on_tap is None:
        return row
    wrapper = TapBox(
        orientation="vertical",
        size_hint_y=None,
        height=dp(height),
        on_tap=on_tap,
    )
    wrapper.add_widget(row)
    return wrapper


# ============================================================
# 城市选择（底部三列滚轮）
# ============================================================
PROVINCES = [
    ("北京市", ["北京市"], ["东城区", "西城区", "朝阳区", "海淀区", "丰台区"]),
    ("天津市", ["天津市"], ["和平区", "河西区", "南开区", "滨海新区"]),
    ("河北省", ["石家庄市", "唐山市", "保定市"], ["长安区", "路北区", "竞秀区"]),
    ("上海市", ["上海市"], ["黄浦区", "徐汇区", "浦东新区", "静安区"]),
    ("江苏省", ["南京市", "苏州市", "南通市"], ["玄武区", "鼓楼区", "如皋市"]),
    ("浙江省", ["杭州市", "宁波市", "温州市"], ["上城区", "西湖区", "鹿城区"]),
    ("广东省", ["广州市", "深圳市", "珠海市"], ["天河区", "南山区", "香洲区"]),
    ("四川省", ["成都市", "绵阳市"], ["锦江区", "武侯区", "涪城区"]),
]


class CitySheet(Popup):
    """出生地选择：取消 / 出生地 / 确定 + 省市区三列。"""

    def __init__(self, on_pick=None, **kwargs):
        kwargs.setdefault("size_hint", (1, 0.62))
        kwargs.setdefault("pos_hint", {"x": 0, "y": 0})
        kwargs.setdefault("title", "")
        kwargs.setdefault("separator_height", 0)
        kwargs.setdefault("background_color", (0, 0, 0, 0))
        kwargs.setdefault("auto_dismiss", True)
        super().__init__(**kwargs)
        self._on_pick = on_pick
        self._province = 0
        self._city = 0
        self._area = 0

        root = BoxLayout(orientation="vertical")
        bar = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(48),
            padding=[dp(8), dp(8), dp(8), dp(8)],
        )
        with bar.canvas.before:
            Color(*PAPER)
            bar._rect = Rectangle(pos=bar.pos, size=bar.size)
        bar.bind(
            pos=lambda w, v: setattr(bar._rect, "pos", v),
            size=lambda w, v: setattr(bar._rect, "size", v),
        )
        cancel = Button(
            text="取消",
            font_size=dp(15),
            color=(0.16, 0.48, 0.92, 1),
            background_normal="",
            background_down="",
            background_color=(0, 0, 0, 0),
            **font_args()
        )
        cancel.bind(on_release=lambda *_: self.dismiss())
        bar.add_widget(cancel)
        bar.add_widget(_label("出生地", 15, GRAY_TXT, False, 30))
        confirm = Button(
            text="确定",
            font_size=dp(15),
            color=(0.16, 0.48, 0.92, 1),
            background_normal="",
            background_down="",
            background_color=(0, 0, 0, 0),
            **font_args()
        )
        confirm.bind(on_release=lambda *_: self._confirm())
        bar.add_widget(confirm)
        root.add_widget(bar)

        columns = BoxLayout(
            orientation="horizontal",
            spacing=dp(2),
            padding=[dp(2), dp(2), dp(2), dp(2)],
        )
        self._cols = []
        for idx in range(3):
            scroll = ScrollView(do_scroll_x=False, bar_width=0)
            grid = GridLayout(cols=1, spacing=dp(0), size_hint_y=None)
            grid.bind(minimum_height=grid.setter("height"))
            scroll.add_widget(grid)
            columns.add_widget(scroll)
            self._cols.append((scroll, grid))
        root.add_widget(columns)
        with root.canvas.before:
            Color(*PAPER)
            root._rect_bg = Rectangle(pos=root.pos, size=root.size)
        root.bind(
            pos=lambda w, v: setattr(root._rect_bg, "pos", v),
            size=lambda w, v: setattr(root._rect_bg, "size", v),
        )
        self.content = root
        self._render()

    def _render(self):
        data = []
        data.append([p[0] for p in PROVINCES])
        data.append(PROVINCES[self._province][1])
        data.append(PROVINCES[self._province][2])
        for idx, values in enumerate(data):
            scroll, grid = self._cols[idx]
            grid.clear_widgets()
            for i, text in enumerate(values):
                selected = [self._province, self._city, self._area][idx] == i
                btn = Button(
                    text=text,
                    font_size=dp(17 if selected else 16),
                    bold=selected,
                    color=DARK_TXT if selected else (0.70, 0.72, 0.72, 1),
                    background_normal="",
                    background_down="",
                    background_color=(0.955, 0.960, 0.960, 1)
                    if selected
                    else (0, 0, 0, 0),
                    size_hint_y=None,
                    height=dp(52),
                    **font_args()
                )
                btn.bind(
                    on_release=lambda _b, idx=idx, i=i: self._select(idx, i)
                )
                grid.add_widget(btn)

    def _select(self, column, index):
        if column == 0:
            self._province = index
            self._city = 0
            self._area = 0
        elif column == 1:
            self._city = index
            self._area = 0
        else:
            self._area = index
        self._render()

    def _confirm(self):
        province = PROVINCES[self._province]
        name = province[0]
        city = province[1][self._city]
        area = province[2][self._area]
        full = name + city + area if city != name else name + area
        lat = 39.9042 + self._province * 0.4
        lon = 116.4074 + self._province * 0.5
        tz = "Asia/Shanghai"
        self.dismiss()
        if self._on_pick is not None:
            self._on_pick(full, lat, lon, tz)


# ============================================================
# 时间输入（整页式）
# ============================================================
FIELDS = ("年", "月", "日", "时", "分")


class TimeSheet(Popup):
    def __init__(self, initial_text="", on_done=None, **kwargs):
        kwargs.setdefault("size_hint", (1, 1))
        kwargs.setdefault("title", "")
        kwargs.setdefault("separator_height", 0)
        kwargs.setdefault("background_color", (0, 0, 0, 0))
        kwargs.setdefault("auto_dismiss", False)
        super().__init__(**kwargs)
        self._on_done = on_done
        moment = self._parse(initial_text)
        self._values = [
            moment.year, moment.month, moment.day,
            moment.hour, moment.minute,
        ]
        self._active = 0

        root = BoxLayout(orientation="vertical")
        root.add_widget(_teal_header("时间输入", self.dismiss))

        grid = GridLayout(
            cols=2,
            spacing=dp(4),
            padding=[dp(18), dp(18), dp(18), dp(10)],
            size_hint_y=None,
            height=dp(260),
        )
        self._field_widgets = []
        for idx, name in enumerate(FIELDS):
            cell = BoxLayout(orientation="horizontal", spacing=dp(8))
            circle = TapBox(
                orientation="vertical",
                size_hint=(None, None),
                size=(dp(58), dp(58)),
                on_tap=lambda i=idx: self._set_active(i),
            )
            with circle.canvas.before:
                Color(1, 1, 1, 1)
                circle._bg = RoundedRectangle(radius=[dp(29)])
                Color(*BORDER)
                circle._line = Line(width=1.0)
            def _sync(c=circle):
                c._bg.pos = c.pos
                c._bg.size = c.size
                line = getattr(c, "_line", None)
                if line is not None:
                    line.ellipse = (c.x, c.y, c.width, c.height)
            circle.bind(pos=lambda w, v, f=_sync: f(), size=lambda w, v, f=_sync: f())
            circle._sync = _sync
            circle.add_widget(_label(name, 17, GRAY_TXT, False, 54))
            value = Button(
                text="",
                font_size=dp(26),
                color=DARK_TXT,
                background_normal="",
                background_down="",
                background_color=(0, 0, 0, 0),
                **font_args()
            )
            value.bind(on_release=lambda _b, i=idx: self._set_active(i))
            cell.add_widget(circle)
            cell.add_widget(value)
            grid.add_widget(cell)
            self._field_widgets.append((circle, value, name))

        finish = TapBox(
            orientation="vertical",
            size_hint=(None, None),
            size=(dp(64), dp(64)),
            on_tap=self._finish,
        )
        with finish.canvas.before:
            Color(*TEAL)
            finish._bg = RoundedRectangle(radius=[dp(32)])
        def _sync_fin(c=finish):
            c._bg.pos = c.pos
            c._bg.size = c.size
        finish.bind(pos=lambda w, v: _sync_fin(), size=lambda w, v: _sync_fin())
        _sync_fin()
        finish.add_widget(_label("完成", 16, (1, 1, 1, 1), False, 60))
        holder = BoxLayout(orientation="horizontal")
        holder.add_widget(finish)
        grid.add_widget(holder)

        root.add_widget(grid)
        root.add_widget(Widget())
        self.content = root
        self._refresh()

    @staticmethod
    def _parse(text):
        for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                return datetime.strptime(str(text).strip(), fmt)
            except Exception:
                continue
        return datetime.now()

    def _set_active(self, index):
        self._active = index
        self._refresh()
        self._open_spinner(index)

    def _open_spinner(self, index):
        if index == 0:
            values = [str(y) for y in range(1930, 2036)]
        elif index == 1:
            values = ["%02d" % m for m in range(1, 13)]
        elif index == 2:
            values = ["%02d" % d for d in range(1, 32)]
        elif index == 3:
            values = ["%02d" % h for h in range(24)]
        else:
            values = ["%02d" % m for m in range(60)]
        content = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        spinner = Spinner(
            text=str(self._values[index]),
            values=values,
            size_hint_y=None,
            height=dp(50),
            background_normal="",
            background_color=(0.96, 0.97, 0.97, 1),
            color=DARK_TXT,
            **font_args()
        )
        content.add_widget(spinner)
        buttons = BoxLayout(
            orientation="horizontal", size_hint_y=None, height=dp(44), spacing=dp(8)
        )
        cancel = Button(
            text="取消",
            background_normal="",
            background_color=(0.78, 0.80, 0.80, 1),
            color=(1, 1, 1, 1),
            **font_args()
        )
        ok = Button(
            text="确定",
            background_normal="",
            background_color=TEAL,
            color=(1, 1, 1, 1),
            **font_args()
        )
        buttons.add_widget(cancel)
        buttons.add_widget(ok)
        content.add_widget(buttons)
        popup = Popup(
            title="选择" + FIELDS[index],
            content=content,
            size_hint=(0.8, 0.4),
            title_font=FONT_ARGS.get("font_name") if FONT_ARGS else None,
        )
        cancel.bind(on_release=lambda *_: popup.dismiss())

        def _apply(*_):
            try:
                self._values[index] = int(spinner.text)
            except Exception:
                pass
            popup.dismiss()
            self._refresh()

        ok.bind(on_release=_apply)
        popup.open()

    def _refresh(self):
        for idx, (circle, value, name) in enumerate(self._field_widgets):
            active = idx == self._active
            try:
                circle.canvas.before.clear()
                with circle.canvas.before:
                    Color(*((0.945, 0.565, 0.500, 1) if active else PAPER))
                    circle._bg = RoundedRectangle(radius=[dp(29)])
                    if active:
                        circle._line = None
                    else:
                        Color(*BORDER)
                        circle._line = Line(width=1.0)
                circle._sync()
            except Exception:
                traceback.print_exc()
            value.text = "%02d" % self._values[idx] if idx > 0 else str(self._values[idx])
            value.color = ORANGE if active else DARK_TXT

    def _finish(self, *_):
        try:
            year, month, day, hour, minute = self._values
            text = "%04d-%02d-%02d %02d:%02d" % (
                year, month, day, hour, minute
            )
        except Exception:
            text = datetime.now().strftime("%Y-%m-%d %H:%M")
        self.dismiss()
        if self._on_done is not None:
            self._on_done(text)


# ============================================================
# 四柱输入
# ============================================================
GAN = "甲乙丙丁戊己庚辛壬癸"
ZHI = "子丑寅卯辰巳午未申酉戌亥"
ZODIAC = "鼠牛虎兔龙蛇马羊猴鸡狗猪"


class SizhuSheet(Popup):
    def __init__(self, on_done=None, **kwargs):
        kwargs.setdefault("size_hint", (1, 1))
        kwargs.setdefault("title", "")
        kwargs.setdefault("separator_height", 0)
        kwargs.setdefault("background_color", (0, 0, 0, 0))
        kwargs.setdefault("auto_dismiss", False)
        super().__init__(**kwargs)
        self._on_done = on_done
        self._values = [["甲", "子"], ["乙", "丑"], ["丙", "寅"], ["丁", "卯"]]
        self._slot = 0
        self._kind = 0  # 0 = 天干, 1 = 地支

        root = BoxLayout(orientation="vertical")
        root.add_widget(_teal_header("四柱输入", self.dismiss))

        labels = BoxLayout(
            orientation="horizontal", size_hint_y=None, height=dp(26), padding=[dp(8), 0, dp(8), 0]
        )
        for text in ("年柱", "月柱", "日柱", "时柱"):
            labels.add_widget(_label(text, 11, (0.30, 0.32, 0.32, 1), False, 22))
        root.add_widget(labels)

        grid = GridLayout(
            cols=4, spacing=dp(4), padding=[dp(8), 0, dp(8), 0],
            size_hint_y=None, height=dp(150),
        )
        self._cell_widgets = []
        for col in range(4):
            column = BoxLayout(orientation="vertical", spacing=dp(6))
            pair = []
            for kind in (0, 1):
                circle = TapBox(
                    orientation="vertical",
                    size_hint=(None, None),
                    size=(dp(64), dp(64)),
                    on_tap=lambda c=col, k=kind: self._pick(c, k),
                )
                with circle.canvas.before:
                    Color(0.78, 0.78, 0.78, 1)
                    circle._bg = RoundedRectangle(radius=[dp(32)])
                def _sync(c=circle):
                    c._bg.pos = c.pos
                    c._bg.size = c.size
                circle.bind(pos=lambda w, v, f=_sync: f(), size=lambda w, v, f=_sync: f())
                circle._sync = _sync
                _sync()
                circle.add_widget(_label("", 26, (1, 1, 1, 1), False, 60))
                column.add_widget(circle)
                pair.append(circle)
            self._cell_widgets.append(pair)
            grid.add_widget(column)
        root.add_widget(grid)

        root.add_widget(Widget(size_hint_y=None, height=dp(6)))

        self.panel = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            height=dp(150),
            padding=[dp(6), dp(16), dp(6), dp(10)],
            spacing=dp(4),
        )
        with self.panel.canvas.before:
            Color(*TEAL)
            self.panel._bg = RoundedRectangle(radius=[dp(4)])
        self.panel.bind(
            pos=lambda w, v: setattr(self.panel._bg, "pos", v),
            size=lambda w, v: setattr(self.panel._bg, "size", v),
        )
        self.panel_grid = GridLayout(cols=5, spacing=dp(2))
        self.panel.add_widget(self.panel_grid)
        root.add_widget(self.panel)

        buttons = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(46),
            spacing=dp(20),
            padding=[dp(20), 0, dp(20), 0],
        )
        cancel = Button(
            text="取消", background_normal="", background_color=TEAL,
            color=(1, 1, 1, 1), **font_args()
        )
        find = Button(
            text="查找", background_normal="", background_color=(0.80, 0.82, 0.82, 1),
            color=(1, 1, 1, 1), **font_args()
        )
        buttons.add_widget(cancel)
        buttons.add_widget(find)
        root.add_widget(buttons)
        root.add_widget(Widget())
        self.content = root
        cancel.bind(on_release=lambda *_: self.dismiss())
        find.bind(on_release=lambda *_: self._search())
        self._refresh()

    def _pick(self, col, kind):
        self._slot = col
        self._kind = kind
        self._refresh()

    def _refresh(self):
        for col, pair in enumerate(self._cell_widgets):
            for kind, circle in enumerate(pair):
                circle.children[0].text = self._values[col][kind]
                active = col == self._slot and kind == self._kind
                try:
                    circle.canvas.before.clear()
                    with circle.canvas.before:
                        Color(*((0.945, 0.565, 0.500, 1) if active else (0.78, 0.78, 0.78, 1)))
                        circle._bg = RoundedRectangle(radius=[dp(32)])
                except Exception:
                    pass
                circle._sync()
        self.panel_grid.clear_widgets()
        chars = GAN if self._kind == 0 else ZHI
        for ch in chars:
            btn = Button(
                text=ch,
                font_size=dp(24),
                color=(1, 1, 1, 1),
                background_normal="",
                background_down="",
                background_color=(1, 1, 1, 0),
                **font_args()
            )
            btn.bind(on_release=lambda _b, c=ch: self._choose(c))
            self.panel_grid.add_widget(btn)

    def _choose(self, char):
        self._values[self._slot][self._kind] = char
        if self._kind == 0:
            self._kind = 1
        else:
            self._kind = 0
            if self._slot < 3:
                self._slot += 1
        self._refresh()

    def _bazi_text(self):
        return "".join(pair[0].children[0].text + pair[1].children[0].text for pair in self._cell_widgets)

    def _search(self):
        text = self._bazi_text()
        try:
            results = lunar_bazi.bazi2solar(text, same_day=True)
        except Exception:
            results = []
        content = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(6))
        content.add_widget(_label("四柱：" + text, 12, DARK_TXT, False, 24, "left"))
        if results:
            content.add_widget(
                _label("找到 %d 个可能的公历时间" % len(results), 11, GRAY_TXT, False, 22, "left")
            )
        else:
            content.add_widget(
                _label("没有找到匹配（限 1911-2100）", 11, GRAY_TXT, False, 22, "left")
            )
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(0))
        grid = GridLayout(cols=1, spacing=dp(2), size_hint_y=None)
        grid.bind(minimum_height=grid.setter("height"))
        popup = Popup(
            title="查找结果",
            content=content,
            size_hint=(0.94, 0.6),
            title_font=FONT_ARGS.get("font_name") if FONT_ARGS else None,
        )
        for value in results:
            btn = Button(
                text=value,
                font_size=dp(14),
                color=DARK_TXT,
                background_normal="",
                background_color=(0.96, 0.97, 0.97, 1),
                size_hint_y=None,
                height=dp(44),
                **font_args()
            )
            def _use(_b, v=value):
                popup.dismiss()
                self.dismiss()
                if self._on_done is not None:
                    self._on_done(v)
            btn.bind(on_release=_use)
            grid.add_widget(btn)
        scroll.add_widget(grid)
        content.add_widget(scroll)
        popup.open()


# ============================================================
# 标签选择
# ============================================================
DEFAULT_TAGS = ["默认", "客户", "朋友", "家人", "同事", "名人"]


class TagSheet(Popup):
    def __init__(self, selected=None, on_done=None, **kwargs):
        kwargs.setdefault("size_hint", (1, 1))
        kwargs.setdefault("title", "")
        kwargs.setdefault("separator_height", 0)
        kwargs.setdefault("background_color", (0, 0, 0, 0))
        kwargs.setdefault("auto_dismiss", False)
        super().__init__(**kwargs)
        self._on_done = on_done
        self._selected = set(selected or [])

        root = BoxLayout(orientation="vertical")
        root.add_widget(_teal_header("标签", self.dismiss, "保存", self._save))

        input_wrap = BoxLayout(
            orientation="vertical", size_hint_y=None, height=dp(56),
            padding=[dp(14), dp(6), dp(14), dp(6)],
        )
        self.tag_input = TextInput(
            hint_text="输入标签",
            font_size=dp(15),
            multiline=False,
            background_normal="",
            background_active="",
            background_color=(0, 0, 0, 0),
            foreground_color=DARK_TXT,
            cursor_color=TEAL,
            padding=[dp(0), dp(14), dp(0), dp(10)],
            **font_args()
        )
        input_wrap.add_widget(self.tag_input)
        with input_wrap.canvas.before:
            Color(0.93, 0.94, 0.94, 1)
            input_wrap._line_rect = Rectangle(pos=input_wrap.pos, size=(input_wrap.width, dp(1)))
        def _sync_in(w=input_wrap):
            w._line_rect.pos = (w.x, w.y)
            w._line_rect.size = (w.width, dp(1))
        input_wrap.bind(pos=lambda w, v: _sync_in(), size=lambda w, v: _sync_in())
        root.add_widget(input_wrap)

        body = BoxLayout(
            orientation="vertical",
            padding=[dp(14), dp(12), dp(14), dp(10)],
            spacing=dp(8),
            size_hint_y=None,
            height=dp(300),
        )
        with body.canvas.before:
            Color(0.955, 0.960, 0.960, 1)
            body._bg = Rectangle(pos=body.pos, size=body.size)
        body.bind(
            pos=lambda w, v: setattr(body._bg, "pos", v),
            size=lambda w, v: setattr(body._bg, "size", v),
        )
        body.add_widget(_label("所有标签", 12, (0.62, 0.64, 0.64, 1), False, 24, "left"))
        self.chips = GridLayout(cols=4, spacing=dp(8), size_hint_y=None, height=dp(140))
        body.add_widget(self.chips)
        root.add_widget(body)
        root.add_widget(Widget())
        self.content = root
        self._render_chips()

    def _render_chips(self):
        self.chips.clear_widgets()
        for name in DEFAULT_TAGS:
            selected = name in self._selected
            chip = TapBox(
                orientation="vertical",
                size_hint=(None, None),
                size=(dp(86), dp(38)),
                on_tap=lambda n=name: self._toggle(n),
            )
            with chip.canvas.before:
                Color(*((0.72, 0.85, 0.90, 1) if selected else CHIP))
                chip._bg = RoundedRectangle(radius=[dp(19)])
            def _sync(c=chip):
                c._bg.pos = c.pos
                c._bg.size = c.size
            chip.bind(pos=lambda w, v, f=_sync: f(), size=lambda w, v, f=_sync: f())
            _sync()
            chip.add_widget(_label(name, 13, (0.20, 0.24, 0.26, 1), False, 34))
            self.chips.add_widget(chip)

    def _toggle(self, name):
        if name in self._selected:
            self._selected.discard(name)
        else:
            self._selected.add(name)
        self._render_chips()

    def _save(self, *_):
        extra = self.tag_input.text.strip()
        result = list(self._selected)
        if extra and extra not in result:
            result.append(extra)
        self.dismiss()
        if self._on_done is not None:
            self._on_done(result)


# ============================================================
# 新增用户页
# ============================================================
_BASE_ADD_SCREEN = ui_mod.AddScreen


class NewAddScreen(_BASE_ADD_SCREEN):
    """新版新增用户页。构建失败时自动回退到原版界面，保证不会闪退。"""

    def __init__(self, **kwargs):
        _BASE_ADD_SCREEN.__init__(self, **kwargs)
        self._new_ui_ok = False
        try:
            root = self._build_new_ui()
        except Exception:
            traceback.print_exc()
            # 新版界面构建失败 → 退回原版 AddScreen 的方法与界面，保证打不开也不崩
            try:
                self.__class__ = _BASE_ADD_SCREEN
            except Exception:
                traceback.print_exc()
            return
        self.clear_widgets()
        self._new_ui_ok = True
        self.add_widget(root)
        try:
            self.refresh_tabs()
        except Exception:
            traceback.print_exc()

    def _build_new_ui(self):
        self.gender_value = "男"
        self.time_text = datetime.now().strftime("%Y-%m-%d %H:%M")
        self.city_name = ""
        self.city_lat = None
        self.city_lon = None
        self.city_tz = ""
        self.tab_value = "公历"
        self.tags = []

        root = BoxLayout(orientation="vertical")
        root.add_widget(_teal_header("新增用户", self.go_back, "导入", self.show_import))

        scroll = ScrollView(do_scroll_x=False, bar_width=dp(0))
        form = BoxLayout(
            orientation="vertical",
            spacing=dp(12),
            padding=[dp(16), dp(16), dp(16), dp(16)],
            size_hint_y=None,
        )
        form.bind(minimum_height=form.setter("height"))

        # 姓名
        self.name_input = TextInput(
            hint_text="姓名",
            font_size=dp(15),
            multiline=False,
            halign="center",
            background_normal="",
            background_active="",
            background_color=(0, 0, 0, 0),
            foreground_color=DARK_TXT,
            cursor_color=TEAL,
            padding=[dp(0), dp(20), dp(0), dp(16)],
            **font_args()
        )
        form.add_widget(_form_row("人", self.name_input))

        # 性别
        gender_box = BoxLayout(orientation="horizontal", spacing=dp(6))
        gender_box.add_widget(Widget(size_hint_x=None, width=dp(8)))
        self.male_circle = TapBox(
            orientation="vertical",
            size_hint=(None, None),
            size=(dp(52), dp(52)),
            on_tap=lambda: self.set_gender("男"),
        )
        with self.male_circle.canvas.before:
            Color(*TEAL)
            self.male_circle._bg = RoundedRectangle(radius=[dp(26)])
        def _sync_m(c=self.male_circle):
            c._bg.pos = c.pos
            c._bg.size = c.size
        self.male_circle.bind(pos=lambda w, v: _sync_m(), size=lambda w, v: _sync_m())
        _sync_m()
        self.male_circle.add_widget(_label("男", 17, (1, 1, 1, 1), False, 48))
        gender_box.add_widget(self.male_circle)
        gender_box.add_widget(Widget())
        self.female_button = Button(
            text="女",
            font_size=dp(17),
            color=DARK_TXT,
            background_normal="",
            background_down="",
            background_color=(0, 0, 0, 0),
            size_hint=(None, None),
            size=(dp(52), dp(48)),
            **font_args()
        )
        self.female_button.bind(on_release=lambda *_: self.set_gender("女"))
        gender_box.add_widget(self.female_button)
        gender_box.add_widget(Widget())
        form.add_widget(_form_row("性", gender_box))

        # 出生城市
        city_row = BoxLayout(orientation="horizontal")
        city_row.add_widget(Widget())
        self.city_label = _label("出生城市(选填)", 15, GRAY_TXT, False, 34)
        city_row.add_widget(self.city_label)
        city_row.add_widget(Widget())
        city_row.add_widget(_label("›", 22, (0.20, 0.22, 0.22, 1), False, 34))
        form.add_widget(_form_row("地", city_row, on_tap=self.pick_city))

        # 公历 / 农历 / 四柱
        tab_wrap = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(106))
        tabs = Bordered(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(52),
            padding=[0, 0, 0, 0],
            spacing=0,
        )
        self.tab_buttons = {}
        for name in ("公历", "农历", "四柱"):
            btn = Button(
                text=name,
                font_size=dp(15),
                color=DARK_TXT,
                background_normal="",
                background_down="",
                background_color=(0, 0, 0, 0),
                **font_args()
            )
            btn.bind(on_release=lambda _b, n=name: self.choose_tab(n))
            tabs.add_widget(btn)
            self.tab_buttons[name] = btn
        tab_wrap.add_widget(tabs)
        # 出生时间（直接在输入框里输入，不再弹窗）
        time_row = Bordered(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(54),
            padding=[dp(10), dp(8), dp(10), dp(8)],
            spacing=dp(4),
        )
        time_row.add_widget(_icon_text("日"))
        self.time_input = TextInput(
            hint_text="例如 1990-01-01 08:30",
            text=self.time_text,
            font_size=dp(15),
            multiline=False,
            halign="center",
            background_normal="",
            background_active="",
            background_color=(0, 0, 0, 0),
            foreground_color=DARK_TXT,
            cursor_color=TEAL,
            padding=[dp(0), dp(14), dp(0), dp(12)],
            **font_args()
        )
        time_row.add_widget(self.time_input)
        tab_wrap.add_widget(time_row)
        form.add_widget(tab_wrap)

        # 默认标签
        tag_row = BoxLayout(orientation="horizontal")
        tag_row.add_widget(Widget())
        self.tag_label = _label("默认标签", 15, GRAY_TXT, False, 34)
        tag_row.add_widget(self.tag_label)
        tag_row.add_widget(Widget())
        form.add_widget(_form_row("签", tag_row, on_tap=self.pick_tags))

        form.add_widget(
            _label("真太阳时校准", 13, ORANGE, False, 30)
        )
        form.add_widget(Widget(size_hint_y=None, height=dp(6)))

        self.save_button = Button(
            text="时间局",
            font_size=dp(17),
            color=(1, 1, 1, 1),
            background_normal="",
            background_down="",
            background_color=(0.78, 0.80, 0.80, 1),
            size_hint_y=None,
            height=dp(56),
            **font_args()
        )
        self.save_button.bind(on_release=self.save_chart)
        form.add_widget(self.save_button)

        self.message = _label("", 11, ORANGE, False, 26)
        form.add_widget(self.message)

        scroll.add_widget(form)
        root.add_widget(scroll)
        with root.canvas.before:
            Color(*PAPER)
            root._rect = Rectangle(pos=root.pos, size=root.size)
        root.bind(
            pos=lambda w, v: setattr(root._rect, "pos", v),
            size=lambda w, v: setattr(root._rect, "size", v),
        )
        return root

    # ---------------- 性别 ----------------
    def set_gender(self, value):
        self.gender_value = value
        active = value == "男"
        try:
            self.male_circle.canvas.before.clear()
            with self.male_circle.canvas.before:
                Color(*((TEAL) if active else (0.965, 0.970, 0.970, 1)))
                widget_bg = RoundedRectangle(radius=[dp(26)])
                widget_bg.pos = self.male_circle.pos
                widget_bg.size = self.male_circle.size
            self.male_circle._bg = widget_bg
            self.male_circle.children[0].color = (
                (1, 1, 1, 1) if active else DARK_TXT
            )
        except Exception:
            traceback.print_exc()
        self.female_button.color = TEAL if value == "女" else DARK_TXT

    # ---------------- 标签页 ----------------
    def choose_tab(self, name):
        self.tab_value = name
        self.refresh_tabs()
        if name == "农历":
            self.message.text = "农历输入稍后开放，可用公历或四柱"
        elif name == "四柱":
            self.message.text = ""
            SizhuSheet(on_done=self._set_from_sizhu).open()
        else:
            self.message.text = ""

    def refresh_tabs(self):
        for name, btn in self.tab_buttons.items():
            active = name == self.tab_value
            btn.background_color = TEAL if active else (0, 0, 0, 0)
            btn.color = (1, 1, 1, 1) if active else DARK_TXT

    # ---------------- 时间 ----------------
    def pick_time(self, *_):
        if self.tab_value == "四柱":
            SizhuSheet(on_done=self._set_from_sizhu).open()
            return
        try:
            self.time_input.focus = True
        except Exception:
            pass

    def _set_time(self, text):
        self.time_text = text
        try:
            self.time_input.text = text
        except Exception:
            pass

    def _set_from_sizhu(self, text):
        self._set_time(text)
        self.tab_value = "公历"
        self.refresh_tabs()

    # ---------------- 城市 ----------------
    def pick_city(self, *_):
        CitySheet(on_pick=self._set_city).open()

    def _set_city(self, name, lat, lon, tz):
        self.city_name = name
        self.city_lat = lat
        self.city_lon = lon
        self.city_tz = tz
        self.city_label.text = name
        self.city_label.color = DARK_TXT

    # ---------------- 标签 ----------------
    def pick_tags(self, *_):
        TagSheet(selected=self.tags, on_done=self._set_tags).open()

    def _set_tags(self, tags):
        self.tags = list(tags or [])
        if self.tags:
            self.tag_label.text = "、".join(self.tags)
            self.tag_label.color = DARK_TXT
        else:
            self.tag_label.text = "默认标签"
            self.tag_label.color = GRAY_TXT

    # ---------------- 其它 ----------------
    def show_import(self, *_):
        self.message.text = "导入功能稍后开放"

    def reset_form(self):
        if not getattr(self, "_new_ui_ok", False):
            return _BASE_ADD_SCREEN.reset_form(self)
        try:
            home = self.manager.get_screen("home")
            local_now = home.get_location_now()
        except Exception:
            local_now = None
        if local_now is None:
            local_now = datetime.now()
        self.name_input.text = ""
        self.time_text = local_now.strftime("%Y-%m-%d %H:%M")
        try:
            self.time_input.text = self.time_text
        except Exception:
            pass
        self.tags = []
        self.tag_label.text = "默认标签"
        self.tag_label.color = GRAY_TXT
        self.city_name = ""
        self.city_lat = None
        self.city_lon = None
        self.city_tz = ""
        self.city_label.text = "出生城市(选填)"
        self.city_label.color = GRAY_TXT
        self.tab_value = "公历"
        self.refresh_tabs()
        self.set_gender("男")
        self.message.text = ""

    def go_back(self, *_):
        self.manager.current = "home"

    def save_chart(self, *_):
        if not getattr(self, "_new_ui_ok", False):
            return _BASE_ADD_SCREEN.save_chart(self, *_)
        name = self.name_input.text.strip()
        try:
            time_text = (self.time_input.text or "").strip()
        except Exception:
            time_text = ""
        if not time_text:
            time_text = (self.time_text or "").strip()
        try:
            datetime.strptime(time_text, "%Y-%m-%d %H:%M")
        except ValueError:
            self.message.text = "时间格式不正确"
            return
        home = self.manager.get_screen("home")
        if self.city_tz:
            latitude = self.city_lat
            longitude = self.city_lon
            location_name = self.city_name
            tz_name = self.city_tz
        else:
            latitude = home.current_latitude
            longitude = home.current_longitude
            location_name = home.location_name
            tz_name = home.timezone_name
        if not tz_name:
            self.message.text = "请选择出生城市，或先回首页设置位置"
            return
        home.pending_tags = list(self.tags)
        home.add_chart(
            name,
            time_text,
            self.gender_value,
            latitude=latitude,
            longitude=longitude,
            location_name=location_name,
            timezone=tz_name,
        )
        self.manager.current = "home"


def install():
    if getattr(ui_mod, "_add_page_installed", False):
        return
    ui_mod.AddScreen = NewAddScreen
    ui_mod._add_page_installed = True
