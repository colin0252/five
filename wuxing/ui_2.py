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
from kivy.graphics import Color, InstructionGroup, Line, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

from . import add_page
from . import api_client
from . import home_page
from . import lunar_bazi
from . import profile_page
from . import ui as ui_mod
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
from .ui import DetailScreen, HomeScreen, MoreScreen, SettingsScreen, WuxingApp
from .ui import elem_color, safe_zone

ACTIVATION_FILE = "activation.json"


# ============================================================
# 液态玻璃主题（白色底 + 半透明玻璃卡片 + 高光边 + 柔和投影）
# ============================================================
GLASS_BG = (1.0, 1.0, 1.0, 1.0)
# 玻璃主体：浅冷白，半透明（低透明度才能透出下面背景的光斑）
GLASS_FILL = (0.955, 0.975, 1.0, 0.52)
GLASS_FILL_SOFT = (0.930, 0.958, 0.995, 0.60)
GLASS_LINE = (0.780, 0.850, 0.960, 0.55)


def _radius(value):
    try:
        value = float(value)
    except Exception:
        return 0.0
    return max(0.0, value)


# ============================================================
# 背景层：纯白 + 冷色光斑（折射需要有东西可折射）
# ============================================================
def install_glass_background():
    from kivy.core.window import Window
    from kivy.graphics import Color, Ellipse

    if getattr(ui_mod, "_glass_bg_installed", False):
        return
    ui_mod._glass_bg_installed = True
    Window.clearcolor = GLASS_BG

    # (相对x, 相对y, 相对宽, 相对高, RGB)
    specs = (
        (-0.30, 0.50, 1.20, 1.00, (0.58, 0.78, 1.00)),
        (0.50, 0.64, 1.10, 0.95, (0.70, 0.68, 1.00)),
        (0.00, -0.14, 1.35, 0.90, (0.56, 0.90, 0.98)),
        (0.76, 0.16, 0.95, 0.90, (1.00, 0.78, 0.93)),
        (0.20, 0.36, 0.80, 0.70, (0.72, 0.95, 0.90)),
    )
    blobs = []
    for rx, ry, rw, rh, rgb in specs:
        layers = []
        # 三层同色椭圆，由外到内透明度递增，模拟羽化
        for scale, alpha in ((1.12, 0.035), (0.96, 0.045), (0.80, 0.055)):
            Window.canvas.before.add(Color(rgb[0], rgb[1], rgb[2], alpha))
            ellipse = Ellipse()
            Window.canvas.before.add(ellipse)
            layers.append((scale, ellipse))
        blobs.append((rx, ry, rw, rh, layers))

    def sync(*_):
        try:
            width, height = Window.size
            for rx, ry, rw, rh, layers in blobs:
                cx = (rx + rw / 2.0) * width
                cy = (ry + rh / 2.0) * height
                for scale, ellipse in layers:
                    w = rw * width * scale
                    h = rh * height * scale
                    ellipse.pos = (cx - w / 2.0, cy - h / 2.0)
                    ellipse.size = (w, h)
        except Exception:
            pass

    sync()
    Window.bind(size=sync)


# ============================================================
# 弹窗：默认是深色图，换成白色圆角玻璃板
# ============================================================
def install_glass_popup():
    from kivy.core.window import Window
    from kivy.graphics import Color, RoundedRectangle
    from kivy.metrics import dp as _dp
    from kivy.uix.popup import Popup

    if getattr(Popup, "_glass_patched", False):
        return
    original_init = Popup.__init__

    def glass_init(self, **kwargs):
        kwargs.setdefault("background_color", (0, 0, 0, 0))
        kwargs.setdefault("separator_color", (0.86, 0.91, 0.97, 1))
        original_init(self, **kwargs)
        with self.canvas.before:
            Color(1.0, 1.0, 1.0, 0.965)
            rect = RoundedRectangle(radius=[_dp(22)])
        self._glass_popup_rect = rect

        def sync(*_):
            try:
                rect.pos = self.pos
                rect.size = self.size
            except Exception:
                pass

        self.bind(pos=sync, size=sync)
        sync()

    Popup.__init__ = glass_init
    Popup._glass_patched = True


