# wuxing/profile_page.py
""""我的"页面（点首页左上角小人进入）。

按参考截图：
    青绿顶栏（‹ / 我的）
    大头像 + 姓名 + 手机号 / 账号 + ›
    五条列表：全量同步个人数据 / 意见反馈 / 用户协议 / 隐私声明 / 退出登陆
"""

import traceback
from threading import Thread

from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle, Triangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

from . import api_client
from . import ui as ui_mod
from .ui import Card, font_args, make_label

TEAL = (0.345, 0.722, 0.682, 1)
PAPER = (1, 1, 1, 1)
DARK = (0.180, 0.195, 0.195, 1)
GRAY = (0.615, 0.635, 0.635, 1)
HAIR = (0.910, 0.918, 0.918, 1)

ROWS = (
    ("全量同步个人数据", "\u2913", (0.910, 0.640, 0.240, 1), (0.995, 0.955, 0.870, 1), "sync"),
    ("意见反馈", "众", (0.910, 0.640, 0.240, 1), (0.995, 0.955, 0.870, 1), "feedback"),
    ("用户协议", "文", (0.620, 0.690, 0.240, 1), (0.955, 0.975, 0.895, 1), "terms"),
    ("隐私声明", "盾", (0.290, 0.360, 0.840, 1), (0.925, 0.940, 0.995, 1), "privacy"),
    ("退出登陆", "人", (0.610, 0.450, 0.790, 1), (0.960, 0.940, 0.985, 1), "logout"),
)

AGREEMENT_TEXT = (
    "一、本 App 为传统文化研究工具，所有排盘结果仅供参考，"
    "不构成任何人生、医疗、投资或法律建议。\n\n"
    "二、用户应保证录入的出生信息真实合法，不得用于侵犯他人隐私。\n\n"
    "三、App 内的技能库条文与 AI 解读属于学术整理，不代表开发者立场。\n\n"
    "四、禁止对 App 进行反向工程、二次分发或商业转售。\n\n"
    "五、开发者保留随时调整功能与条款的权利。"
)

PRIVACY_TEXT = (
    "一、App 的排盘计算全部在本机完成，出生信息默认只保存在手机本地。\n\n"
    "二、只有在您主动登录并同步后，时间局数据才会加密传输到云端保存。\n\n"
    "三、定位权限仅用于计算真太阳时，不会上传位置，也不做轨迹记录。\n\n"
    "四、账号密码使用 PBKDF2 加盐哈希存储，服务器无法还原明文。\n\n"
    "五、除法律要求外，不会向任何第三方提供您的个人信息。"
)


def _data_dir():
    try:
        from kivy.app import App

        app = App.get_running_app()
        if app is not None and app.user_data_dir:
            return app.user_data_dir
    except Exception:
        pass
    return "."


def _text(text, size=15, color=DARK, bold=False, height=None, halign="left"):
    return make_label(
        text,
        font_size=dp(size),
        color=color,
        bold=bold,
        halign=halign,
        height=dp(height if height is not None else size + 12),
    )


class Avatar(BoxLayout):
    """浅蓝灰圆形头像占位（小太阳 + 两座山，模仿参考图）。"""

    def __init__(self, diameter=96, **kwargs):
        super().__init__(
            size_hint=(None, None),
            size=(dp(diameter), dp(diameter)),
            **kwargs
        )
        self._d = dp(diameter)
        with self.canvas.before:
            Color(0.878, 0.910, 0.945, 1)
            self._bg = Ellipse()
            Color(0.815, 0.862, 0.910, 1)
            self._sun = Ellipse()
            Color(0.760, 0.820, 0.880, 1)
            self._hill1 = Triangle()
            Color(0.700, 0.775, 0.855, 1)
            self._hill2 = Triangle()
        self.bind(pos=self._sync, size=self._sync)
        self._sync()

    def _sync(self, *_):
        try:
            x, y = self.x, self.y
            w = h = self._d
            self._bg.pos = (x, y)
            self._bg.size = (w, h)
            self._sun.pos = (x + w * 0.22, y + h * 0.62)
            self._sun.size = (w * 0.24, h * 0.24)
            self._hill1.points = [
                x + w * 0.02, y + h * 0.10,
                x + w * 0.46, y + h * 0.60,
                x + w * 0.72, y + h * 0.10,
            ]
            self._hill2.points = [
                x + w * 0.40, y + h * 0.06,
                x + w * 0.76, y + h * 0.46,
                x + w * 0.98, y + h * 0.06,
            ]
        except Exception:
            pass


