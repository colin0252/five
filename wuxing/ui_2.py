# wuxing/ui_2.py
"""增量补丁 2：邀请码门禁 + 账号体系 + 邀请码管理。

不改 ui.py、不改 ai.py。main.py 里把 "wuxing.ui_2" 加进 PATCH_MODULES 即可。

设计：
1. 第一次打开 App：必须输入邀请码才能进入（全屏激活页，不填不给用）。
2. 激活过一次后，以后打开直接进首页。
3. 登录 / 注册入口在「设置」页最上面的「账号」模块（首页点左上角「我」）。
4. 注册必须填邀请码，邀请码是否有效、是不是管理员，全部由服务器判断。
5. 管理员登录后，账号模块里多一个「邀请码管理」。
"""

import json
import os
import traceback
from datetime import datetime
from threading import Thread

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

from . import api_client
from .ui import (
    CARD,
    CARD_SOFT,
    FONT_ARGS,
    GOLD,
    GREEN,
    MUTED,
    ORANGE,
    RED,
    TEXT,
    Card,
    make_button,
    make_circle_button,
    make_input,
    make_label,
)
from .ui import HomeScreen, SettingsScreen, WuxingApp

ACTIVATION_FILE = "activation.json"


def copy_text(text):
    """把文字复制到系统剪贴板。"""
    text = str(text or "")
    if not text:
        return False
    try:
        from kivy.core.clipboard import Clipboard

        Clipboard.copy(text)
        return True
    except Exception:
        pass
    try:
        from pyobjus import autoclass

        UIPasteboard = autoclass("UIPasteboard")
        UIPasteboard.generalPasteboard().setString_(text)
        return True
    except Exception:
        return False


def paste_text():
    """从系统剪贴板读取文字。"""
    try:
        from kivy.core.clipboard import Clipboard

        value = Clipboard.paste()
        if value:
            return str(value)
    except Exception:
        pass
    try:
        from pyobjus import autoclass

        UIPasteboard = autoclass("UIPasteboard")
        value = UIPasteboard.generalPasteboard().string()
        if value is not None:
            return str(value)
    except Exception:
        pass
    return ""


# ============================================================
# 目录 / 激活状态
# ============================================================
def data_dir():
    """App 私有目录。"""
    try:
        app = App.get_running_app()
        if app is not None and app.user_data_dir:
            return app.user_data_dir
    except Exception:
        pass
    return "."


