# wuxing/ui_2.py
"""增量补丁 2：账号体系（邀请码注册 / 登录）+ 管理员邀请码管理。

不改 ui.py、不改 ai.py。main.py 里把 "wuxing.ui_2" 加进 PATCH_MODULES 即可。

功能：
    1. 启动时若未登录，先进入「登录 / 注册」页；注册必须填邀请码。
    2. 管理员邀请码：JSN9134（主）、zkn@20120211（备用）。
    3. 管理员首页多一个「邀请码」入口，可随机生成、删除、写备注、打标记。
"""

import traceback

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

from . import api_client
from .ui import (
    BG,
    CARD,
    CARD_SOFT,
    GOLD,
    GREEN,
    GREEN_LIGHT,
    MUTED,
    ORANGE,
    RED,
    TEXT,
    Card,
    make_button,
    make_input,
    make_label,
)
from .ui import HomeScreen, WuxingApp
from threading import Thread


def data_dir():
    """拿到 App 的私有目录（和 HomeScreen 用的同一个）。"""
    try:
        app = App.get_running_app()
        if app is not None and app.user_data_dir:
            return app.user_data_dir
    except Exception:
        pass
    return "."


def account_state():
    """返回本地账号配置（含 role）。"""
    state = api_client.load_account(data_dir())
    role = ""
    if state.get("token"):
        try:
            info = api_client.profile(data_dir())
            if info:
                role = info.get("role", "") or ""
        except Exception:
            role = ""
    state["role"] = role
    return state