def _hairline(width=None):
    line = Widget(size_hint_y=None, height=dp(1))
    with line.canvas.before:
        Color(*HAIR)
        rect = Rectangle(pos=line.pos, size=line.size)
    line.bind(
        pos=lambda w, v: setattr(rect, "pos", v),
        size=lambda w, v: setattr(rect, "size", v),
    )
    return line


class ProfileScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        root = BoxLayout(orientation="vertical")

        # ---------------- 顶栏 ----------------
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
        back.bind(on_release=lambda *_: self.go_back())
        bar.add_widget(back)
        bar.add_widget(_text("我的", 17, (1, 1, 1, 1), False, 34, "center"))
        bar.add_widget(Widget(size_hint=(None, None), size=(dp(44), dp(34))))
        root.add_widget(bar)

        # ---------------- 个人信息 ----------------
        head = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(176),
            padding=[dp(20), dp(22), dp(14), dp(18)],
            spacing=dp(14),
        )
        head.add_widget(Avatar(96))

        info = BoxLayout(orientation="vertical", spacing=dp(4))
        info.add_widget(Widget(size_hint_y=None, height=dp(20)))
        self.name_label = _text("未登录", 25, DARK, False, 44)
        info.add_widget(self.name_label)
        self.sub_label = _text("点击右侧 › 登录或查看账号", 14, GRAY, False, 30)
        info.add_widget(self.sub_label)
        head.add_widget(info)
        head.add_widget(_text("›", 26, (0.45, 0.47, 0.47, 1), False, 40, "right"))
        head_wrap = BoxLayout(
            orientation="vertical", size_hint_y=None, height=dp(176)
        )
        tap = _TapLayout(on_tap=self.open_settings)
        tap.add_widget(head)
        head_wrap.add_widget(tap)
        head_wrap.add_widget(_hairline())
        root.add_widget(head_wrap)

        # ---------------- 列表 ----------------
        body = BoxLayout(orientation="vertical", spacing=dp(0), size_hint_y=None)
        body.bind(minimum_height=body.setter("height"))
        for title, glyph, fg, bg, action in ROWS:
            body.add_widget(self._row(title, glyph, fg, bg, action))
            body.add_widget(_hairline())
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(0))
        holder = BoxLayout(orientation="vertical", size_hint_y=None)
        holder.bind(minimum_height=holder.setter("height"))
        holder.add_widget(body)
        holder.add_widget(Widget(size_hint_y=None, height=dp(1)))
        scroll.add_widget(holder)
        root.add_widget(scroll)

        with root.canvas.before:
            Color(*PAPER)
            root._bg = Rectangle(pos=root.pos, size=root.size)
        root.bind(
            pos=lambda w, v: setattr(root._bg, "pos", v),
            size=lambda w, v: setattr(root._bg, "size", v),
        )
        self.add_widget(root)

    # ------------------------------------------------------------
    def _row(self, title, glyph, fg, bg, action):
        row = _TapLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(62),
            padding=[dp(20), dp(10), dp(18), dp(10)],
            spacing=dp(12),
            on_tap=lambda: self.handle(action),
        )
        icon = Card(
            orientation="vertical",
            size_hint=(None, None),
            size=(dp(30), dp(30)),
            padding=[dp(0), dp(2), dp(0), dp(1)],
            card_color=bg,
            radius=7,
        )
        icon.add_widget(_text(glyph, 15, fg, True, 26, "center"))
        row.add_widget(icon)
        row.add_widget(_text(title, 16, DARK, False, 30, "left"))
        if action != "logout":
            row.add_widget(_text("›", 20, (0.62, 0.64, 0.64, 1), False, 30, "right"))
        else:
            row.add_widget(Widget(size_hint_x=None, width=dp(10)))
        return row

    # ------------------------------------------------------------
    def go_back(self, *_):
        self.manager.current = "home"

    def open_settings(self, *_):
        try:
            target = self.manager.get_screen("settings")
            from .ui_2 import refresh_account_section

            refresh_account_section(target)
        except Exception:
            pass
        try:
            self.manager.current = "settings"
        except Exception:
            traceback.print_exc()

    def on_pre_enter(self, *_):
        self.refresh_account()

    def refresh_account(self):
        try:
            account = api_client.load_account(_data_dir())
        except Exception:
            account = {"nickname": "", "username": "", "token": ""}
        token = account.get("token") or ""
        name = account.get("nickname") or account.get("username") or ""
        if token and name:
            self.name_label.text = name
            username = account.get("username") or ""
            self.sub_label.text = username or "已登录"
        else:
            self.name_label.text = "未登录"
            self.sub_label.text = "点击右侧 › 登录或查看账号"

    # ------------------------------------------------------------
    def handle(self, action):
        if action == "sync":
            self.do_sync()
        elif action == "feedback":
            self.show_text_popup("意见反馈", "请把建议发到：zkn12306@outlook.com\n\n感谢你的反馈！")
        elif action == "terms":
            self.show_text_popup("用户协议", AGREEMENT_TEXT)
        elif action == "privacy":
            self.show_text_popup("隐私声明", PRIVACY_TEXT)
        elif action == "logout":
            self.do_logout()

    def show_text_popup(self, title, text):
        content = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(8))
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(2))
        label = _text(text, 12.5, DARK, False, 20, "left")
        label.bind(
            width=lambda w, v: setattr(w, "text_size", (v, None))
        )
        label.size_hint_y = None
        label.bind(texture_size=lambda w, v: setattr(w, "height", max(dp(40), v[1])))
        scroll.add_widget(label)
        content.add_widget(scroll)
        close = Button(
            text="知道了",
            font_size=dp(14),
            color=(1, 1, 1, 1),
            background_normal="",
            background_down="",
            background_color=TEAL,
            size_hint_y=None,
            height=dp(44),
            **font_args()
        )
        content.add_widget(close)
        popup = Popup(
            title=title,
            content=content,
            size_hint=(0.92, 0.72),
            title_font=ui_mod.FONT_ARGS.get("font_name") if ui_mod.FONT_ARGS else None,
        )
        close.bind(on_release=lambda *_: popup.dismiss())
        popup.open()

    def do_sync(self):
        if not api_client.is_logged_in(_data_dir()):
            self.show_text_popup("提示", "请先登录账号，再同步数据。")
            return
        try:
            home = self.manager.get_screen("home")
        except Exception:
            home = None
        content = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(6))
        status = _text("正在同步……", 13, GRAY, False, 30, "center")
        content.add_widget(status)
        popup = Popup(
            title="全量同步个人数据",
            content=content,
            size_hint=(0.8, 0.3),
            auto_dismiss=False,
            title_font=ui_mod.FONT_ARGS.get("font_name") if ui_mod.FONT_ARGS else None,
        )

        def work():
            try:
                pushed = 0
                pulled = 0
                if home is not None:
                    pushed = api_client.push_all(_data_dir(), home.saved_charts)
                    pulled = api_client.pull_into(_data_dir(), home.saved_charts)
                    home.save_saved_charts()
                    Clock.schedule_once(lambda _dt: home.refresh_list(), 0)
                message = "同步完成：上传 %d 条，拉取 %d 条" % (pushed, pulled)
            except Exception as exc:
                message = "同步失败：" + str(exc)
            Clock.schedule_once(
                lambda _dt: (status.__setattr__("text", message)), 0
            )

        Thread(target=work, daemon=True).start()
        popup.open()

    def do_logout(self):
        if not api_client.is_logged_in(_data_dir()):
            try:
                from .ui_2 import LoginPopup

                LoginPopup(on_success=self.refresh_account).open()
            except Exception:
                traceback.print_exc()
            return
        try:
            api_client.logout(_data_dir())
        except Exception:
            traceback.print_exc()
        self.refresh_account()
        self.show_text_popup("提示", "已退出登陆。")


class _TapLayout(BoxLayout):
    """整块可点的 BoxLayout。"""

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


def install():
    if getattr(ui_mod, "_profile_page_installed", False):
        return
    ui_mod.ProfileScreen = ProfileScreen
    ui_mod._profile_page_installed = True