# ============================================================
# 玻璃卡片
# ============================================================
class LiquidCard(BoxLayout):
    """液态玻璃卡片。

    分层（由下到上）：
      1. 三层柔和投影（悬浮感）
      2. 外缘折射光晕（背景被弯折堆积的淡蓝）
      3. 玻璃主体（低透明度浅冷白）
      4. 顶部亮带（上薄下厚的体积感）
      5. 底部冰蓝沉积
      6. 厚度内缘（深蓝灰内圈，边缘更暗更厚）
      7. 内侧白色高光（偏上）
      8. 外缘 1px 亮边
      9. 曲面高光（左上斜向长条 + 小亮点）
     10. 少量气泡
    """

    def __init__(self, card_color=None, radius=16, **kwargs):
        super().__init__(**kwargs)
        base = GLASS_FILL if card_color is None else card_color
        try:
            self._base_color = tuple(float(v) for v in base)
        except Exception:
            self._base_color = GLASS_FILL
        if len(self._base_color) < 4:
            self._base_color = self._base_color + (1.0,)
        self._glass_radius = _radius(dp(radius))
        self._decor = not (self._base_color[3] <= 0.02)
        # 小尺寸（圆形图标按钮等）不画重装饰，省性能也更干净
        self._mini = False
        size = kwargs.get("size")
        if size:
            try:
                if max(float(size[0]), float(size[1])) <= dp(64):
                    self._mini = True
            except Exception:
                pass
        self._shadow = []
        self._bubbles = []
        if self._decor:
            self._build_glass()
        self.bind(pos=self._sync_glass, size=self._sync_glass)
        self._sync_glass()

    # --------------------------------------------------------
    def _build_glass(self):
        from kivy.graphics import Color, Ellipse, Line, RoundedRectangle

        canvas = self.canvas.before
        r = self._glass_radius

        if self._mini:
            # 小控件：只保留玻璃本体 + 亮边 + 一点高光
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

        # 1) 投影
        for pad, alpha in (
            (dp(13), 0.018),
            (dp(9), 0.026),
            (dp(5), 0.034),
            (dp(2), 0.040),
        ):
            canvas.add(Color(0.40, 0.50, 0.70, alpha))
            rect = RoundedRectangle(radius=[r + pad])
            canvas.add(rect)
            self._shadow.append((pad, rect))

        # 2) 外缘折射光晕
        canvas.add(Color(0.58, 0.76, 1.0, 0.20))
        self._halo = RoundedRectangle(radius=[r + dp(1.8)])
        canvas.add(self._halo)

        # 3) 主体
        canvas.add(Color(*self._base_color))
        self._body = RoundedRectangle(radius=[r])
        canvas.add(self._body)

        # 4) 顶部亮带
        canvas.add(Color(1.0, 1.0, 1.0, 0.36))
        self._top = RoundedRectangle(radius=[r, r, dp(2), dp(2)])
        canvas.add(self._top)

        # 5) 底部冰蓝沉积
        canvas.add(Color(0.68, 0.83, 1.0, 0.14))
        self._bottom = RoundedRectangle(radius=[dp(2), dp(2), r, r])
        canvas.add(self._bottom)

        # 6) 厚度内缘
        canvas.add(Color(0.46, 0.62, 0.90, 0.26))
        self._inner_edge = Line(width=dp(2.4), joint="round")
        canvas.add(self._inner_edge)

        # 7) 内侧白色高光
        canvas.add(Color(1.0, 1.0, 1.0, 0.62))
        self._inner_light = Line(width=dp(1.1), joint="round")
        canvas.add(self._inner_light)

        # 8) 外缘亮边
        canvas.add(Color(1.0, 1.0, 1.0, 0.92))
        self._border = Line(width=dp(1.1), joint="round")
        canvas.add(self._border)

        # 9) 曲面高光
        canvas.add(Color(1.0, 1.0, 1.0, 0.40))
        self._sheen_a = RoundedRectangle(radius=[dp(14), dp(14), dp(6), dp(6)])
        canvas.add(self._sheen_a)
        canvas.add(Color(1.0, 1.0, 1.0, 0.62))
        self._sheen_b = RoundedRectangle(radius=[dp(8)])
        canvas.add(self._sheen_b)

        # 10) 气泡（克制：两个）
        for bx, by, size, alpha in (
            (0.84, 0.24, 5.2, 0.30),
            (0.91, 0.58, 3.0, 0.22),
        ):
            canvas.add(Color(1.0, 1.0, 1.0, alpha))
            bubble = Ellipse()
            canvas.add(bubble)
            canvas.add(Color(0.82, 0.91, 1.0, alpha * 0.75))
            bubble_dot = Ellipse()
            canvas.add(bubble_dot)
            self._bubbles.append((bx, by, size, bubble, bubble_dot))

    # --------------------------------------------------------
    def _sync_glass(self, *_):
        if not self._decor:
            return
        try:
            from kivy.graphics import Line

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
                    _radius(r - dp(2.0)),
                )
                self._border.rounded_rectangle = (
                    x + dp(0.6),
                    y + dp(0.6),
                    max(0, w - dp(1.2)),
                    max(0, h - dp(1.2)),
                    r,
                )
                return

            for pad, rect in self._shadow:
                rect.pos = (x - pad, y - pad)
                rect.size = (w + pad * 2, h + pad * 2)

            self._halo.pos = (x - dp(1.8), y - dp(1.8))
            self._halo.size = (w + dp(3.6), h + dp(3.6))

            self._body.pos = (x, y)
            self._body.size = (w, h)

            top_h = max(dp(6), h * 0.50)
            self._top.pos = (x + dp(0.8), y + h - top_h - dp(0.8))
            self._top.size = (max(0, w - dp(1.6)), top_h)

            bottom_h = max(dp(4), h * 0.28)
            self._bottom.pos = (x + dp(0.8), y + dp(0.8))
            self._bottom.size = (max(0, w - dp(1.6)), bottom_h)

            self._inner_edge.rounded_rectangle = (
                x + dp(1.7),
                y + dp(1.7),
                max(0, w - dp(3.4)),
                max(0, h - dp(3.4)),
                _radius(r - dp(1.7)),
            )
            self._inner_light.rounded_rectangle = (
                x + dp(2.9),
                y + dp(2.9),
                max(0, w - dp(5.8)),
                max(0, h - dp(5.8)),
                _radius(r - dp(2.9)),
            )
            self._border.rounded_rectangle = (
                x + dp(0.6),
                y + dp(0.6),
                max(0, w - dp(1.2)),
                max(0, h - dp(1.2)),
                r,
            )

            sheen_w = max(dp(24), w * 0.46)
            sheen_h = max(dp(8), h * 0.26)
            self._sheen_a.pos = (x + dp(7), y + h - sheen_h - dp(6))
            self._sheen_a.size = (sheen_w, sheen_h)
            self._sheen_b.pos = (x + dp(9), y + h - sheen_h * 0.52 - dp(6))
            self._sheen_b.size = (
                max(dp(12), sheen_w * 0.42),
                max(dp(2.5), sheen_h * 0.18),
            )

            for bx, by, size, bubble, dot in self._bubbles:
                bw = dp(size)
                bubble.pos = (x + w * bx, y + h * by)
                bubble.size = (bw, bw)
                dot.pos = (x + w * bx + bw * 0.22, y + h * by + bw * 0.48)
                dot.size = (bw * 0.34, bw * 0.34)
        except Exception:
            pass


# ============================================================
# 安装
# ============================================================
def install_glass_theme():
    """白色底 + 液态玻璃。必须在 WuxingApp.build 之前调用。"""
    global CARD, CARD_SOFT, Card

    if getattr(ui_mod, "_glass_installed", False):
        return

    ui_mod.BG = GLASS_BG
    ui_mod.CARD = GLASS_FILL
    ui_mod.CARD_SOFT = GLASS_FILL_SOFT
    ui_mod.LINE = GLASS_LINE

    install_glass_background()
    install_glass_popup()

    ui_mod.Card = LiquidCard
    try:
        from . import ui_1 as ui1_mod

        ui1_mod.Card = LiquidCard
    except Exception:
        pass

    CARD = GLASS_FILL
    CARD_SOFT = GLASS_FILL_SOFT
    Card = LiquidCard
    ui_mod._glass_installed = True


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
# 时间局详情页（总览 / 详细，参考盘叔 App 排布）
# ============================================================
ZODIAC = "鼠牛虎兔龙蛇马羊猴鸡狗猪"

