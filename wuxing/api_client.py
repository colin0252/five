# wuxing/api_client.py
"""用户数据服务客户端：注册 / 登录 / 邀请码 / 排盘数据同步。

只用标准库 urllib.request。所有网络错误都包成 ApiError。
服务端：https://wuxing-data.zkn12306.workers.dev
"""

import json
import os
import ssl
import time
import urllib.error
import urllib.request

DEFAULT_ENDPOINT = "https://wuxing-data.zkn12306.workers.dev"
DEFAULT_TIMEOUT = 30
CONFIG_NAME = "account.json"

_CHART_FIELDS = (
    "name",
    "time",
    "gender",
    "latitude",
    "longitude",
    "location_name",
    "timezone",
    "tags",
    "starred",
)


class ApiError(Exception):
    """用户数据服务异常。"""


# ============================================================
# 本地配置
# ============================================================
def config_path(data_dir):
    return os.path.join(data_dir, CONFIG_NAME)


def load_account(data_dir):
    payload = {
        "endpoint": DEFAULT_ENDPOINT,
        "token": "",
        "username": "",
        "nickname": "",
    }
    path = config_path(data_dir)
    if not os.path.isfile(path):
        return payload
    try:
        with open(path, "r", encoding="utf-8") as file:
            data = json.load(file)
        if isinstance(data, dict):
            for key in payload:
                value = data.get(key)
                if isinstance(value, str) and value.strip():
                    payload[key] = value.strip()
    except Exception:
        pass
    return payload


def save_account(data_dir, account):
    os.makedirs(data_dir, exist_ok=True)
    payload = {
        "endpoint": (account or {}).get("endpoint") or DEFAULT_ENDPOINT,
        "token": (account or {}).get("token") or "",
        "username": (account or {}).get("username") or "",
        "nickname": (account or {}).get("nickname") or "",
    }
    path = config_path(data_dir)
    temp_path = path + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as file:
        json.dump(payload, file, ensure_ascii=False, indent=2)
    os.replace(temp_path, path)
    return payload


def is_logged_in(data_dir):
    return bool(load_account(data_dir).get("token"))


def logout_local(data_dir):
    account = load_account(data_dir)
    account["token"] = ""
    account["nickname"] = ""
    save_account(data_dir, account)


# ============================================================
# 网络
# ============================================================
def _ssl_context():
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _headers(token=""):
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "Accept": "application/json",
        "User-Agent": (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) "
            "Version/17.0 Mobile/15E148 Safari/604.1"
        ),
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Connection": "close",
    }
    if token:
        headers["Authorization"] = "Bearer " + token
    return headers