def load_activation(base_dir=None):
    path = os.path.join(base_dir or data_dir(), ACTIVATION_FILE)
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as file:
            data = json.load(file)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_activation(code=None, base_dir=None):
    """只记录「已激活」这个状态，不把邀请码明文存到本地。"""
    base = base_dir or data_dir()
    try:
        os.makedirs(base, exist_ok=True)
        payload = {
            "activated": True,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        path = os.path.join(base, ACTIVATION_FILE)
        temp_path = path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as file:
            json.dump(payload, file, ensure_ascii=False, indent=2)
        os.replace(temp_path, path)
    except Exception:
        traceback.print_exc()


def is_activated(base_dir=None):
    """本机是否已激活。已登录也算激活。"""
    base = base_dir or data_dir()
    if load_activation(base).get("activated"):
        return True
    try:
        if api_client.is_logged_in(base):
            return True
    except Exception:
        pass
    return False


def current_role():
    """当前登录用户的角色（读本地缓存，不联网）。"""
    try:
        path = os.path.join(data_dir(), api_client.CONFIG_NAME)
        if not os.path.isfile(path):
            return ""
        with open(path, "r", encoding="utf-8") as file:
            data = json.load(file)
        if not isinstance(data, dict):
            return ""
        return str(data.get("role") or "")
    except Exception:
        return ""


def persist_role(role):
    """把角色写进 account.json，供离线读取。"""
    try:
        path = os.path.join(data_dir(), api_client.CONFIG_NAME)
        data = {}
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as file:
                    loaded = json.load(file)
                if isinstance(loaded, dict):
                    data = loaded
            except Exception:
                data = {}
        data["role"] = role or ""
        temp_path = path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
        os.replace(temp_path, path)
    except Exception:
        traceback.print_exc()


def _activate_request(invite):
    """调用 Worker 校验邀请码（不消耗）。"""
    account = api_client.load_account(data_dir())
    url = api_client._endpoint(account) + "/api/activate"
    data = api_client._request("POST", url, {"invite": invite})
    if not data.get("ok"):
        raise api_client.ApiError(data.get("error") or "激活失败")
    return data


# ============================================================
# 登录 / 注册弹窗
# ============================================================
class LoginPopup(Popup):
    def __init__(self, on_success=None, **kwargs):
        kwargs.setdefault("title", "登录")
        kwargs.setdefault("size_hint", (0.94, 0.62))
        kwargs.setdefault("auto_dismiss", False)
        if FONT_ARGS:
            kwargs.setdefault("title_font", FONT_ARGS["font_name"])
        super().__init__(**kwargs)
        self.on_success = on_success
        self.mode = "login"
        self._busy = False

        content = BoxLayout(
            orientation="vertical",
            padding=[dp(16), dp(12), dp(16), dp(12)],
            spacing=dp(5),
        )

        self.mode_row = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(38),
            spacing=dp(6),
        )
        self.login_tab = make_button(
            "登录", height=dp(38), font_size=dp(12.5)
        )
        self.register_tab = make_button(
            "注册（需邀请码）",
            height=dp(38),
            font_size=dp(12),
            background_color=CARD_SOFT,
            color=TEXT,
        )
        self.login_tab.bind(on_release=lambda *_: self.set_mode("login"))
        self.register_tab.bind(
            on_release=lambda *_: self.set_mode("register")
        )
        self.mode_row.add_widget(self.login_tab)
        self.mode_row.add_widget(self.register_tab)
        content.add_widget(self.mode_row)

        content.add_widget(self._hint("用户名（小写字母 / 数字 / 下划线）"))
        self.username_input = make_input(
            hint_text="例如 colin",
            height=dp(40),
            font_size=dp(13),
        )
        content.add_widget(self.username_input)

        content.add_widget(self._hint("密码（至少 6 位）"))
        self.password_input = make_input(
            hint_text="密码",
            password=True,
            height=dp(40),
            font_size=dp(13),
        )
        content.add_widget(self.password_input)

        self.nickname_box = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            height=dp(0),
        )
        self.nickname_box.add_widget(self._hint("昵称（可不填）"))
        self.nickname_input = make_input(
            hint_text="显示的名字",
            height=dp(40),
            font_size=dp(13),
        )
        self.nickname_box.add_widget(self.nickname_input)
        content.add_widget(self.nickname_box)

        self.invite_box = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            height=dp(0),
        )
        self.invite_box.add_widget(self._hint("邀请码（必填）"))
        invite_row = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(40),
            spacing=dp(6),
        )
        self.invite_input = make_input(
            hint_text="向管理员索取",
            height=dp(40),
            font_size=dp(13),
        )
        invite_row.add_widget(self.invite_input)
        invite_row.add_widget(
            make_button(
                "粘贴",
                size_hint=(None, None),
                size=(dp(50), dp(40)),
                font_size=dp(11.5),
                background_color=CARD_SOFT,
                color=TEXT,
                on_release=self.paste_invite,
            )
        )
        self.invite_box.add_widget(invite_row)
        content.add_widget(self.invite_box)

        self.message = make_label(
            "",
            font_size=dp(10),
            color=RED,
            height=dp(34),
        )
        content.add_widget(self.message)

        # 撑开剩余空间，让按钮贴在弹窗底部
        content.add_widget(Widget())

        buttons = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(44),
            spacing=dp(8),
        )
        cancel = make_button(
            "取消",
            height=dp(44),
            font_size=dp(13),
            background_color=(0.60, 0.60, 0.58, 1),
        )
        self.submit_button = make_button(
            "登录", height=dp(44), font_size=dp(13)
        )
        buttons.add_widget(cancel)
        buttons.add_widget(self.submit_button)
        content.add_widget(buttons)

        self.content = content
        cancel.bind(on_release=lambda *_: self.dismiss())
        self.submit_button.bind(on_release=self.submit)
        self.refresh_mode()

    def _hint(self, text):
        return make_label(
            text,
            font_size=dp(10),
            color=MUTED,
            height=dp(18),
        )

    def paste_invite(self, *_):
        value = paste_text().strip()
        if value:
            self.invite_input.text = value
            self.message.text = ""
        else:
            self.message.text = "剪贴板里没有文字"

    def set_mode(self, mode):
        self.mode = mode
        self.message.text = ""
        self.refresh_mode()

    def refresh_mode(self):
        is_login = self.mode == "login"
        self.title = "登录" if is_login else "注册"
        self.nickname_box.height = dp(0) if is_login else dp(62)
        self.invite_box.height = dp(0) if is_login else dp(62)
        self.submit_button.text = "登录" if is_login else "注册并登录"
        active = GREEN
        inactive = CARD_SOFT
        self.login_tab.background_color = active if is_login else inactive
        self.login_tab.color = (1, 1, 1, 1) if is_login else TEXT
        self.register_tab.background_color = (
            inactive if is_login else active
        )
        self.register_tab.color = TEXT if is_login else (1, 1, 1, 1)
        self.size_hint = (0.94, 0.62 if is_login else 0.80)

    def submit(self, *_):
        if self._busy:
            return
        username = self.username_input.text.strip().lower()
        password = self.password_input.text.strip()
        if not username or not password:
            self.message.text = "请填写用户名和密码"
            return
        if self.mode == "register" and not self.invite_input.text.strip():
            self.message.text = "注册必须填写邀请码"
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
                        data_dir(), username, password, nickname, invite
                    )
                else:
                    api_client.login(data_dir(), username, password)
                try:
                    info = api_client.profile(data_dir())
                    persist_role((info or {}).get("role", ""))
                except Exception:
                    persist_role("")
                error = None
            except Exception as exc:
                error = str(exc)
            Clock.schedule_once(lambda _dt: self._done(error), 0)

        Thread(target=work, daemon=True).start()

    def _done(self, error):
        self._busy = False
        self.submit_button.disabled = False
        if error:
            self.message.text = "失败：" + error
            return
        self.password_input.text = ""
        self.dismiss()
        if self.on_success is not None:
            try:
                self.on_success()
            except Exception:
                traceback.print_exc()