TEN_GOD_SHORT = {
    "比肩": "比",
    "劫财": "劫",
    "食神": "食",
    "伤官": "伤",
    "偏财": "才",
    "正财": "财",
    "七杀": "杀",
    "正官": "官",
    "偏印": "枭",
    "正印": "印",
}

CHANG_SHENG_ORDER = [
    "长生", "沐浴", "冠带", "临官", "帝旺",
    "衰", "病", "死", "墓", "绝", "胎", "养",
]
# 各天干长生所在地支；阳干顺行、阴干逆行
CHANG_SHENG_START = {
    "甲": "亥", "乙": "午", "丙": "寅", "丁": "酉", "戊": "寅",
    "己": "酉", "庚": "巳", "辛": "子", "壬": "申", "癸": "卯",
}
YANG_GAN = set("甲丙戊庚壬")

HE_JI = [
    ("甲", "己", "土"),
    ("乙", "庚", "金"),
    ("丙", "辛", "水"),
    ("丁", "壬", "木"),
    ("戊", "癸", "火"),
]


def _year_gz(year):
    """按年份取干支（立春后口径，用于流年）。"""
    index = (int(year) - 4) % 60
    return GAN[index % 10] + ZHI[index % 12]


def _xun_kong(gz):
    """取干支所在旬的空亡两支。"""
    try:
        index = pair_index(gz)
    except Exception:
        return ""
    origin = (index - index % 10) % 12
    return ZHI[(origin + 10) % 12] + ZHI[(origin + 11) % 12]


def _chang_sheng(day_gan, branch):
    """日干在某地支的十二长生状态。"""
    start = CHANG_SHENG_START.get(day_gan)
    if start is None or branch not in ZHI:
        return ""
    offset = (ZHI.index(branch) - ZHI.index(start)) % 12
    if day_gan not in YANG_GAN:
        offset = (-offset) % 12
    return CHANG_SHENG_ORDER[offset]


def _gan_ten_god(day_gan, gan):
    return TEN_GOD_SHORT.get(ten_god(day_gan, gan), "")


def _zhi_ten_god(day_gan, branch):
    """地支按藏干本气取十神简称。"""
    from .rules import HIDDEN

    hidden = HIDDEN.get(branch) or []
    if not hidden:
        return ""
    return TEN_GOD_SHORT.get(ten_god(day_gan, hidden[0]), "")


def _zhi_gods(day_gan, branch):
    """地支按藏干依次列出十神简称（本气在前）。"""
    from .rules import HIDDEN

    hidden = HIDDEN.get(branch) or []
    result = []
    for gan in hidden[:3]:
        short = TEN_GOD_SHORT.get(ten_god(day_gan, gan), "")
        if short:
            result.append(short)
    return "".join(result)


def _dayun_direction(chart):
    yang_year = GAN.index(chart.year.gan) % 2 == 0
    male = chart.sex == "男"
    return 1 if ((yang_year and male) or ((not yang_year) and (not male))) else -1


def _current_dayun(chart, first_xu=None):
    """返回（当前大运干支, 起运虚岁, 当前大运序号）。"""
    import math

    if first_xu is None:
        try:
            start_age = float(chart.dayun[0].get("起运岁", 0) or 0)
        except Exception:
            start_age = 0.0
        first_xu = int(math.ceil(start_age)) + 1
    now_year = datetime.now().year
    index = now_year - chart.birth.year - (first_xu - 1)
    index = index // 10 if index >= 0 else -1
    if index < 0:
        return _xiaoyun(chart)[0], first_xu, -1
    item = chart.dayun[index] if index < len(chart.dayun) else {}
    return str(item.get("干支", "")), first_xu, index


def _age_now(chart):
    now = datetime.now()
    age = now.year - chart.birth.year
    if (now.month, now.day) < (chart.birth.month, chart.birth.day):
        age -= 1
    return age + 1  # 虚岁


def _xiaoyun(chart, count=10):
    direction = _dayun_direction(chart)
    first = pair_index(chart.hour.ganzhi) + direction
    return [ganzhi(first + direction * n) for n in range(count)]


def _start_datetime(detail_screen, chart):
    """精确起运时间（按三日折一岁）。"""
    native = getattr(chart, "qiyun_start", None)
    if native is not None:
        return native
    try:
        home = detail_screen.manager.get_screen("home")
        item = home.saved_charts.get(detail_screen._current_key, {}) or {}
        tz_name = item.get("timezone") or home.timezone_name
        zone = safe_zone(tz_name)
        if zone is None:
            return None
        aware = chart.birth.replace(tzinfo=zone)
        direction = _dayun_direction(chart)
        term = _nearest_solar_term(aware.astimezone(timezone.utc), direction)
        if term is None:
            return None
        days = abs((term - aware.astimezone(timezone.utc)).total_seconds()) / 86400.0
        return aware + timedelta(days=days / 3.0 * 365.2425)
    except Exception:
        return None


def _qiyun_xu(detail, chart):
    """起运虚岁：优先用排盘引擎给的值，否则自己算。"""
    age = getattr(chart, "qiyun_age", 0) or 0
    start = getattr(chart, "qiyun_start", None)
    if age:
        return int(age), start
    start_dt = _start_datetime(detail, chart)
    if start_dt is None:
        try:
            age = float(chart.dayun[0].get("起运岁", 0) or 0)
        except Exception:
            age = 0.0
        return int(age) + 1, None
    return start_dt.year - chart.birth.year + 1, start_dt


def _he_hua_hint(chart):
    """四柱天干五合提示。"""
    gans = [chart.year.gan, chart.month.gan, chart.day.gan, chart.hour.gan]
    found = []
    for index in range(len(gans)):
        for other in range(index + 1, len(gans)):
            first, second = gans[index], gans[other]
            for a, b, element in HE_JI:
                if {first, second} == {a, b}:
                    text = first + second + "可合" + element
                    if text not in found:
                        found.append(text)
    return "、".join(found)


