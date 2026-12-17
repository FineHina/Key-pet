"""Validation of AI settings, character cards, and Windows credential storage."""
import ctypes
from ctypes import wintypes
from hashlib import sha256
import json
import sys
from urllib.parse import urlsplit, urlunsplit


DEFAULT_CARD = {
    "name": "凯伊",
    "description": "平时待在老师桌角的凯伊。擅长帮老师安排专注时间、记录提醒和打开常用工具。",
    "personality": "冷静、敏锐、嘴上偶尔吐槽，实际很关心老师。遇到含糊的请求会先问清楚。",
    "scenario": "在老师的 Windows 桌面上陪伴，既能闲聊，也能协助安排手头的事。",
    "first_mes": "老师，我在。今天从哪件事开始？",
    "mes_example": "老师：我今天不太想动。\n凯伊：那就先挑一件最小的事。做完再说，我在这儿等你。",
    "user_name": "老师",
    "speaking_style": "用简短自然的中文。可以轻轻吐槽，避免夸张卖萌。称呼自然出现。",
}
CARD_FIELDS = {
    "name": ("角色名", 60),
    "user_name": ("怎么称呼用户", 60),
    "description": ("角色背景", 2500),
    "personality": ("性格", 1500),
    "scenario": ("场景", 1000),
    "speaking_style": ("说话习惯", 1000),
    "first_mes": ("开场白", 500),
    "mes_example": ("示例对话", 2500),
}
DEFAULT_AI = {"enabled": False, "base_url": "https://api.openai.com/v1",
              "model": "", "card": DEFAULT_CARD}


def validate_card(card):
    if isinstance(card, dict) and card.get("spec") == "chara_card_v2":
        card = card.get("data")
    if not isinstance(card, dict):
        raise ValueError("角色卡需要是 JSON 对象。")
    result = {}
    for field, (label, limit) in CARD_FIELDS.items():
        value = card.get(field, "")
        if not isinstance(value, str) or len(value) > limit:
            raise ValueError(f"「{label}」须为不超过 {limit} 字的文本。")
        result[field] = value.strip()
    if not result["name"]:
        raise ValueError("请填写角色名。")
    return result


def load_card(path):
    with open(path, "rb") as handle:
        data = handle.read(128 * 1024 + 1)
    if len(data) > 128 * 1024:
        raise ValueError("角色卡文件不能超过 128 KB。")
    try:
        return validate_card(json.loads(data.decode("utf-8-sig")))
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise ValueError("角色卡需要是有效的 UTF-8 JSON 文件。") from None


def render_card(card):
    """Resolve the basic character-card name placeholders for this session."""
    character, user = card["name"], card["user_name"] or "用户"
    return {field: value.replace("{{char}}", character).replace("{{user}}", user)
            if field not in ("name", "user_name") else value for field, value in card.items()}


def validate_connection(base_url, model, *, require_model=True):
    url = base_url.strip().rstrip("/")
    try:
        if (not url or len(url) > 1024 or any(c.isspace() or ord(c) < 32 for c in url)
                or any(c in url for c in "\\?#")):
            raise ValueError
        parts = urlsplit(url)
        host = parts.hostname
        port = parts.port
        if (not host or parts.username is not None or parts.password is not None
                or parts.scheme not in ("http", "https")
                or (parts.scheme == "http" and host not in ("localhost", "127.0.0.1", "::1"))):
            raise ValueError
        if not 0 < (port if port is not None else 443) <= 65535:
            raise ValueError
    except ValueError:
        raise ValueError("请输入有效的 API 服务地址。远程服务使用 HTTPS。") from None
    path = parts.path.removesuffix("/chat/completions").rstrip("/")
    normalized = urlunsplit((parts.scheme, parts.netloc.lower(), path, "", ""))
    model = model.strip()
    if ((require_model and not model) or len(model) > 150
            or any(c.isspace() or ord(c) < 32 for c in model)):
        raise ValueError("请输入服务商提供的模型 ID。")
    return normalized, model


def validate_key(key):
    key = key.strip()
    if len(key) > 1024 or any(not 33 <= ord(c) <= 126 for c in key):
        raise ValueError("API Key 格式无效。")
    return key


def read_ai_settings(settings):
    saved = settings.get("ai_chat", {})
    saved = saved if isinstance(saved, dict) else {}
    try:
        card = validate_card(saved.get("card", DEFAULT_CARD))
    except ValueError:
        card = dict(DEFAULT_CARD)
    result = {**DEFAULT_AI, "card": card}
    try:
        result["base_url"], result["model"] = validate_connection(
            saved["base_url"], saved["model"], require_model=False)
        result["enabled"] = bool(result["model"]) and saved.get("enabled") is True
    except (AttributeError, KeyError, ValueError):
        pass
    return result


class _Credential(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR),
        ("Comment", wintypes.LPWSTR), ("LastWritten", wintypes.FILETIME),
        ("CredentialBlobSize", wintypes.DWORD), ("CredentialBlob", wintypes.LPBYTE),
        ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD),
        ("Attributes", ctypes.c_void_p), ("TargetAlias", wintypes.LPWSTR),
        ("UserName", wintypes.LPWSTR),
    ]


class WindowsCredentials:
    """Scope each credential to the normalized connection URL."""

    def __init__(self):
        self._api = None

    def _windows(self):
        if self._api is None:
            if sys.platform != "win32":
                raise OSError("此环境没有 Windows 凭据管理器。")
            api = ctypes.WinDLL("Advapi32.dll", use_last_error=True)
            pointer = ctypes.POINTER(_Credential)
            api.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                      ctypes.POINTER(pointer)]
            api.CredWriteW.argtypes = [pointer, wintypes.DWORD]
            api.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
            for method in (api.CredReadW, api.CredWriteW, api.CredDeleteW):
                method.restype = wintypes.BOOL
            api.CredFree.argtypes = [ctypes.c_void_p]
            api.CredFree.restype = None
            self._api = api
        return self._api

    @staticmethod
    def _target(url):
        return "KEI Assistant/API/" + sha256(url.encode("utf-8")).hexdigest()

    def read(self, url):
        api = self._windows()
        pointer = ctypes.POINTER(_Credential)()
        if not api.CredReadW(self._target(url), 1, 0, ctypes.byref(pointer)):
            if ctypes.get_last_error() == 1168:
                return ""
            raise OSError("无法读取 Windows 凭据管理器。")
        try:
            item = pointer.contents
            return ctypes.string_at(item.CredentialBlob, item.CredentialBlobSize).decode("ascii")
        finally:
            api.CredFree(pointer)

    def write(self, url, key):
        api = self._windows()
        target = self._target(url)
        if not key:
            if not api.CredDeleteW(target, 1, 0) and ctypes.get_last_error() != 1168:
                raise OSError("无法移除已保存的 API Key。")
            return
        data = validate_key(key).encode("ascii")
        buffer = ctypes.create_string_buffer(data)
        credential = _Credential(Type=1, TargetName=target, CredentialBlobSize=len(data),
                                 CredentialBlob=ctypes.cast(buffer, wintypes.LPBYTE),
                                 Persist=2, UserName="KEI Assistant")
        if not api.CredWriteW(ctypes.byref(credential), 0):
            raise OSError("无法把 API Key 保存到 Windows 凭据管理器。")
