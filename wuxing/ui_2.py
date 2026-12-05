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