def _cell(text, height, font_size=11, color=TEXT, bold=False, width=None):
    kwargs = {
        "text": text,
        "font_size": dp(font_size),
        "color": color,
        "halign": "center",
        "height": dp(height),
    }
    if bold:
        kwargs["bold"] = True
    if width is not None:
        kwargs["size_hint_x"] = None
        kwargs["width"] = dp(width)
    return make_label(**kwargs)


def _row_label(text, height=24, font_size=10):
    return make_label(
        text,
        font_size=dp(font_size),
        color=MUTED,
        height=dp(height),
        halign="center",
        size_hint_x=None,
        width=dp(44),
    )


def _pillar_chars(pillar):
    return pillar.gan, pillar.zhi


def _build_info_card(detail, chart):
    home = detail.manager.get_screen("home")
    item = home.saved_charts.get(detail._current_key, {}) or {}
    name = str(item.get("name") or "未命名")
    gender = chart.sex if chart.sex in ("男", "女") else "男"
    title = ("乾造" if gender == "男" else "坤造") + " " + name
    zodiac = ZODIAC[ZHI.index(chart.year.zhi)]

    lunar_text = ""
    try:
        from .lunar import solar_to_lunar_dict

        info = solar_to_lunar_dict(chart.birth)
        from .lunar import MONTH_NAMES, DAY_NAMES

        month_name = MONTH_NAMES[(info["month"] - 1) % 12]
        day_name = DAY_NAMES[(info["day"] - 1) % 30]
        lunar_text = "农历：农历%s年%s%s %s时" % (
            info.get("year_ganzhi", ""),
            ("闰" if info.get("leap") else "") + month_name,
            day_name,
            chart.hour.zhi,
        )
    except Exception:
        lunar_text = "农历：—"

    card = Card(
        orientation="horizontal",
        padding=[dp(12), dp(8), dp(12), dp(8)],
        spacing=dp(10),
        size_hint_y=None,
        height=dp(78),
        card_color=CARD,
    )
    icon = make_circle_button(
        "男" if gender == "男" else "女",
        diameter=42,
        bg=(0.86, 0.91, 0.98, 1) if gender == "男" else (0.98, 0.88, 0.91, 1),
        fg=(0.20, 0.48, 0.78, 1) if gender == "男" else (0.80, 0.36, 0.52, 1),
    )
    card.add_widget(icon)
    texts = BoxLayout(orientation="vertical", spacing=dp(1))
    texts.add_widget(
        make_label(
            title + " " + zodiac + "属",
            font_size=dp(15),
            bold=True,
            color=TEXT,
            height=dp(28),
        )
    )
    texts.add_widget(
        make_label(
            lunar_text,
            font_size=dp(10),
            color=MUTED,
            height=dp(22),
        )
    )
    card.add_widget(texts)
    return card


def _build_tab_row(detail, active):
    row = BoxLayout(
        orientation="horizontal",
        size_hint_y=None,
        height=dp(44),
        spacing=dp(0),
    )
    for key, text in (("overview", "命盘"), ("detail", "细盘")):
        row.add_widget(
            make_button(
                text,
                height=dp(44),
                font_size=dp(15),
                background_color=GREEN if key == active else CARD_SOFT,
                color=(1, 1, 1, 1) if key == active else MUTED,
                on_release=lambda _btn, k=key: detail.switch_detail_tab(k),
            )
        )
    return row


def _build_head_table(detail, chart):
    card = Card(
        orientation="vertical",
        padding=[dp(4), dp(4), dp(4), dp(4)],
        spacing=dp(1),
        size_hint_y=None,
        height=dp(104),
        card_color=CARD,
    )
    grid = GridLayout(cols=2, spacing=dp(0), size_hint_y=None, height=dp(34))
    grid.add_widget(_cell("日期", 34, 10, MUTED))
    inner = GridLayout(cols=6, spacing=dp(0))
    for text in ("流年", "大运", "年柱", "月柱", "日柱", "时柱"):
        inner.add_widget(_cell(text, 34, 10, MUTED))
    grid.add_widget(inner)
    card.add_widget(grid)

    first_xu, _start_dt = _qiyun_xu(detail, chart)
    dayun_gz, _old_xu, dayun_index = _current_dayun(chart, first_xu)
    dayun_age = first_xu + max(dayun_index, 0) * 10
    dayun_year = chart.birth.year + dayun_age - 1
    rows = [
        ("岁", [_age_now(chart), dayun_age]),
        ("年", [datetime.now().year, dayun_year]),
        ("", [chart.birth.year, chart.birth.month, chart.birth.day,
              "%02d:%02d" % (chart.birth.hour, chart.birth.minute)]),
    ]
    for label, values in rows:
        row = GridLayout(cols=2, spacing=dp(0), size_hint_y=None, height=dp(22))
        row.add_widget(_cell(label, 22, 9.5, MUTED))
        inner = GridLayout(cols=6, spacing=dp(0))
        if label == "":
            inner.add_widget(_cell("", 22, 9.5, MUTED))
            inner.add_widget(_cell("", 22, 9.5, MUTED))
            inner.add_widget(_cell(str(values[0]), 22, 10.5, TEXT))
            inner.add_widget(_cell("%02d" % values[1], 22, 10.5, TEXT))
            inner.add_widget(_cell("%02d" % values[2], 22, 10.5, TEXT))
            inner.add_widget(_cell(values[3], 22, 10.5, TEXT))
        else:
            inner.add_widget(_cell(str(values[0]), 22, 10.5, TEXT))
            inner.add_widget(_cell(str(values[1]), 22, 10.5, TEXT))
            for _ in range(4):
                inner.add_widget(_cell("", 22, 10.5, TEXT))
        row.add_widget(inner)
        card.add_widget(row)
    return card


