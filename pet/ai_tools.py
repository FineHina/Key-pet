"""Validate model tool arguments and route approved actions to the V1 controller."""
from dataclasses import dataclass, field
from datetime import datetime
from functools import partial
import math
import re


def _tool(name, description, properties=None, required=()):
    return {"type": "function", "function": {
        "name": name, "description": description, "parameters": {
            "type": "object", "properties": properties or {},
            "required": list(required), "additionalProperties": False,
        }}}


MINUTES = {"type": "number", "exclusiveMinimum": 0, "maximum": 1440}
ABSOLUTE = {"type": "string", "description": "本机时间 YYYY-MM-DD HH:MM。日期或时刻不明确时省略。"}
TITLE = {"type": "string", "maxLength": 500}
NAME = {"type": "string", "maxLength": 80}
TOOLS = [
    _tool("focus_status", "查询当前专注或休息时间。"),
    _tool("start_focus", "只在用户明确要求开始计时时使用。没指定时长可用应用的默认值。",
          {"minutes": MINUTES, "kind": {"type": "string", "enum": ["focus", "break"]}}),
    _tool("pause_focus", "暂停正在运行的专注或休息计时。"),
    _tool("resume_focus", "继续已暂停的计时。"),
    _tool("cancel_focus", "请求取消当前计时，应用会让用户确认。"),
    _tool("list_reminders", "查询待处理与未到期的事项提醒。"),
    _tool("add_reminder", "创建一次性事项提醒。标题、时间缺失时省略对应参数，由应用追问。相对和绝对时间只填一个。",
          {"title": TITLE, "due_local": ABSOLUTE, "after_minutes": MINUTES}),
    _tool("update_reminder", "请求修改已有提醒。target 是用户提及的原事项标题，应用会核对并确认。",
          {"target": TITLE, "title": TITLE, "due_local": ABSOLUTE, "after_minutes": MINUTES},
          ("target",)),
    _tool("cancel_reminder", "请求取消指定提醒，应用会让用户确认。", {"target": TITLE}, ("target",)),
    _tool("open_shortcut", "打开已登记的快捷入口。name 使用用户提到的入口名称，不接受路径、网址或命令。",
          {"name": NAME}, ("name",)),
]
SCHEMAS = {tool["function"]["name"]: tool["function"]["parameters"] for tool in TOOLS}
TEST_TOOL = _tool("kei_connection_test", "只用于验证工具调用，不执行任何本地操作。")
_QUERY = re.compile(r"合适|怎么样|好不好|可以吗|怎么|怎样|如何|能不能|可不可以|多少|多长时间|是什么")
_TIME_CUE = re.compile(r"[0-9零〇一二两三四五六七八九十半百]+\s*(?:点|时|分|秒|刻钟|小时)"
                       r"|[0-9][:：][0-9]|正午|午夜")
_NO_ACTION = re.compile(r"^(?:如果|假如|假设|举个?例)|"
                        r"(?:别|不要|不用|不必|无需)(?:帮我|给我|再|马上|\s)*"
                        r"(?:开始|启动|设置|提醒|打开|取消|修改|暂停|继续)")
_ACTION_CUES = {
    "start_focus": re.compile(r"开始|启动|开启|设置|设个|来(?:个|一轮|一段|一次)|陪我|帮我|给我"),
    "pause_focus": re.compile(r"暂停|先停一下|停一停"),
    "resume_focus": re.compile(r"继续|恢复"),
    "add_reminder": re.compile(r"提醒|记得|叫我|喊我"),
    "open_shortcut": re.compile(r"打开|启动|开启|进入|运行|开一下"),
}


@dataclass
class ToolResult:
    title: str
    text: str
    choices: list = field(default_factory=list)
    focus_id: int | None = None
    section: str = ""
    follow_up: bool = False


def _validate(name, args):
    schema = SCHEMAS.get(name)
    if not isinstance(args, dict) or not schema:
        raise ValueError("此操作不在可用工具中。")
    specs = schema["properties"]
    if args.keys() - specs.keys() or set(schema["required"]) - args.keys():
        raise ValueError("模型返回的工具参数不完整或包含未知字段。")
    for key, value in args.items():
        spec = specs[key]
        if spec["type"] == "number":
            if type(value) not in (float, int) or not 0 < value <= 1440 or not math.isfinite(value):
                raise ValueError("请指定大于零且不超过 1440 分钟的时长。")
        elif (not isinstance(value, str) or not value.strip()
              or len(value) > spec.get("maxLength", 60)
              or ("enum" in spec and value not in spec["enum"])):
            raise ValueError("模型返回的工具参数无效，请重新描述。")
    return {key: value.strip() if isinstance(value, str) else value for key, value in args.items()}


def _name(value):
    return " ".join(value.casefold().split())


