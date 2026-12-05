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
from datetime import datetime, timedelta, timezone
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
from .rules import (
    GAN,
    ZHI,
    ganzhi,
    month_gan,
    pair_index,
    ten_god,
)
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
    elem_color,
    make_button,
    make_circle_button,
    make_input,
    make_label,
    safe_zone,
)
from .ui import DetailScreen, HomeScreen, SettingsScreen, WuxingApp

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