def _request(
    method, url, payload=None, token="", timeout=DEFAULT_TIMEOUT, retries=3
):
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    last_error = None
    for attempt in range(1, retries + 1):
        request = urllib.request.Request(
            url,
            data=data,
            headers=_headers(token),
            method=method,
        )
        try:
            with urllib.request.urlopen(
                request,
                timeout=timeout,
                context=_ssl_context(),
            ) as response:
                raw = response.read()
            text = raw.decode("utf-8", "ignore").strip()
            if not text:
                return {"ok": True}
            try:
                return json.loads(text)
            except Exception:
                raise ApiError("服务器返回的不是 JSON：" + text[:200])
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "ignore")[:300]
            except Exception:
                detail = ""
            message = detail
            try:
                parsed = json.loads(detail)
                if isinstance(parsed, dict) and parsed.get("error"):
                    message = str(parsed["error"])
            except Exception:
                pass
            if exc.code in (401, 403):
                raise ApiError(message or "登录已过期，请重新登录") from exc
            if exc.code >= 500:
                last_error = ApiError(
                    "服务器错误（" + str(exc.code) + "）：" + message
                )
                if attempt < retries:
                    time.sleep(1.2 * attempt)
                    continue
                raise last_error from exc
            raise ApiError(
                message or ("请求失败（HTTP " + str(exc.code) + "）")
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(1.2 * attempt)
                continue
            raise ApiError(
                "网络连接失败：" + str(getattr(exc, "reason", exc))
            ) from exc
    raise ApiError("请求失败：" + str(last_error))


def _endpoint(account):
    endpoint = (account or {}).get("endpoint") or DEFAULT_ENDPOINT
    return endpoint.rstrip("/")


def register(data_dir, username, password, nickname="", invite=""):
    """注册并自动登录。invite 必填。"""
    account = load_account(data_dir)
    url = _endpoint(account) + "/api/register"
    data = _request(
        "POST",
        url,
        {
            "username": username,
            "password": password,
            "nickname": nickname or username,
            "invite": invite,
        },
    )
    if not data.get("ok"):
        raise ApiError(data.get("error") or "注册失败")
    account["token"] = data.get("token", "")
    account["username"] = data.get("username", username)
    account["nickname"] = data.get("nickname", nickname or username)
    return save_account(data_dir, account)


def login(data_dir, username, password):
    """登录。"""
    account = load_account(data_dir)
    url = _endpoint(account) + "/api/login"
    data = _request("POST", url, {"username": username, "password": password})
    if not data.get("ok"):
        raise ApiError(data.get("error") or "登录失败")
    account["token"] = data.get("token", "")
    account["username"] = data.get("username", username)
    account["nickname"] = data.get("nickname", username)
    return save_account(data_dir, account)


def logout(data_dir):
    """请求服务器注销，然后清本地。"""
    account = load_account(data_dir)
    token = account.get("token", "")
    if token:
        try:
            _request("POST", _endpoint(account) + "/api/logout", token=token)
        except Exception:
            pass
    logout_local(data_dir)


def profile(data_dir):
    """当前账号信息；未登录返回 None。"""
    account = load_account(data_dir)
    token = account.get("token", "")
    if not token:
        return None
    data = _request("GET", _endpoint(account) + "/api/profile", token=token)
    return {
        "username": data.get("username", account.get("username", "")),
        "nickname": data.get("nickname", account.get("nickname", "")),
        "role": data.get("role", "") or "",
    }


def _admin_token(data_dir):
    account = load_account(data_dir)
    token = account.get("token", "")
    if not token:
        raise ApiError("尚未登录")
    return account, token


def list_invites(data_dir):
    account, token = _admin_token(data_dir)
    data = _request("GET", _endpoint(account) + "/api/invites", token=token)
    rows = data.get("invites")
    if not isinstance(rows, list):
        return []
    result = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        result.append(
            {
                "code": row.get("code", ""),
                "note": row.get("note", ""),
                "flagged": bool(row.get("flagged")),
                "used": bool(row.get("used")),
                "used_by": row.get("used_by", ""),
                "created_at": row.get("created_at", ""),
            }
        )
    return result


def generate_invites(data_dir, count=1, note=""):
    account, token = _admin_token(data_dir)
    data = _request(
        "POST",
        _endpoint(account) + "/api/invites/generate",
        {"count": count, "note": note},
        token=token,
    )
    if not data.get("ok"):
        raise ApiError(data.get("error") or "生成失败")
    created = data.get("created")
    return created if isinstance(created, list) else []


def delete_invite(data_dir, code):
    account, token = _admin_token(data_dir)
    data = _request(
        "POST",
        _endpoint(account) + "/api/invites/delete",
        {"code": code},
        token=token,
    )
    if not data.get("ok"):
        raise ApiError(data.get("error") or "删除失败")
    return True


def note_invite(data_dir, code, note):
    account, token = _admin_token(data_dir)
    data = _request(
        "POST",
        _endpoint(account) + "/api/invites/note",
        {"code": code, "note": note},
        token=token,
    )
    if not data.get("ok"):
        raise ApiError(data.get("error") or "保存失败")
    return True


def flag_invite(data_dir, code):
    account, token = _admin_token(data_dir)
    data = _request(
        "POST",
        _endpoint(account) + "/api/invites/flag",
        {"code": code},
        token=token,
    )
    if not data.get("ok"):
        raise ApiError(data.get("error") or "标记失败")
    return bool(data.get("flagged"))


def fetch_charts(data_dir):
    account = load_account(data_dir)
    token = account.get("token", "")
    if not token:
        raise ApiError("尚未登录")
    data = _request("GET", _endpoint(account) + "/api/charts", token=token)
    rows = data.get("charts")
    if not isinstance(rows, list):
        return []
    result = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        item = {"id": row.get("id", "")}
        for field in _CHART_FIELDS:
            item[field] = row.get(field)
        if not isinstance(item.get("tags"), list):
            item["tags"] = []
        item["starred"] = bool(item.get("starred"))
        result.append(item)
    return result


def push_chart(data_dir, chart_id, chart):
    account = load_account(data_dir)
    token = account.get("token", "")
    if not token:
        raise ApiError("尚未登录")
    payload = {"id": str(chart_id)}
    for field in _CHART_FIELDS:
        if field in chart:
            payload[field] = chart.get(field)
    data = _request(
        "POST",
        _endpoint(account) + "/api/charts",
        {"chart": payload},
        token=token,
    )
    if not data.get("ok"):
        raise ApiError(data.get("error") or "上传失败")
    return True


def delete_chart(data_dir, chart_id):
    account = load_account(data_dir)
    token = account.get("token", "")
    if not token:
        raise ApiError("尚未登录")
    data = _request(
        "POST",
        _endpoint(account) + "/api/charts/delete",
        {"id": str(chart_id)},
        token=token,
    )
    if not data.get("ok"):
        raise ApiError(data.get("error") or "删除失败")
    return True


def push_all(data_dir, saved_charts):
    count = 0
    for key, item in (saved_charts or {}).items():
        try:
            push_chart(data_dir, key, item)
            count += 1
        except Exception:
            continue
    return count


def pull_into(data_dir, saved_charts):
    rows = fetch_charts(data_dir)
    merged = 0
    for row in rows:
        chart_id = row.get("id")
        if not chart_id:
            continue
        existing = saved_charts.get(chart_id) or {}
        item = dict(existing)
        for field in _CHART_FIELDS:
            value = row.get(field)
            if value is not None:
                item[field] = value
        item.setdefault("tags", [])
        item.setdefault("starred", False)
        saved_charts[chart_id] = item
        merged += 1
    return merged