def _build_ganzhi_table(chart):
    card = Card(
        orientation="vertical",
        padding=[dp(4), dp(5), dp(4), dp(5)],
        spacing=dp(3),
        size_hint_y=None,
        height=dp(132),
        card_color=CARD,
    )
    dayun_gz, _first_xu, _index = _current_dayun(chart)
    columns = [
        _year_gz(chart.birth.year),
        dayun_gz,
        chart.year.ganzhi,
        chart.month.ganzhi,
        chart.day.ganzhi,
        chart.hour.ganzhi,
    ]
    day_gan = chart.day.gan
    for row_name, index in (("天干", 0), ("地支", 1)):
        row = GridLayout(cols=7, spacing=dp(0), size_hint_y=None, height=dp(58))
        row.add_widget(_row_label(row_name, 58, 10))
        for gz in columns:
            char = gz[index]
            cell = BoxLayout(orientation="vertical", spacing=dp(0))
            cell.add_widget(
                _cell(char, 34, 21, elem_color(char), bold=True)
            )
            if index == 0:
                if char == day_gan:
                    god = "元男" if chart.sex == "男" else "元女"
                else:
                    god = _gan_ten_god(day_gan, char)
                cell.add_widget(_cell(god, 16, 8.5, MUTED))
            else:
                cell.add_widget(_cell(_zhi_gods(day_gan, char), 16, 8, MUTED))
            row.add_widget(cell)
        card.add_widget(row)
    return card


def _build_liuyue_table(chart):
    card = Card(
        orientation="vertical",
        padding=[dp(4), dp(4), dp(4), dp(4)],
        spacing=dp(1),
        size_hint_y=None,
        height=dp(74),
        card_color=CARD,
    )
    year_gan = _year_gz(chart.birth.year)[0]
    branches = ZHI[2:] + ZHI[:2]  # 寅..丑
    for row_index, title in ((0, "流月干"), (1, "流月支")):
        row = GridLayout(cols=13, spacing=dp(0), size_hint_y=None, height=dp(32))
        row.add_widget(_row_label(title, 32, 8.5))
        for branch in branches:
            if row_index == 0:
                char = month_gan(year_gan, branch)
                row.add_widget(_cell(char, 32, 10, elem_color(char)))
            else:
                row.add_widget(_cell(branch, 32, 10, elem_color(branch)))
        card.add_widget(row)
    return card


def _build_changsheng_table(chart):
    card = Card(
        orientation="vertical",
        padding=[dp(8), dp(6), dp(8), dp(6)],
        spacing=dp(2),
        size_hint_y=None,
        height=dp(86),
        card_color=CARD,
    )
    xiaoyun = _xiaoyun(chart)[0]
    gzs = [
        _year_gz(chart.birth.year),
        xiaoyun,
        chart.year.ganzhi,
        chart.month.ganzhi,
        chart.day.ganzhi,
        chart.hour.ganzhi,
    ]
    day_gan = chart.day.gan
    for title, mode in (("长生宫", "cs"), ("空亡", "xk")):
        row = GridLayout(cols=7, spacing=dp(1), size_hint_y=None, height=dp(34))
        row.add_widget(_row_label(title, 34, 10))
        for gz in gzs:
            if mode == "cs":
                text = _chang_sheng(day_gan, gz[1])
            else:
                text = _xun_kong(gz)
            row.add_widget(_cell(text, 34, 10.5, TEXT))
        card.add_widget(row)
    return card


def _build_extra_card(chart):
    """补充 lunar 口径的字段：胎元、胎息、命宫、身宫、纳音、旬空、五行。"""
    lines = []
    try:
        lines.append(
            "胎元 " + str(getattr(chart, "fetal", "-")) + "（" + str(getattr(chart, "tai_yuan_na_yin", "") or "-") + "）"
            "　胎息 " + str(getattr(chart, "tai_xi", "") or "-") + "（" + str(getattr(chart, "tai_xi_na_yin", "") or "-") + "）"
        )
        lines.append(
            "命宫 " + str(getattr(chart, "life_palace", "-")) + "（" + str(getattr(chart, "ming_gong_na_yin", "") or "-") + "）"
            "　身宫 " + str(getattr(chart, "shen_gong", "") or "-") + "（" + str(getattr(chart, "shen_gong_na_yin", "") or "-") + "）"
        )
        nayin = "　".join(
            p.name.replace("柱", "") + " " + str(getattr(p, "na_yin", "") or "-")
            for p in (chart.year, chart.month, chart.day, chart.hour)
        )
        lines.append("纳音：" + nayin)
        xunkong = "　".join(
            p.name.replace("柱", "") + " " + str(getattr(p, "xun_kong", "") or "-")
            for p in (chart.year, chart.month, chart.day, chart.hour)
        )
        lines.append("旬空：" + xunkong)
        wuxing = "　".join(
            element + str(chart.wuxing.get(element, 0))
            for element in ("木", "火", "土", "金", "水")
        )
        lines.append("五行：" + wuxing)
    except Exception:
        pass

    height = dp(26) + dp(22) * max(1, len(lines))
    card = Card(
        orientation="vertical",
        padding=[dp(10), dp(6), dp(10), dp(6)],
        spacing=dp(1),
        size_hint_y=None,
        height=height,
        card_color=CARD,
    )
    card.add_widget(
        make_label(
            "命盘补充",
            font_size=dp(10.5),
            bold=True,
            color=GREEN,
            height=dp(22),
        )
    )
    for text in lines:
        card.add_widget(
            make_label(text, font_size=dp(9.5), color=TEXT, height=dp(22))
        )
    return card