class LoginScreen(Screen):
    """登录 / 注册。注册必须填邀请码。"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.mode = "login"
        self._busy = False

        root = BoxLayout(
            orientation="vertical",
            padding=[dp(18), dp(10), dp(18), dp(10)],
            spacing=dp(6),
        )

        root.add_widget(
            make_label(
                "五行排盘",
                font_size=dp(26),
                bold=True,
                color=GREEN,
                halign="center",
                height=dp(46),
            )
        )
        root.add_widget(
            make_label(
                "请登录后使用",
                font_size=dp(11),
                color=MUTED,
                halign="center",
                height=dp(20),
            )
        )

        scroll = ScrollView(do_scroll_x=False, bar_width=dp(2))
        form = BoxLayout(
            orientation="vertical",
            spacing=dp(5),
            size_hint_y=None,
        )
        form.bind(minimum_height=form.setter("height"))

        card = Card(
            orientation="vertical",
            padding=dp(12),
            spacing=dp(4),
            size_hint_y=None,
            height=dp(360),
            card_color=CARD,
        )

        card.add_widget(self._hint("用户名（小写字母/数字/下划线）"))
        self.username_input = make_input(
            hint_text="例如 colin",
            height=dp(40),
            font_size=dp(13),
        )
        card.add_widget(self.username_input)

        card.add_widget(self._hint("密码（至少 6 位）"))
        self.password_input = make_input(
            hint_text="密码",
            password=True,
            height=dp(40),
            font_size=dp(13),
        )
        card.add_widget(self.password_input)

        self.nickname_box = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            height=0,
        )
        self.nickname_box.add_widget(self._hint("昵称（可不填）"))
        self.nickname_input = make_input(
            hint_text="显示的名字",
            height=dp(40),
            font_size=dp(13),
        )
        self.nickname_box.add_widget(self.nickname_input)
        self.nickname_box.height = dp(64)
        card.add_widget(self.nickname_box)

        self.invite_box = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            height=0,
        )
        self.invite_box.add_widget(self._hint("邀请码（必填）"))
        self.invite_input = make_input(
            hint_text="向管理员索取",
            height=dp(40),
            font_size=dp(13),
        )
        self.invite_box.add_widget(self.invite_input)
        self.invite_box.height = dp(64)
        card.add_widget(self.invite_box)

        form.add_widget(card)

        self.message = make_label(
            "",
            font_size=dp(10.5),
            color=RED,
            height=dp(36),
        )
        form.add_widget(self.message)

        self.submit_button = make_button(
            "登录",
            height=dp(48),
            font_size=dp(15),
            on_release=self.submit,
        )
        form.add_widget(self.submit_button)

        self.switch_button = make_button(
            "没有账号？用邀请码注册",
            height=dp(42),
            font_size=dp(12),
            background_color=CARD_SOFT,
            color=GREEN,
            on_release=self.switch_mode,
        )
        form.add_widget(self.switch_button)

        offline_button = make_button(
            "遇到问题？临时离线使用",
            height=dp(32),
            font_size=dp(9.5),
            background_color=(0, 0, 0, 0),
            color=MUTED,
        )
        offline_button.bind(on_release=self.use_offline)
        form.add_widget(offline_button)

        form.add_widget(Widget(size_hint_y=None, height=dp(10)))
        scroll.add_widget(form)
        root.add_widget(scroll)
        self.add_widget(root)
        self.refresh_mode()

    def _hint(self, text):
        return make_label(
            text,
            font_size=dp(10),
            color=MUTED,
            height=dp(20),
        )

    def refresh_mode(self):
        is_login = self.mode == "login"
        self.nickname_box.height = dp(0) if is_login else dp(64)
        self.invite_box.height = dp(0) if is_login else dp(64)
        self.submit_button.text = "登录" if is_login else "注册并登录"
        self.switch_button.text = (
            "没有账号？用邀请码注册"
            if is_login
            else "已有账号？返回登录"
        )

    def switch_mode(self, *_):
        self.mode = "login" if self.mode == "register" else "register"
        self.message.text = ""
        self.refresh_mode()

    def submit(self, *_):
        if self._busy:
            return
        username = self.username_input.text.strip()
        password = self.password_input.text.strip()
        if not username or not password:
            self.message.text = "请填写用户名和密码"
            return
        self._busy = True
        self.submit_button.disabled = True
        self.message.text = "请稍候……"

        mode = self.mode
        nickname = self.nickname_input.text.strip()
        invite = self.invite_input.text.strip()

        def work():
            try:
                if mode == "register":
                    api_client.register(
                        data_dir(), username, password, nickname
                    )
                else:
                    api_client.login(data_dir(), username, password)
                error = None
            except Exception as exc:
                error = str(exc)
            Clock.schedule_once(
                lambda _dt: self._done(error),
                0,
            )

        Thread(target=work, daemon=True).start()

    def use_offline(self, *_):
        """服务器不可用时先离线用，功能不受影响，只是不同步。"""
        self.message.text = ""
        self.manager.current = "home"

    def _done(self, error):
        self._busy = False
        self.submit_button.disabled = False
        if error:
            self.message.text = "失败：" + error
            return
        self.message.text = ""
        self.password_input.text = ""
        self.manager.current = "home"


class InviteScreen(Screen):
    """管理员：邀请码发放与管理。"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._busy = False
        self._invites = []

        root = BoxLayout(
            orientation="vertical",
            padding=[dp(12), dp(6), dp(12), dp(8)],
            spacing=dp(6),
        )

        top = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(42),
            spacing=dp(8),
        )
        top.add_widget(
            make_button(
                "‹ 首页",
                size_hint=(None, None),
                size=(dp(70), dp(33)),
                font_size=dp(12),
                background_color=(0.420, 0.450, 0.410, 1),
                on_release=self.go_back,
            )
        )
        top.add_widget(
            make_label(
                "邀请码",
                font_size=dp(20),
                bold=True,
                color=GREEN,
                height=dp(38),
            )
        )
        root.add_widget(top)

        gen_card = Card(
            orientation="vertical",
            padding=dp(10),
            spacing=dp(4),
            size_hint_y=None,
            height=dp(148),
            card_color=CARD,
        )
        gen_card.add_widget(
            make_label(
                "生成新邀请码",
                font_size=dp(11.5),
                bold=True,
                color=GREEN,
                height=dp(20),
            )
        )
        row = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(38),
            spacing=dp(6),
        )
        self.count_input = make_input(
            text="1",
            hint_text="数量",
            height=dp(38),
            font_size=dp(12),
            padding=[dp(8), dp(8), dp(8), dp(8)],
        )
        self.note_input = make_input(
            hint_text="备注，例如 给张三",
            height=dp(38),
            font_size=dp(12),
            padding=[dp(8), dp(8), dp(8), dp(8)],
        )
        row.add_widget(self.count_input)
        row.add_widget(self.note_input)
        row.add_widget(
            make_button(
                "生成",
                size_hint=(None, None),
                size=(dp(62), dp(38)),
                font_size=dp(12.5),
                on_release=self.generate,
            )
        )
        gen_card.add_widget(row)
        self.status = make_label(
            "",
            font_size=dp(9.5),
            color=ORANGE,
            height=dp(20),
        )
        gen_card.add_widget(self.status)
        gen_card.add_widget(
            make_label(
                "普通用户注册时必须填这里的邀请码",
                font_size=dp(9),
                color=MUTED,
                height=dp(18),
            )
        )
        root.add_widget(gen_card)

        self.list_layout = GridLayout(
            cols=1,
            spacing=dp(5),
            size_hint_y=None,
        )
        self.list_layout.bind(
            minimum_height=self.list_layout.setter("height")
        )
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(2))
        scroll.add_widget(self.list_layout)
        root.add_widget(scroll)

        root.add_widget(
            make_button(
                "刷新",
                height=dp(40),
                font_size=dp(12.5),
                background_color=(0.360, 0.440, 0.380, 1),
                on_release=self.reload,
            )
        )
        self.add_widget(root)

    def on_pre_enter(self, *_):
        self.reload()

    def go_back(self, *_):
        self.manager.current = "home"

    def reload(self, *_):
        self.status.text = "读取中……"

        def work():
            rows = _fetch_invites()
            Clock.schedule_once(lambda _dt: self._render(rows), 0)

        Thread(target=work, daemon=True).start()

    def _render(self, rows):
        self._invites = rows
        self.list_layout.clear_widgets()
        if not rows:
            self.status.text = "还没有邀请码"
            return
        unused = len([r for r in rows if not r.get("used")])
        self.status.text = (
            "共 " + str(len(rows)) + " 个，未使用 " + str(unused) + " 个"
        )
        for item in rows:
            self.list_layout.add_widget(self._row(item))

    def _row(self, item):
        code = str(item.get("code", ""))
        note = str(item.get("note", ""))
        used = bool(item.get("used"))
        flagged = bool(item.get("flagged"))
        used_by = str(item.get("used_by", ""))

        card = Card(
            orientation="vertical",
            padding=[dp(9), dp(5), dp(9), dp(5)],
            spacing=dp(2),
            size_hint_y=None,
            height=dp(96),
            card_color=(1.0, 0.98, 0.90, 1) if flagged else CARD,
            radius=10,
        )
        head = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(26),
        )
        head.add_widget(
            make_label(
                ("★ " if flagged else "") + code,
                font_size=dp(15),
                bold=True,
                color=(GOLD if flagged else TEXT),
                height=dp(26),
            )
        )
        head.add_widget(Widget())
        head.add_widget(
            make_label(
                ("已用 " + used_by) if used else "未使用",
                font_size=dp(9.5),
                color=MUTED,
                halign="right",
                height=dp(26),
            )
        )
        card.add_widget(head)

        card.add_widget(
            make_label(
                ("备注：" + note) if note else "备注：无",
                font_size=dp(9.5),
                color=MUTED,
                height=dp(18),
            )
        )

        actions = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(34),
            spacing=dp(4),
        )
        actions.add_widget(
            make_button(
                "取消标记" if flagged else "标记",
                height=dp(34),
                font_size=dp(10.5),
                background_color=(0.86, 0.78, 0.50, 1) if flagged else CARD_SOFT,
                color=(1, 1, 1, 1) if flagged else TEXT,
                on_release=lambda _btn, c=code: self.toggle_flag(c),
            )
        )
        actions.add_widget(
            make_button(
                "备注",
                height=dp(34),
                font_size=dp(10.5),
                background_color=CARD_SOFT,
                color=TEXT,
                on_release=lambda _btn, c=code, n=note: self.edit_note(c, n),
            )
        )
        actions.add_widget(
            make_button(
                "删除",
                height=dp(34),
                font_size=dp(10.5),
                background_color=RED,
                on_release=lambda _btn, c=code: self.delete_code(c),
            )
        )
        card.add_widget(actions)
        return card

    def generate(self, *_):
        try:
            count = int(self.count_input.text.strip() or "1")
        except Exception:
            self.status.text = "数量要填数字"
            return
        count = max(1, min(20, count))
        note = self.note_input.text.strip()
        self.status.text = "生成中……"

        def work():
            try:
                created = api_client.generate_invites(
                    data_dir(), count, note
                )
                error = None
            except Exception as exc:
                created = []
                error = str(exc)
            Clock.schedule_once(
                lambda _dt: self._generated(created, error),
                0,
            )

        Thread(target=work, daemon=True).start()

    def _generated(self, created, error):
        if error:
            self.status.text = "生成失败：" + error
            return
        self.status.text = "已生成：" + "、".join(created)
        self.note_input.text = ""
        self.reload()

    def toggle_flag(self, code):
        self.status.text = "处理中……"

        def work():
            try:
                api_client.flag_invite(data_dir(), code)
                error = None
            except Exception as exc:
                error = str(exc)
            Clock.schedule_once(lambda _dt: self._after(error), 0)

        Thread(target=work, daemon=True).start()

    def edit_note(self, code, current):
        content = BoxLayout(
            orientation="vertical",
            padding=dp(12),
            spacing=dp(6),
        )
        content.add_widget(
            make_label(
                "备注：" + code,
                font_size=dp(12),
                color=TEXT,
                height=dp(26),
            )
        )
        note_input = make_input(
            text=current,
            hint_text="例如 给张三",
            height=dp(40),
            font_size=dp(12),
        )
        content.add_widget(note_input)
        buttons = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(42),
            spacing=dp(8),
        )
        cancel = make_button(
            "取消",
            height=dp(42),
            font_size=dp(12.5),
            background_color=(0.60, 0.60, 0.58, 1),
        )
        save = make_button("保存", height=dp(42), font_size=dp(12.5))
        buttons.add_widget(cancel)
        buttons.add_widget(save)
        content.add_widget(buttons)
        popup = Popup(
            title="修改备注",
            content=content,
            size_hint=(0.9, 0.34),
            auto_dismiss=False,
        )
        cancel.bind(on_release=lambda *_: popup.dismiss())

        def do_save(*_):
            value = note_input.text.strip()

            def work():
                try:
                    api_client.note_invite(data_dir(), code, value)
                    error = None
                except Exception as exc:
                    error = str(exc)
                Clock.schedule_once(
                    lambda _dt: self._after(error, popup), 0
                )

            Thread(target=work, daemon=True).start()

        save.bind(on_release=do_save)
        popup.open()

    def delete_code(self, code):
        content = BoxLayout(
            orientation="vertical",
            padding=dp(12),
            spacing=dp(6),
        )
        content.add_widget(
            make_label(
                "确定删除邀请码 " + code + "？",
                font_size=dp(12.5),
                color=TEXT,
                height=dp(30),
            )
        )
        content.add_widget(
            make_label(
                "删除后该邀请码立即失效。",
                font_size=dp(9.5),
                color=MUTED,
                height=dp(24),
            )
        )
        buttons = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(42),
            spacing=dp(8),
        )
        cancel = make_button(
            "取消",
            height=dp(42),
            font_size=dp(12.5),
            background_color=(0.60, 0.60, 0.58, 1),
        )
        confirm = make_button(
            "删除",
            height=dp(42),
            font_size=dp(12.5),
            background_color=RED,
        )
        buttons.add_widget(cancel)
        buttons.add_widget(confirm)
        content.add_widget(buttons)
        popup = Popup(
            title="删除邀请码",
            content=content,
            size_hint=(0.9, 0.36),
            auto_dismiss=False,
        )
        cancel.bind(on_release=lambda *_: popup.dismiss())

        def do_delete(*_):
            def work():
                try:
                    api_client.delete_invite(data_dir(), code)
                    error = None
                except Exception as exc:
                    error = str(exc)
                Clock.schedule_once(
                    lambda _dt: self._after(error, popup), 0
                )

            Thread(target=work, daemon=True).start()

        confirm.bind(on_release=do_delete)
        popup.open()

    def _after(self, error, popup=None):
        if popup is not None:
            popup.dismiss()
        self.status.text = ("失败：" + error) if error else ""
        self.reload()


