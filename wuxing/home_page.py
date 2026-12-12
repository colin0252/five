# wuxing/home_page.py
"""首页改版补丁：青绿顶栏 + 即时局 + 四宫格 + 极简时间局列表。

不改 ui.py，只在运行时替换 HomeScreen 的界面与三个渲染方法。
由 ui_2.install() 调用 install()。
"""

import traceback

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

from .ui import (
    CARD,
    Card,
    HomeScreen,
    elem_color,
    format_birth_date,
    make_circle_button,
    make_input,
    make_label,
    solar_to_lunar,
)

TEAL = (0.345, 0.722, 0.682, 1)
TEAL_SOFT = (1, 1, 1, 0.22)
PAPER = (1.0, 1.0, 1.0, 1.0)
HAIRLINE = (0.900, 0.910, 0.905, 1)
DATE_GRAY = (0.760, 0.770, 0.765, 1)
TEXT_DARK = (0.150, 0.160, 0.160, 1)
LABEL_GRAY = (0.620, 0.640, 0.630, 1)


def _header(home):
    bar = Card(
        orientation="horizontal",
        padding=[dp(12), dp(9), dp(12), dp(9)],
        spacing=dp(9),
        size_hint_y=None,
        height=dp(56),
        card_color=TEAL,
        radius=0,
    )
    bar.add_widget(
        make_circle_button(
            "我",
            diameter=34,
            bg=(1, 1, 1, 0.16),
            fg=(1, 1, 1, 1),
            on_release=home.open_settings,
        )
    )
    search = make_input(
        hint_text="搜索名字、标签",
        height=dp(34),
        font_size=dp(12.5),
        padding=[dp(12), dp(9), dp(12), dp(9)],
        background_color=TEAL_SOFT,
        foreground_color=(1, 1, 1, 1),
        cursor_color=(1, 1, 1, 1),
        halign="center",
    )
    try:
        search.hint_text_color = (1, 1, 1, 0.85)
    except Exception:
        pass
    search.bind(text=home.on_search_text)
    home.search_input = search
    bar.add_widget(search)
    bar.add_widget(
        make_circle_button(
            "…",
            diameter=34,
            bg=(1, 1, 1, 0.16),
            fg=(1, 1, 1, 1),
            on_release=lambda *_: setattr(home.manager, "current", "more"),
        )
    )
    return bar


def _now_panel(home):
    panel = BoxLayout(
        orientation="horizontal",
        size_hint_y=None,
        height=dp(122),
        spacing=dp(6),
        padding=[dp(12), dp(10), dp(12), dp(6)],
    )
    tag = Card(
        orientation="vertical",
        size_hint=(None, None),
        size=(dp(64), dp(104)),
        padding=[dp(2), dp(6), dp(2), dp(6)],
        card_color=PAPER,
        radius=6,
    )
    tag.add_widget(
        make_label(
            "即\n时\n局",
            font_size=dp(17),
            color=TEXT_DARK,
            halign="center",
            valign="middle",
            height=dp(90),
        )
    )
    panel.add_widget(tag)

    grid = GridLayout(cols=4, spacing=dp(0), size_hint_y=None, height=dp(104))
    home.pillar_cells = []
    for name in ("年", "月", "日", "时"):
        col = BoxLayout(orientation="vertical", spacing=dp(0))
        col.add_widget(
            make_label(
                name,
                font_size=dp(12),
                color=LABEL_GRAY,
                halign="center",
                height=dp(22),
            )
        )
        gan_label = make_label(
            "—", font_size=dp(27), bold=True, halign="center", height=dp(41)
        )
        zhi_label = make_label(
            "—", font_size=dp(27), bold=True, halign="center", height=dp(41)
        )
        col.add_widget(gan_label)
        col.add_widget(zhi_label)
        grid.add_widget(col)
        home.pillar_cells.append((gan_label, zhi_label))
    panel.add_widget(grid)
    return panel


def _date_row(home):
    row = BoxLayout(
        orientation="horizontal",
        size_hint_y=None,
        height=dp(26),
        padding=[dp(16), dp(0), dp(16), dp(0)],
    )
    home.lunar_label = make_label(
        "农历：--", font_size=dp(10.5), color=DATE_GRAY, height=dp(22)
    )
    home.greg_label = make_label(
        "公历：--",
        font_size=dp(10.5),
        color=DATE_GRAY,
        halign="right",
        height=dp(22),
    )
    row.add_widget(home.lunar_label)
    row.add_widget(home.greg_label)
    return row


def _icon_row(home):
    row = BoxLayout(
        orientation="horizontal",
        size_hint_y=None,
        height=dp(92),
        padding=[dp(8), dp(10), dp(8), dp(8)],
    )
    items = (
        ("奇", "奇门遁甲", (0.36, 0.55, 0.85, 1), "qimen"),
        ("罗", "罗盘", (0.88, 0.29, 0.23, 1), "compass"),
        ("签", "标签管理", (0.91, 0.72, 0.29, 1), "tags"),
        ("日", "日记", (0.36, 0.55, 0.85, 1), "diary"),
    )
    for glyph, title, color, action in items:
        col = BoxLayout(orientation="vertical", spacing=dp(2))
        holder = BoxLayout(
            orientation="horizontal", size_hint_y=None, height=dp(48)
        )
        holder.add_widget(Widget())
        holder.add_widget(
            make_circle_button(
                glyph,
                diameter=44,
                bg=color,
                fg=(1, 1, 1, 1),
                on_release=lambda t=title, a=action: home.on_icon_action(t, a),
            )
        )
        holder.add_widget(Widget())
        col.add_widget(holder)
        col.add_widget(
            make_label(
                title,
                font_size=dp(9.5),
                color=(0.42, 0.44, 0.43, 1),
                halign="center",
                height=dp(18),
            )
        )
        row.add_widget(col)
    return row