def _build_dayun_table(detail, chart):
    card = Card(
        orientation="vertical",
        padding=[dp(6), dp(6), dp(6), dp(6)],
        spacing=dp(1),
        size_hint_y=None,
        height=dp(132),
        card_color=CARD,
    )
    first_xu, _start_dt = _qiyun_xu(detail, chart)
    birth_year = chart.birth.year
    xiaoyun = _xiaoyun(chart)[0]
    dayun_items = chart.dayun[:8]

    # 当前所处大运序号
    try:
        now_year = datetime.now().year
        current_index = -1
        for index, item in enumerate(dayun_items):
            if now_year >= birth_year + (first_xu - 1) + index * 10:
                current_index = index
    except Exception:
        current_index = -1

    cols = 2 + len(dayun_items)
    ages = ["", "1-%d" % (first_xu - 1)]
    for index in range(len(dayun_items)):
        ages.append(str(first_xu + index * 10) + "岁")
    years = ["", ""]
    for index in range(len(dayun_items)):
        years.append(str(birth_year + (first_xu - 1) + index * 10))

    for row_values, height, font_size, color in (
        (ages, 18, 8, MUTED),
        (years, 18, 8, MUTED),
    ):
        grid = GridLayout(cols=cols, spacing=dp(0), size_hint_y=None, height=dp(height))
        for text in row_values:
            grid.add_widget(_cell(text, height, font_size, color))
        card.add_widget(grid)

    grid = GridLayout(cols=cols, spacing=dp(2), size_hint_y=None, height=dp(66))
    grid.add_widget(_row_label("大运", 66, 10))
    grid.add_widget(_dayun_cell(xiaoyun, current_index < 0))
    for index, item in enumerate(dayun_items):
        grid.add_widget(_dayun_cell(str(item.get("干支", "")), index == current_index))
    card.add_widget(grid)
    return card


def _dayun_cell(gz, highlight):
    cell = Card(
        orientation="vertical",
        padding=[dp(1), dp(2), dp(1), dp(2)],
        spacing=dp(0),
        card_color=CARD_SOFT if highlight else (0, 0, 0, 0),
        radius=9,
    )
    gan = gz[0] if len(gz) > 0 else ""
    zhi = gz[1] if len(gz) > 1 else ""
    cell.add_widget(_cell(gan, 28, 13, elem_color(gan) if gan else TEXT, bold=True))
    cell.add_widget(_cell(zhi, 28, 13, elem_color(zhi) if zhi else TEXT, bold=True))
    return cell


def _build_liunian_table(detail, chart):
    card = Card(
        orientation="vertical",
        padding=[dp(4), dp(4), dp(4), dp(4)],
        spacing=dp(2),
        size_hint_y=None,
        height=dp(84),
        card_color=CARD,
    )
    first_xu, _start_dt = _qiyun_xu(detail, chart)
    _gz, _old_xu, dayun_index = _current_dayun(chart, first_xu)
    start = chart.birth.year + first_xu - 1 + max(dayun_index, 0) * 10
    now_year = datetime.now().year
    years = [start + i for i in range(10)]
    label_row = GridLayout(cols=7, spacing=dp(0), size_hint_y=None, height=dp(20))
    label_row.add_widget(_cell("流年", 20, 9, MUTED))
    for _ in range(6):
        label_row.add_widget(_cell("", 20, 8, MUTED))
    card.add_widget(label_row)
    grid = GridLayout(cols=10, spacing=dp(0), size_hint_y=None, height=dp(26))
    for year in years:
        grid.add_widget(_cell(str(year), 26, 8, MUTED))
    card.add_widget(grid)
    grid2 = GridLayout(cols=10, spacing=dp(0), size_hint_y=None, height=dp(24))
    for year in years:
        gz = _year_gz(year)
        grid2.add_widget(
            _cell(
                gz,
                24,
                12,
                elem_color(gz[0]),
                bold=(year == now_year),
            )
        )
    card.add_widget(grid2)
    return card


def _build_start_card(detail, chart):
    start_dt = getattr(chart, "qiyun_start", None)
    if start_dt is None:
        start_dt = _start_datetime(detail, chart)
    if start_dt is None:
        text = "起运时间：—"
    else:
        text = "起运时间：" + str(start_dt.year) + "年" + str(start_dt.month) + "月"
    card = Card(
        orientation="vertical",
        padding=[dp(12), dp(8), dp(12), dp(8)],
        spacing=dp(0),
        size_hint_y=None,
        height=dp(48),
        card_color=CARD,
    )
    card.add_widget(make_label(text, font_size=dp(11.5), color=TEXT, height=dp(28)))
    return card


SIX_HE = {
    "子丑": "土", "寅亥": "木", "卯戌": "火",
    "辰酉": "金", "巳申": "水", "午未": "土",
}
SAN_HE = {
    "申子辰": "水", "亥卯未": "木", "寅午戌": "火", "巳酉丑": "金",
}
SAN_HUI = {
    "寅卯辰": "木", "巳午未": "火", "申酉戌": "金", "亥子丑": "水",
}
SIX_CHONG = ["子午", "丑未", "寅申", "卯酉", "辰戌", "巳亥"]
SIX_HAI = ["子未", "丑午", "寅巳", "卯辰", "申亥", "酉戌"]
SIX_PO = ["子酉", "丑辰", "寅亥", "卯午", "巳申", "未戌"]
AN_HE = ["子巳", "午亥", "卯申", "寅丑"]
ZI_XING = ["辰辰", "午午", "酉酉", "亥亥"]


def _zhi_hints(chart):
    """四柱地支的合、冲、害、破、刑提示。"""
    zhis = [chart.year.zhi, chart.month.zhi, chart.day.zhi, chart.hour.zhi]
    found = []
    pairs = []
    for i in range(len(zhis)):
        for j in range(i + 1, len(zhis)):
            pairs.append((zhis[i], zhis[j]))

    for first, second in pairs:
        pair = "".join(sorted([first, second], key=ZHI.index))
        # 六合
        for key, element in SIX_HE.items():
            if set(key) == set(pair):
                _add(found, first + second + "可合" + element + "局")
        # 三合（四柱中三字齐全）
        for key, element in SAN_HE.items():
            if all(ch in zhis for ch in key):
                _add(found, key[0] + key[1] + key[2] + "可合" + element + "局")
        # 三会
        for key, element in SAN_HUI.items():
            if all(ch in zhis for ch in key):
                _add(found, key[0] + key[1] + key[2] + "可会" + element + "局")
        # 半合
        for key, element in SAN_HE.items():
            if pair in (key[0] + key[1], key[1] + key[2]):
                _add(found, first + second + "可半合" + element + "局")
        if pair in SIX_CHONG or pair[::-1] in SIX_CHONG:
            _add(found, first + second + "可相冲")
        if pair in SIX_HAI or pair[::-1] in SIX_HAI:
            _add(found, first + second + "可相害")
        if pair in SIX_PO or pair[::-1] in SIX_PO:
            _add(found, first + second + "可相破")
        if pair in AN_HE or pair[::-1] in AN_HE:
            _add(found, first + second + "可暗合")
        # 相刑
        if pair in ("子卯", "卯子"):
            _add(found, first + second + "可相刑")
        if pair in ("寅巳", "巳寅", "巳申", "申巳", "寅申", "申寅"):
            _add(found, first + second + "可相刑")
        if pair in ("丑戌", "戌丑", "未戌", "戌未", "丑未", "未丑"):
            _add(found, first + second + "可相刑")
        if pair in ZI_XING:
            _add(found, first + second + "可自刑")
    return "，".join(found) if found else "无合局的关系"