# ============================================================
# 首次启动：邀请码激活页
# ============================================================
class ActivationScreen(Screen):
    """第一次打开 App 时显示，未激活不能进入主界面。"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._busy = False

        root = BoxLayout(
            orientation="vertical",
            padding=[dp(24), dp(26), dp(24), dp(18)],
            spacing=dp(8),
        )

        logo_row = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(92),
        )
        logo_row.add_widget(Widget())
        logo_row.add_widget(
            make_circle_button(
                "五",
                diameter=80,
                bg=GREEN,
                fg=(1, 1, 1, 1),
            )
        )
        logo_row.add_widget(Widget())
        root.add_widget(logo_row)

        root.add_widget(
            make_label(
                "五行排盘",
                font_size=dp(30),
                bold=True,
                color=GREEN,
                halign="center",
                height=dp(44),
            )
        )
        root.add_widget(
            make_label(
                "四柱 · 奇门 · 盲派",
                font_size=dp(11),
                color=MUTED,
                halign="center",
                height=dp(20),
            )
        )
        root.add_widget(Widget(size_hint_y=None, height=dp(16)))

        card = Card(
            orientation="vertical",
            padding=[dp(18), dp(14), dp(18), dp(14)],
            spacing=dp(8),
            size_hint_y=None,
            height=dp(238),
            card_color=CARD,
        )
        card.add_widget(
            make_label(
                "输入邀请码",
                font_size=dp(15),
                bold=True,
                color=TEXT,
                height=dp(24),
            )
        )
        card.add_widget(
            make_label(
                "内测阶段，需要管理员发放的邀请码",
                font_size=dp(9.5),
                color=MUTED,
                height=dp(18),
            )
        )
        input_row = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(50),
            spacing=dp(6),
        )
        self.invite_input = make_input(
            hint_text="请输入邀请码",
            height=dp(50),
            font_size=dp(17),
            padding=[dp(12), dp(14), dp(12), dp(14)],
        )
        input_row.add_widget(self.invite_input)
        input_row.add_widget(
            make_button(
                "粘贴",
                size_hint=(None, None),
                size=(dp(58), dp(50)),
                font_size=dp(12.5),
                background_color=CARD_SOFT,
                color=TEXT,
                on_release=self.paste,
            )
        )
        card.add_widget(input_row)
        self.status = make_label(
            "",
            font_size=dp(10),
            color=RED,
            height=dp(24),
        )
        card.add_widget(self.status)
        self.submit_button = make_button(
            "激活并进入", height=dp(48), font_size=dp(15)
        )
        self.submit_button.bind(on_release=self.submit)
        card.add_widget(self.submit_button)
        root.add_widget(card)

        root.add_widget(Widget())
        root.add_widget(
            make_label(
                "邀请码由管理员发放 · 激活后无需重复输入",
                font_size=dp(9),
                color=MUTED,
                halign="center",
                height=dp(20),
            )
        )
        self.add_widget(root)

    def paste(self, *_):
        value = paste_text().strip()
        if value:
            self.invite_input.text = value
            self.status.text = ""
        else:
            self.status.text = "剪贴板里没有文字"

    def submit(self, *_):
        if self._busy:
            return
        code = self.invite_input.text.strip()
        if not code:
            self.status.text = "请填写邀请码"
            return
        self._busy = True
        self.submit_button.disabled = True
        self.status.text = "验证中……"

        def work():
            try:
                _activate_request(code)
                error = None
            except Exception as exc:
                error = str(exc)
            Clock.schedule_once(lambda _dt: self._done(code, error), 0)

        Thread(target=work, daemon=True).start()

    def _done(self, code, error):
        self._busy = False
        self.submit_button.disabled = False
        if error:
            self.status.text = "激活失败：" + error
            return
        save_activation(code)
        self.status.text = ""
        self.go_home()

    def go_home(self, *_):
        try:
            self.manager.current = "home"
        except Exception:
            traceback.print_exc()

# ============================================================
# 设置页账号模块
# ============================================================
def _find_content(settings):
    """找到设置页里可滚动的 content BoxLayout。"""
    root = None
    for child in settings.children:
        if isinstance(child, BoxLayout):
            root = child
            break
    if root is None:
        return None
    scroll = None
    for child in root.children:
        if isinstance(child, ScrollView):
            scroll = child
            break
    if scroll is None:
        return None
    for child in scroll.children:
        if isinstance(child, BoxLayout):
            return child
    return None


def _build_account_card(settings, refresh):
    """构建账号卡片（每次调用都重新建）。"""
    try:
        account = api_client.load_account(data_dir())
    except Exception:
        account = {"nickname": "", "username": "", "token": ""}
    logged = bool(account.get("token"))
    role = current_role() if logged else ""

    card = Card(
        orientation="vertical",
        padding=[dp(12), dp(8), dp(12), dp(8)],
        spacing=dp(3),
        size_hint_y=None,
        height=dp(136 if logged else 96),
        card_color=CARD,
    )

    if logged:
        name = account.get("nickname") or account.get("username") or "已登录"
        role_text = "管理员" if role == "admin" else "普通用户"
        card.add_widget(
            make_label(
                name + "　" + role_text,
                font_size=dp(13),
                bold=True,
                color=GREEN,
                height=dp(24),
            )
        )
        card.add_widget(
            make_label(
                "用户名：" + (account.get("username") or "-"),
                font_size=dp(9.5),
                color=MUTED,
                height=dp(18),
            )
        )
        row = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(38),
            spacing=dp(6),
        )
        if role == "admin":
            row.add_widget(
                make_button(
                    "邀请码管理",
                    height=dp(38),
                    font_size=dp(12),
                    background_color=(0.88, 0.72, 0.35, 1),
                    on_release=lambda *_: setattr(
                        settings.manager, "current", "invite"
                    ),
                )
            )
        row.add_widget(
            make_button(
                "退出登录",
                height=dp(38),
                font_size=dp(12),
                background_color=(0.72, 0.72, 0.70, 1),
                on_release=lambda *_: _do_logout(refresh),
            )
        )
        card.add_widget(row)
    else:
        card.add_widget(
            make_label(
                "未登录",
                font_size=dp(12.5),
                bold=True,
                color=TEXT,
                height=dp(22),
            )
        )
        card.add_widget(
            make_label(
                "登录后可同步时间局到云端；不登录也能正常使用。",
                font_size=dp(9.5),
                color=MUTED,
                height=dp(20),
            )
        )
        card.add_widget(
            make_button(
                "登录 / 注册",
                height=dp(38),
                font_size=dp(13),
                on_release=lambda *_: LoginPopup(on_success=refresh).open(),
            )
        )
    return card


def _do_logout(refresh):
    def work():
        try:
            api_client.logout(data_dir())
        except Exception:
            pass
        Clock.schedule_once(lambda _dt: refresh(), 0)

    Thread(target=work, daemon=True).start()


def refresh_account_section(settings):
    """刷新（或首次插入）设置页顶部的账号模块。"""
    try:
        content = _find_content(settings)
        if content is None:
            return
        old = getattr(settings, "_account_widgets", None) or []
        for widget in old:
            try:
                content.remove_widget(widget)
            except Exception:
                pass
        label = make_label(
            "账号",
            font_size=dp(13),
            bold=True,
            color=GREEN,
            height=dp(26),
        )
        card = _build_account_card(
            settings, lambda: refresh_account_section(settings)
        )
        content.add_widget(card, index=len(content.children))
        content.add_widget(label, index=len(content.children))
        settings._account_widgets = [label, card]
    except Exception:
        traceback.print_exc()


# ============================================================
# 管理员：邀请码管理页
# ============================================================
class InviteScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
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
                "‹ 返回",
                size_hint=(None, None),
                size=(dp(70), dp(33)),
                font_size=dp(12),
                background_color=(0.420, 0.450, 0.410, 1),
                on_release=self.go_back,
            )
        )
        top.add_widget(
            make_label(
                "邀请码管理",
                font_size=dp(19),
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
            height=dp(150),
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
                size=(dp(60), dp(38)),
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
                "普通用户注册时必须填这里的码",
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
        self.manager.current = "settings"

    def reload(self, *_):
        self.status.text = "读取中……"

        def work():
            try:
                rows = api_client.list_invites(data_dir())
                error = None
            except Exception as exc:
                rows = []
                error = str(exc)
            Clock.schedule_once(
                lambda _dt: self._render(rows, error), 0
            )

        Thread(target=work, daemon=True).start()

    def _render(self, rows, error=None):
        self.list_layout.clear_widgets()
        if error:
            self.status.text = "读取失败：" + error
            return
        if not rows:
            self.status.text = "还没有邀请码，点上面生成"
            return
        unused = len([r for r in rows if not r.get("used")])
        self.status.text = (
            "共 " + str(len(rows)) + " 个，未使用 " + str(unused) + " 个"
        )
        for item in rows:
            self.list_layout.add_widget(self._row(item))

    def copy_code(self, code):
        if copy_text(code):
            self.status.text = "已复制：" + code
        else:
            self.status.text = "复制失败，请截图后手动输入"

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
                "复制",
                height=dp(34),
                font_size=dp(10.5),
                background_color=(0.30, 0.52, 0.72, 1),
                on_release=lambda _btn, c=code: self.copy_code(c),
            )
        )
        actions.add_widget(
            make_button(
                "取消标记" if flagged else "标记",
                height=dp(34),
                font_size=dp(10.5),
                background_color=(
                    (0.86, 0.78, 0.50, 1) if flagged else CARD_SOFT
                ),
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
                lambda _dt: self._generated(created, error), 0
            )

        Thread(target=work, daemon=True).start()

    def _generated(self, created, error):
        if error:
            self.status.text = "生成失败：" + error
            return
        copied = copy_text("\n".join(created))
        self.status.text = (
            ("已生成并复制：" if copied else "已生成：") + "、".join(created)
        )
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
        popup_args = {
            "title": "修改备注",
            "content": content,
            "size_hint": (0.9, 0.34),
            "auto_dismiss": False,
        }
        if FONT_ARGS:
            popup_args["title_font"] = FONT_ARGS["font_name"]
        popup = Popup(**popup_args)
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
                "删除后立即失效。",
                font_size=dp(9.5),
                color=MUTED,
                height=dp(22),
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
        popup_args = {
            "title": "删除邀请码",
            "content": content,
            "size_hint": (0.9, 0.36),
            "auto_dismiss": False,
        }
        if FONT_ARGS:
            popup_args["title_font"] = FONT_ARGS["font_name"]
        popup = Popup(**popup_args)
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


# ============================================================
# 安装补丁
# ============================================================
def _find_manager(root):
    for child in root.children:
        if child.__class__.__name__ == "ScreenManager":
            return child
    for child in root.children:
        if hasattr(child, "screen_names"):
            return child
    return None


def install():
    if getattr(WuxingApp, "_account_patched", False):
        return

    original_build = WuxingApp.build
    original_settings_pre_enter = SettingsScreen.on_pre_enter
    original_home_open_settings = HomeScreen.open_settings

    def build_with_invite(self):
        root = original_build(self)
        try:
            manager = _find_manager(root)
            if manager is not None:
                if "invite" not in manager.screen_names:
                    manager.add_widget(InviteScreen(name="invite"))
                if "activate" not in manager.screen_names:
                    manager.add_widget(ActivationScreen(name="activate"))
                activated = False
                try:
                    activated = is_activated(self.user_data_dir)
                except Exception:
                    activated = is_activated(data_dir())
                if not activated:
                    manager.current = "activate"
        except Exception:
            traceback.print_exc()
        return root

    def settings_pre_enter(self, *args):
        try:
            original_settings_pre_enter(self, *args)
        except Exception:
            traceback.print_exc()
        try:
            refresh_account_section(self)
        except Exception:
            traceback.print_exc()

    def home_open_settings(self, *_):
        try:
            original_home_open_settings(self, *_)
        except Exception:
            traceback.print_exc()
        try:
            target = self.manager.get_screen("settings")
            refresh_account_section(target)
        except Exception:
            traceback.print_exc()

    WuxingApp.build = build_with_invite
    SettingsScreen.on_pre_enter = settings_pre_enter
    HomeScreen.open_settings = home_open_settings
    WuxingApp._account_patched = True