def _fetch_invites():
    try:
        return api_client.list_invites(data_dir())
    except Exception:
        return []


# ============================================================
# 安装补丁
# ============================================================
def _root_of(screen):
    """取 Screen 里唯一的根布局。"""
    for child in screen.children:
        if isinstance(child, BoxLayout):
            return child
    return None


def _refresh_admin_entry(home):
    """管理员在首页多一个「邀请码」按钮；普通用户自动隐藏。"""
    try:
        state = account_state()
    except Exception:
        return
    is_admin = state.get("role") == "admin"

    button = getattr(home, "_invite_button", None)
    root = _root_of(home)
    if root is None:
        return

    if not is_admin:
        if button is not None and button.parent is not None:
            try:
                root.remove_widget(button)
            except Exception:
                pass
            home._invite_button = None
        return

    if button is not None and button.parent is not None:
        return

    button = make_button(
        "邀请码管理",
        height=dp(40),
        font_size=dp(12.5),
        background_color=(0.88, 0.72, 0.35, 1),
        color=(1, 1, 1, 1),
        on_release=lambda *_: setattr(home.manager, "current", "invite"),
    )
    home._invite_button = button
    try:
        root.add_widget(button, index=1)
    except Exception:
        try:
            root.add_widget(button)
        except Exception:
            pass