def _add(items, text):
    if text not in items:
        items.append(text)


def _build_hint_card(chart):
    good = _he_hua_hint(chart) or "无合局的关系"
    zhi_hint = _zhi_hints(chart)
    lines = 1 + max(1, (len(zhi_hint) + 15) // 16)
    height = 30 + 22 * lines
    card = Card(
        orientation="vertical",
        padding=[dp(10), dp(6), dp(10), dp(6)],
        spacing=dp(0),
        size_hint_y=None,
        height=dp(height),
        card_color=CARD,
    )
    card.add_widget(
        make_label(
            "【时间局提示】",
            font_size=dp(11),
            bold=True,
            color=GREEN,
            halign="center",
            height=dp(24),
        )
    )
    card.add_widget(
        make_label(
            "天干提示：" + good,
            font_size=dp(10.5),
            color=TEXT,
            height=dp(22),
        )
    )
    card.add_widget(
        make_label(
            "地支提示：" + zhi_hint,
            font_size=dp(10.5),
            color=TEXT,
            height=dp(22 * lines),
        )
    )
    return card


def _build_note_card():
    card = Card(
        orientation="vertical",
        padding=[dp(10), dp(6), dp(10), dp(6)],
        spacing=dp(2),
        size_hint_y=None,
        height=dp(76),
        card_color=CARD,
    )
    card.add_widget(
        make_label(
            "笔记",
            font_size=dp(12),
            bold=True,
            color=GREEN,
            halign="center",
            height=dp(24),
        )
    )
    card.add_widget(
        make_label(
            "点此编辑看局备注",
            font_size=dp(9.5),
            color=MUTED,
            height=dp(32),
        )
    )
    return card


def _render_detail_page(detail, chart):
    detail.body.clear_widgets()
    detail.body.add_widget(_build_info_card(detail, chart))
    detail.body.add_widget(_build_tab_row(detail, detail._detail_tab))
    if detail._detail_tab == "overview":
        original = getattr(detail, "_detail_original_render", None)
        if original is not None:
            # 原版 render_detail 会先清空 body，这里用一个临时容器承接
            saved_body = detail.body
            temp = BoxLayout(
                orientation="vertical",
                spacing=dp(8),
                size_hint_y=None,
            )
            temp.bind(minimum_height=temp.setter("height"))
            detail.body = temp
            try:
                original(chart)
            finally:
                detail.body = saved_body
            for child in list(reversed(temp.children)):
                temp.remove_widget(child)
                saved_body.add_widget(child)
        return
    detail.body.add_widget(_build_head_table(detail, chart))
    detail.body.add_widget(_build_ganzhi_table(chart))
    detail.body.add_widget(_build_liuyue_table(chart))
    detail.body.add_widget(_build_changsheng_table(chart))
    detail.body.add_widget(_build_extra_card(chart))
    detail.body.add_widget(_build_dayun_table(detail, chart))
    detail.body.add_widget(_build_liunian_table(detail, chart))
    detail.body.add_widget(_build_start_card(detail, chart))
    detail.body.add_widget(_build_hint_card(chart))
    detail.body.add_widget(_build_note_card())
    detail.body.add_widget(Widget(size_hint_y=None, height=dp(10)))


def install_detail_patch():
    if getattr(DetailScreen, "_detail_patched", False):
        return
    original_render = DetailScreen.render_detail
    DetailScreen._detail_original_render = original_render

    def render_detail(self, chart):
        if not hasattr(self, "_detail_tab") or not self._detail_tab:
            self._detail_tab = "detail"
        self._current_chart = chart
        try:
            _render_detail_page(self, chart)
        except Exception:
            traceback.print_exc()
            original_render(self, chart)

    def switch_detail_tab(self, mode):
        if mode not in ("overview", "detail"):
            return
        self._detail_tab = mode
        chart = getattr(self, "_current_chart", None)
        if chart is None:
            return
        _render_detail_page(self, chart)

    DetailScreen.render_detail = render_detail
    DetailScreen.switch_detail_tab = switch_detail_tab
    DetailScreen._detail_patched = True

# ============================================================
# 八字反查公历（同 小双排盘 bazi2Solar.bazi2Date）
# ============================================================
class Bazi2SolarScreen(Screen):
    """输入四柱八字，反查可能的出生公历日期。"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        root = BoxLayout(
            orientation="vertical",
            padding=[dp(14), dp(8), dp(14), dp(10)],
            spacing=dp(8),
        )
        top = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(44),
            spacing=dp(10),
        )
        top.add_widget(
            make_button(
                "‹ 更多",
                size_hint=(None, None),
                size=(dp(74), dp(34)),
                font_size=dp(12),
                background_color=(0.420, 0.450, 0.410, 1),
                on_release=self.go_back,
            )
        )
        top.add_widget(
            make_label(
                "八字反查公历",
                font_size=dp(20),
                bold=True,
                color=GREEN,
                height=dp(40),
            )
        )
        root.add_widget(top)

        card = Card(
            orientation="vertical",
            padding=[dp(12), dp(8), dp(12), dp(8)],
            spacing=dp(5),
            size_hint_y=None,
            height=dp(180),
            card_color=CARD,
        )
        card.add_widget(
            make_label(
                "输入四柱（8 个字，如：丁卯甲辰辛卯丙申）",
                font_size=dp(9.5),
                color=MUTED,
                height=dp(20),
            )
        )
        self.bazi_input = make_input(
            hint_text="丁卯甲辰辛卯丙申",
            height=dp(46),
            font_size=dp(15),
        )
        card.add_widget(self.bazi_input)
        self.mode_button = make_button(
            "晚子时：算当日（点一下切换）",
            height=dp(36),
            font_size=dp(11),
            background_color=CARD_SOFT,
            color=TEXT,
            on_release=self.toggle_mode,
        )
        card.add_widget(self.mode_button)
        self._same_day = True
        self.status = make_label("", font_size=dp(9.5), color=ORANGE, height=dp(24))
        card.add_widget(self.status)
        card.add_widget(
            make_button(
                "查询",
                height=dp(42),
                font_size=dp(14),
                on_release=self.search,
            )
        )
        root.add_widget(card)

        self.result_layout = GridLayout(cols=1, spacing=dp(4), size_hint_y=None)
        self.result_layout.bind(
            minimum_height=self.result_layout.setter("height")
        )
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(2))
        scroll.add_widget(self.result_layout)
        root.add_widget(scroll)
        self.add_widget(root)

    def go_back(self, *_):
        self.manager.current = "more"

    def toggle_mode(self, *_):
        self._same_day = not self._same_day
        self.mode_button.text = (
            "晚子时：算当日（点一下切换）"
            if self._same_day
            else "晚子时：算次日（点一下切换）"
        )

    def search(self, *_):
        text = "".join(str(self.bazi_input.text or "").split())
        self.result_layout.clear_widgets()
        if len(text) != 8:
            self.status.text = "请填写 8 个字（年干年支 月干月支 日干日支 时干时支）"
            return
        self.status.text = "查询中……"

        def work():
            try:
                items = lunar_bazi.bazi2solar(text, same_day=self._same_day)
                error = None
            except Exception as exc:
                items = []
                error = str(exc)
            Clock.schedule_once(
                lambda _dt: self._render(text, items, error), 0
            )

        Thread(target=work, daemon=True).start()

    def _render(self, text, items, error):
        self.result_layout.clear_widgets()
        if error:
            self.status.text = "查询失败：" + error
            return
        if not items:
            self.status.text = "没有找到匹配的日期（或超出 1911-2100）"
            return
        self.status.text = "共 " + str(len(items)) + " 个结果"
        for value in items:
            row = Card(
                orientation="horizontal",
                padding=[dp(10), dp(4), dp(10), dp(4)],
                spacing=dp(8),
                size_hint_y=None,
                height=dp(44),
                card_color=CARD,
            )
            row.add_widget(
                make_label(value, font_size=dp(12.5), color=TEXT, height=dp(30))
            )
            row.add_widget(
                make_button(
                    "复制",
                    size_hint=(None, None),
                    size=(dp(54), dp(30)),
                    font_size=dp(11),
                    background_color=(0.30, 0.52, 0.72, 1),
                    on_release=lambda _btn, v=value: self.copy_value(v),
                )
            )
            self.result_layout.add_widget(row)

    def copy_value(self, value):
        if copy_text(value):
            self.status.text = "已复制：" + value
        else:
            self.status.text = "复制失败"


# ============================================================
# 安装补丁
# ============================================================
def _add_more_entry(screen, char, title, color, action):
    """在「更多」页末尾追加一行入口。"""
    try:
        root = None
        for child in screen.children:
            if isinstance(child, BoxLayout):
                root = child
                break
        if root is None:
            return
        scroll = None
        for child in root.children:
            if isinstance(child, ScrollView):
                scroll = child
                break
        if scroll is None:
            return
        content = None
        for child in scroll.children:
            if isinstance(child, BoxLayout):
                content = child
                break
        if content is None:
            return
        row = Card(
            orientation="horizontal",
            padding=[dp(10), dp(6), dp(10), dp(6)],
            spacing=dp(10),
            size_hint_y=None,
            height=dp(54),
            card_color=CARD,
        )
        row.add_widget(
            make_circle_button(
                char,
                diameter=30,
                bg=(0.940, 0.930, 0.900, 1),
                fg=color,
                on_release=lambda a=action: setattr(screen.manager, "current", a),
            )
        )
        row.add_widget(
            make_label(title, font_size=dp(14), color=TEXT, height=dp(30))
        )
        row.add_widget(
            make_button(
                "›",
                size_hint=(None, None),
                size=(dp(30), dp(30)),
                font_size=dp(16),
                background_color=(0.900, 0.890, 0.860, 1),
                color=MUTED,
                on_release=lambda _btn, a=action: setattr(screen.manager, "current", a),
            )
        )
        content.add_widget(row)
    except Exception:
        traceback.print_exc()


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

    try:
        install_glass_theme()
    except Exception:
        traceback.print_exc()

    try:
        ui_mod.build_chart = lunar_bazi.build_chart
    except Exception:
        traceback.print_exc()

    try:
        home_page.install()
    except Exception:
        traceback.print_exc()

    try:
        add_page.install()
    except Exception:
        traceback.print_exc()

    try:
        profile_page.install()
    except Exception:
        traceback.print_exc()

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
                if "bazi2solar" not in manager.screen_names:
                    manager.add_widget(Bazi2SolarScreen(name="bazi2solar"))
                if "profile" not in manager.screen_names:
                    manager.add_widget(profile_page.ProfileScreen(name="profile"))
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
        # 左上角小人 → 「我的」页（设置页从「我的」页的姓名区域进入）
        try:
            target = self.manager.get_screen("settings")
            refresh_account_section(target)
        except Exception:
            pass
        try:
            self.manager.current = "profile"
        except Exception:
            traceback.print_exc()

    original_more_init = MoreScreen.__init__

    def more_init(self, **kwargs):
        original_more_init(self, **kwargs)
        _add_more_entry(self, "查", "八字反查", (0.55, 0.35, 0.72, 1), "bazi2solar")

    WuxingApp.build = build_with_invite
    SettingsScreen.on_pre_enter = settings_pre_enter
    HomeScreen.open_settings = home_open_settings
    MoreScreen.__init__ = more_init
    WuxingApp._account_patched = True
    install_detail_patch()