def _find(records, query, field):
    needle = _name(query)
    exact = [row for row in records if _name(row[field]) == needle]
    return exact or [row for row in records if needle in _name(row[field])
                     or _name(row[field]) in needle]


def _stamp(epoch):
    return datetime.fromtimestamp(epoch).strftime("%Y-%m-%d %H:%M:%S")


def _direct(name, text, follow_up=False):
    if name == "add_reminder" and follow_up and _TIME_CUE.search(text):
        return True
    return bool(_ACTION_CUES[name].search(text) and not _QUERY.search(text))


class ToolDispatcher:
    def __init__(self, controller):
        self.controller = controller

    def _focus_result(self, current, title):
        if not current:
            return ToolResult(title, "当前没有进行中的专注或休息计时。", section="专注计时")
        seconds = max(0, math.ceil(current["remaining"]))
        kind = "休息" if current["kind"] == "break" else "专注"
        state = "已暂停" if current["state"] == "paused" else "进行中"
        return ToolResult(title, f"{kind}{state}，剩余 {seconds // 60:02d}:{seconds % 60:02d}。",
                          focus_id=current["id"], section="专注计时")

    @staticmethod
    def _confirm(text, callback, label="确认执行"):
        return ToolResult("请确认操作", text, [(label, callback, "")])

    def _if_direct(self, name, text, summary, callback, follow_up=False):
        if _direct(name, text, follow_up):
            return callback()
        return self._confirm(summary, callback)

    def _same_focus(self, focus_id):
        current = self.controller.focus_snapshot()
        if not current or current["id"] != focus_id:
            raise ValueError("原计时已结束或更换，请重新发出指令。")
        return current

    def focus_control(self, name, focus_id):
        current = self._same_focus(focus_id)
        if name == "pause_focus" and current["state"] == "running":
            self.controller.pause_focus()
            return self._focus_result(self.controller.focus_snapshot(), "计时已暂停")
        if name == "resume_focus" and current["state"] == "paused":
            self.controller.resume_focus()
            return self._focus_result(self.controller.focus_snapshot(), "计时已继续")
        if name == "cancel_focus":
            self.controller.cancel_focus()
            return ToolResult("计时已取消", "已取消这轮计时。", section="专注计时")
        return self._focus_result(current, "计时状态")

    def _start_focus(self, minutes, kind, replace_id=None):
        self.controller.start_focus(minutes, kind, save_preference=False, replace_id=replace_id)
        return self._focus_result(self.controller.focus_snapshot(), f"已开始 {minutes:g} 分钟" +
                                  ("休息" if kind == "break" else "专注"))

    def _due(self, args):
        if "after_minutes" in args and "due_local" in args:
            raise ValueError("请只选一种提醒时间。")
        if "after_minutes" in args:
            return self.controller.wall_clock() + args["after_minutes"] * 60, "relative"
        if "due_local" in args:
            raw = args["due_local"]
            try:
                if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}", raw):
                    raise ValueError
                local = datetime.strptime(raw, "%Y-%m-%d %H:%M")
                timestamp = local.timestamp()
                if (datetime.fromtimestamp(timestamp) != local
                        or local.replace(fold=1).timestamp() != timestamp):
                    raise ValueError
            except (OSError, OverflowError, ValueError):
                raise ValueError("这个本地时间无效或有歧义，请换一个时间。") from None
            if timestamp <= self.controller.wall_clock():
                raise ValueError("这个时间已过去，你想什么时候收到提醒？")
            return timestamp, "absolute"
        return None, None

    def _add_reminder(self, title, due, mode):
        record = self.controller.add_reminder(title, due, mode)
        return ToolResult("提醒已创建", f"{_stamp(record['due_at'])} · {record['title']}",
                          section="事项提醒")

    def _active_reminders(self):
        return [row for row in self.controller.reminders_list()
                if row["status"] in ("scheduled", "pending")]

    def _change_reminder(self, name, row, args, due, mode):
        current = next((item for item in self._active_reminders() if item["id"] == row["id"]), None)
        if current != row:
            raise ValueError("这条提醒已变更，请重新选择。")
        if name == "cancel_reminder":
            self.controller.cancel_reminder(row["id"])
            return ToolResult("提醒已取消", row["title"], section="事项提醒")
        result = self.controller.edit_reminder(row["id"], args.get("title", row["title"]),
                                               due, time_mode=mode)
        return ToolResult("提醒已更新", f"{_stamp(result['due_at'])} · {result['title']}",
                          section="事项提醒")

    def _open_shortcut(self, row):
        current = next((item for item in self.controller.shortcuts_list() if item["id"] == row["id"]), None)
        if current is None or any(current.get(field) != row[field] for field in ("name", "kind", "target")):
            raise ValueError("这个快捷入口已变更，请重新选择。")
        try:
            result = self.controller.open_shortcut(row["id"])
        except (OSError, ValueError):
            raise ValueError("无法打开这个快捷入口，请在快捷工具中检查目标。") from None
        return ToolResult("快捷工具", result["message"], section="快捷工具")

    def dispatch(self, name, args, text, follow_up=False):
        args = _validate(name, args)
        if name not in ("focus_status", "list_reminders") and _NO_ACTION.search(text):
            return ToolResult("未执行操作", "收到。如需操作，请随时告诉我。")
        if name in ("focus_status", "start_focus", "pause_focus", "resume_focus", "cancel_focus"):
            current = self.controller.focus_snapshot()
            if name == "focus_status" or (not current and name != "start_focus"):
                return self._focus_result(current, "计时状态")
            if name == "start_focus":
                if re.search(r"默认(?:的)?(?:专注|休息|计时|时长)|(?:以后|今后|下次)默认", text):
                    return ToolResult("默认计时", "可以在专注计时页选好常用时长。", section="专注计时")
                kind = args.get("kind", "focus")
                minutes = args.get("minutes", self.controller.settings[kind + "_minutes"])
                if current:
                    status = self._focus_result(current, "计时状态").text
                    return self._confirm(f"{status} 是否切换到 {minutes:g} 分钟" +
                                         ("休息？" if kind == "break" else "专注？"),
                                         partial(self._start_focus, minutes, kind, current["id"]), "切换计时")
                summary = f"开始 {minutes:g} 分钟" + ("休息？" if kind == "break" else "专注？")
                return self._if_direct(name, text, summary, partial(self._start_focus, minutes, kind))
            action = partial(self.focus_control, name, current["id"])
            if name == "cancel_focus":
                return self._confirm("取消当前这一轮计时？", action, "取消计时")
            return self._if_direct(name, text, "暂停当前计时？" if name == "pause_focus"
                                   else "继续当前计时？", action)

        if name == "add_reminder":
            if not _TIME_CUE.search(text) and not follow_up:
                args = {key: value for key, value in args.items() if key == "title"}
            due, mode = self._due(args)
            if not args.get("title") or due is None:
                question = ("你想让我什么时候提醒你？" if args.get("title") else
                            "提醒事项是什么？" if due is not None else "你想什么时候收到什么提醒？")
                return ToolResult("补充提醒信息", question, follow_up=True)
            title = args["title"]
            action = partial(self._add_reminder, title, due, mode)
            summary = f"在 {_stamp(due)} 提醒你「{title}」？"
            return self._if_direct(name, text, summary, action, follow_up)

        if name == "list_reminders":
            rows = self._active_reminders()
            entries = [f"{_stamp(row['due_at'])} · {row['title'][:100]}" for row in rows[:10]]
            if len(rows) > 10:
                entries.append(f"另有 {len(rows) - 10} 条，请打开事项提醒查看。")
            return ToolResult("待办提醒", "\n".join(entries) or "目前没有待办提醒。", section="事项提醒")

        if name in ("update_reminder", "cancel_reminder"):
            due, mode = self._due(args)
            if name == "update_reminder" and "title" not in args and due is None:
                return ToolResult("补充提醒信息", "要把提醒改成什么内容或时间？", follow_up=True)
            rows = _find(self._active_reminders(), args["target"], "title")
            if not rows:
                return ToolResult("未找到提醒", "请核对提醒名称。", section="事项提醒")
            choices = []
            for row in rows[:8]:
                label = f"{row['title'][:50]} · {_stamp(row['due_at'])}"
                choices.append((label, partial(self._change_reminder, name, row, args, due, mode), ""))
            if name == "cancel_reminder":
                summary = "确认取消哪一条提醒？"
            else:
                change = "，".join(part for part in (
                    f"内容改为「{args['title']}」" if "title" in args else "",
                    f"时间改为 {_stamp(due)}" if due is not None else "") if part)
                summary = f"{change}。请选择并确认要修改的提醒。"
            return ToolResult("请确认提醒变更", summary, choices, section="事项提醒")

        rows = _find(self.controller.shortcuts_list(), args["name"], "name")
        if not rows:
            return ToolResult("未找到快捷入口", "请从快捷工具页核对或添加入口。", section="快捷工具")
        row = rows[0]
        if len(rows) == 1 and _name(row["name"]) in _name(text) and _direct(name, text):
            return self._open_shortcut(row)
        kinds = {"app": "应用", "file": "文件", "folder": "文件夹", "web": "网页"}
        choices = [(f"{row['name']} · {kinds[row['kind']]} · {row['target']}",
                    partial(self._open_shortcut, row), "打开") for row in rows[:8]]
        return ToolResult("请选择要打开的入口", "选择一个已保存的快捷工具。",
                          choices, section="快捷工具")