def install():
    """挂到 WuxingApp 和 HomeScreen 上。只执行一次。"""
    if getattr(WuxingApp, "_account_patched", False):
        return

    original_build = WuxingApp.build
    original_home_pre_enter = HomeScreen.on_pre_enter

    def build_with_account(self):
        root = original_build(self)
        try:
            manager = None
            for child in root.children:
                if child.__class__.__name__ == "ScreenManager":
                    manager = child
                    break
            if manager is None:
                for child in root.children:
                    if hasattr(child, "add_widget") and hasattr(
                        child, "current"
                    ):
                        manager = child
                        break
            if manager is not None:
                if "login" not in manager.screen_names:
                    manager.add_widget(LoginScreen(name="login"))
                if "invite" not in manager.screen_names:
                    manager.add_widget(InviteScreen(name="invite"))
                if not api_client.is_logged_in(data_dir()):
                    manager.current = "login"
        except Exception:
            traceback.print_exc()
        return root

    def home_pre_enter(self, *args):
        try:
            original_home_pre_enter(self, *args)
        except Exception:
            pass
        try:
            _refresh_admin_entry(self)
        except Exception:
            traceback.print_exc()

    WuxingApp.build = build_with_account
    HomeScreen.on_pre_enter = home_pre_enter
    WuxingApp._account_patched = True