def _avatar(item):
    female = item.get("gender", "男") == "女"
    holder = BoxLayout(
        orientation="vertical",
        size_hint=(None, None),
        size=(dp(46), dp(52)),
        spacing=dp(0),
        padding=[dp(2), dp(2), dp(2), dp(0)],
    )
    circle = Card(
        orientation="vertical",
        size_hint=(None, None),
        size=(dp(42), dp(42)),
        padding=[dp(1), dp(2), dp(1), dp(2)],
        card_color=(0.972, 0.855, 0.820, 1)
        if female
        else (0.780, 0.898, 0.918, 1),
        radius=21,
    )
    circle.add_widget(
        make_label(
            "女" if female else "男",
            font_size=dp(15),
            bold=True,
            color=(0.78, 0.42, 0.36, 1) if female else (0.24, 0.52, 0.62, 1),
            halign="center",
            height=dp(36),
        )
    )
    holder.add_widget(circle)
    holder.add_widget(
        make_label(
            "★" if item.get("starred") else "",
            font_size=dp(10),
            color=(0.95, 0.74, 0.24, 1),
            halign="left",
            height=dp(10),
        )
    )
    return holder


def _hairline():
    line = Widget(size_hint_y=None, height=dp(1))
    from kivy.graphics import Color, Rectangle

    with line.canvas.before:
        Color(*HAIRLINE)
        rect = Rectangle(pos=line.pos, size=line.size)
    line.bind(
        pos=lambda w, v: setattr(rect, "pos", v),
        size=lambda w, v: setattr(rect, "size", v),
    )
    return line


def _row(item):
    name = str(item.get("name", "未命名时间局"))
    time_text = str(item.get("time", ""))
    row = BoxLayout(
        orientation="horizontal",
        size_hint_y=None,
        height=dp(68),
        padding=[dp(16), dp(6), dp(16), dp(6)],
        spacing=dp(10),
    )
    row.add_widget(_avatar(item))
    row.add_widget(
        make_label(name, font_size=dp(17), color=TEXT_DARK, height=dp(30))
    )
    row.add_widget(
        make_label(
            format_birth_date(time_text),
            font_size=dp(16),
            color=DATE_GRAY,
            halign="right",
            height=dp(30),
        )
    )
    return row


def install():
    if getattr(HomeScreen, "_home_page_patched", False):
        return

    original_init = HomeScreen.__init__

    def __init__(self, **kwargs):
        original_init(self, **kwargs)
        self.clear_widgets()

        # 旧布局里被其它方法引用的隐藏 label
        self.solar_label = make_label("", font_size=dp(1), height=dp(0))
        self.location_hint = make_label("", font_size=dp(1), height=dp(0))
        self.count_label = make_label("", font_size=dp(1), height=dp(0))

        root = FloatLayout()
        content = BoxLayout(orientation="vertical", spacing=dp(0))
        content.add_widget(_header(self))
        content.add_widget(_now_panel(self))
        content.add_widget(_date_row(self))
        content.add_widget(_hairline())
        content.add_widget(_icon_row(self))
        content.add_widget(_hairline())

        self.list_layout = GridLayout(cols=1, spacing=dp(0), size_hint_y=None)
        self.list_layout.bind(
            minimum_height=self.list_layout.setter("height")
        )
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(0))
        scroll.add_widget(self.list_layout)
        content.add_widget(scroll)
        root.add_widget(content)

        fab = make_circle_button(
            "+",
            diameter=58,
            bg=(0.945, 0.565, 0.500, 1),
            fg=(1, 1, 1, 1),
            on_release=self.open_add,
        )
        fab.pos_hint = {"x": 0.045, "y": 0.045}
        root.add_widget(fab)

        self.add_widget(root)
        try:
            self.refresh_list()
        except Exception:
            traceback.print_exc()

    def update_current_time(self, _dt):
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
            gan_label.color = elem_color(pillar.gan)
            zhi_label.text = pillar.zhi
            zhi_label.color = elem_color(pillar.zhi)

    def refresh_list(self):
        self.list_layout.clear_widgets()
        items = self.filtered_items()
        if not items:
            searching = False
            try:
                searching = bool(self.search_input.text.strip())
            except Exception:
                searching = False
            self.list_layout.add_widget(
                make_label(
                    "没有匹配的时间局" if searching else "还没有保存的时间局",
                    font_size=dp(12),
                    color=LABEL_GRAY,
                    halign="center",
                    height=dp(70),
                )
            )
            return
        for key, item in items:
            self.list_layout.add_widget(_row(item))
            self.list_layout.add_widget(_hairline())

    HomeScreen.__init__ = __init__
    HomeScreen.update_current_time = update_current_time
    HomeScreen.set_current_result = set_current_result
    HomeScreen.refresh_list = refresh_list
    HomeScreen._home_page_patched = True
