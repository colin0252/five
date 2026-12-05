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
