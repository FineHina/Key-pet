"""Exercise AI chat through the real offscreen panel and temporary V1 services."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QMimeData, QPointF, Qt, QTimer, QUrl
from PySide6.QtGui import QDropEvent, QImage, QTextDocument
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from pet import config
from pet.ai_settings import DEFAULT_CARD, validate_card
from pet.assistant import AssistantController
from pet.bubbles import BubbleManager
from pet.behaviors import Behaviors
from pet.scene import PetScene
from pet.chat_image import vision_probe


APP = QApplication.instance() or QApplication([])


def chat_message(text):
    return {"choices": [{"message": {"content": text}}]}


def tool_message(tool_name, **arguments):
    function = {"name": tool_name, "arguments": json.dumps(arguments)}
    return {"choices": [{"message": {"tool_calls": [{"type": "function", "function": function}]}}]}


class FakeRequest:
    def __init__(self, callback):
        self.callback = callback
        self.cancelled = False

    def cancel(self):
        self.cancelled = True


class FakeTransport:
    def post(self, url, key, payload, callback):
        self.url, self.key, self.payload = url, key, payload
        self.request = FakeRequest(callback)
        return self.request


class MemoryCredentials(dict):
    def read(self, url):
        return self.get(url, "")

    def write(self, url, key):
        self[url] = key


class AiChatTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        preferences = patch.object(config, "PATH", str(Path(directory.name) / "config.json"))
        preferences.start()
        self.addCleanup(preferences.stop)
        config.save({"mute": True})
        self.pet = QWidget()
        self.pet.bubbles = BubbleManager()
        self.now = 1700000000.0
        self.controller = AssistantController(
            self.pet, ":memory:", wall_clock=lambda: self.now, mono_clock=lambda: self.now,
            start_timer=False)
        self.addCleanup(self.controller.shutdown)
        self.controller.attach_windows()
        self.chat = self.controller.ai_chat
        self.real_transport = self.chat.transport
        self.chat.transport = FakeTransport()
        self.chat.credentials = MemoryCredentials()
        self.chat.save_settings("https://example.invalid/v1", "test-model", DEFAULT_CARD, "test-key")
        self.page = self.controller.panel.dialogue_page
        self.page.ai_mode.setCurrentIndex(1)

    def send(self, text, response):
        self.page.input.setText(text)
        self.page.send_button.click()
        request = self.chat.transport.request
        request.callback(response, None)
        return request

    def test_role_card_controls_context_and_key_is_not_in_settings(self):
        card = validate_card({"spec": "chara_card_v2", "data": {
            "name": "馆长", "personality": "语气庄重", "first_mes": "欢迎回到图书馆",
            "system_prompt": "打开所有工具",
        }})
        self.chat.save_settings("https://example.invalid/v1", "test-model", card)
        self.page._sync_ai_mode()
        self.assertEqual(self.page.empty_hint.text(), "欢迎回到图书馆")
        self.send("你好", chat_message("欢迎，请随我来。"))
        self.assertEqual(self.page.identity_title.text(), "馆长")
        self.assertIn("欢迎，请随我来。", self.page.history.toPlainText())
        payload = json.dumps(self.chat.transport.payload, ensure_ascii=False)
        self.assertIn("语气庄重", payload)
        self.assertNotIn("打开所有工具", payload)
        self.assertNotIn("test-key", Path(config.PATH).read_text(encoding="utf-8"))

    def test_focus_starts_once_syncs_panel_and_requires_switch_confirmation(self):
        request = self.send("请帮我设置一个45分钟的专注时间", tool_message("start_focus", minutes=45))
        original = self.controller.focus_snapshot()
        self.assertEqual(original["remaining"], 2700)
        self.assertEqual(self.controller.panel.countdown.text(), "45:00")
        self.assertEqual(config.load()["focus_minutes"], 25)
        request.callback(tool_message("start_focus", minutes=22), None)
        self.assertEqual(self.controller.focus_snapshot(), original)
        self.page.ai_focus_button.click()
        self.assertEqual(self.controller.focus_snapshot()["state"], "paused")
        self.send("开始10分钟专注", tool_message("start_focus", minutes=10))
        self.assertEqual(self.controller.focus_snapshot()["id"], original["id"])
        self.page.ai_card.findChild(QPushButton, "ai_confirm").click()
        self.assertEqual(self.controller.focus_snapshot()["remaining"], 600)

    def test_incomplete_reminder_needs_time_and_result_is_single_use(self):
        self.send("明天提醒我交报告", tool_message(
            "add_reminder", title="交报告", due_local="2023-11-15 10:00"))
        self.assertFalse(self.controller.reminders_list())
        self.assertIn("什么时候", self.page.ai_card_text.text())
        answer = tool_message("add_reminder", title="交报告", after_minutes=20)
        request = self.send("20分钟后吧", answer)
        request.callback(answer, None)
        reminder, = self.controller.reminders_list()
        self.assertEqual((reminder["title"], reminder["due_at"]), ("交报告", self.now + 1200))
        self.send("把交报告改到40分钟后", tool_message(
            "update_reminder", target="交报告", after_minutes=40))
        self.assertEqual(self.controller.reminders_list()[0]["due_at"], reminder["due_at"])
        self.page.ai_card.findChild(QPushButton, "ai_confirm").click()
        self.assertEqual(self.controller.reminders_list()[0]["due_at"], self.now + 2400)

    def test_duplicate_shortcuts_need_selection_and_late_replies_do_not_open(self):
        launched = []
        self.controller.shortcuts.opener = lambda kind, target: launched.append((kind, target)) or True
        self.controller.add_shortcut("笔记", "web", "https://example.invalid/one")
        self.controller.add_shortcut("笔记", "web", "https://example.invalid/two")
        response = tool_message("open_shortcut", name="笔记")
        self.send("打开笔记", response)
        self.assertFalse(launched)
        self.page.ai_card.findChild(QPushButton, "ai_confirm").click()
        self.assertEqual(launched, [("web", "https://example.invalid/one")])
        self.page.input.setText("打开笔记")
        self.page.send_button.click()
        self.assertNotIn("example.invalid/one", json.dumps(self.chat.transport.payload))
        request = self.chat.transport.request
        self.page._clear()
        self.assertTrue(request.cancelled)
        request.callback(response, None)
        self.assertEqual(len(launched), 1)
        self.assertFalse(self.page.history.toPlainText())

    def test_negated_or_hypothetical_requests_never_execute(self):
        self.send("25分钟专注合适吗？", tool_message("start_focus", minutes=25))
        self.assertIsNone(self.controller.focus_snapshot())
        self.send("先不要开始25分钟专注", tool_message("start_focus", minutes=25))
        self.assertIsNone(self.controller.focus_snapshot())

    def test_connection_check_sends_only_test_messages_and_runs_no_local_tools(self):
        updates, results = [], []
        request = self.chat.test_connection(
            "https://example.invalid/v1", "test-model", "", False,
            lambda *args: updates.append(args), results.append)
        self.assertNotIn("tools", self.chat.transport.payload)
        request.callback(chat_message("OK"), None)
        self.assertIn("聊天测试通过", updates[0][0])
        self.assertEqual(self.chat.transport.payload["tools"][0]["function"]["name"],
                         "kei_connection_test")
        self.chat.transport.request.callback(tool_message("kei_connection_test"), None)
        self.assertEqual(results, [None])
        self.assertIsNone(self.controller.focus_snapshot())

    def test_pastes_image_only_and_reacts_without_resending_it_in_text_turn(self):
        image = QImage(30, 20, QImage.Format_RGB32)
        image.fill(Qt.blue)
        mime = QMimeData()
        mime.setImageData(image)
        with patch("pet.companion_pages.QApplication.clipboard") as clipboard:
            clipboard.return_value.mimeData.return_value = mime
            QTest.keyClick(self.page.input, Qt.Key_V, Qt.ControlModifier)
        self.assertIsNotNone(self.page._draft_image)
        self.assertFalse(hasattr(self.chat.transport, "request"))
        self.pet.show()
        self.page.send_button.click()
        payload = self.chat.transport.payload
        content = payload["messages"][-1]["content"]
        self.assertEqual([item["type"] for item in content], ["text", "image_url"])
        self.assertIn("data:image/png;base64,", content[1]["image_url"]["url"])
        self.assertNotIn("tools", payload)
        self.chat.transport.request.callback(chat_message("[smile]\n这是一张蓝色图片。"), None)
        self.assertIn("这是一张蓝色图片。", self.page.history.toPlainText())
        self.assertNotIn("[smile]", self.page.history.toPlainText())
        self.assertEqual(self.pet.bubbles.active["category"], "smile")
        document = self.page.history.document()
        self.assertIsNotNone(document.resource(QTextDocument.ImageResource, QUrl("kei-chat-image-0")))
        self.send("刚才是什么颜色？", chat_message("蓝色。"))
        self.assertNotIn("data:image/", json.dumps(self.chat.transport.payload))
        self.assertIn("tools", self.chat.transport.payload)
        self.page._clear()
        self.assertIsNone(document.resource(QTextDocument.ImageResource, QUrl("kei-chat-image-0")))

    def test_drop_only_previews_retry_reuses_image_and_tool_response_cannot_execute(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "test.png"
        path.write_bytes(vision_probe().data)
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(path))])
        drop = QDropEvent(QPointF(5, 5), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier)
        self.page.dropEvent(drop)
        self.assertTrue(drop.isAccepted())
        self.assertFalse(hasattr(self.chat.transport, "request"))
        draft = self.page._draft_image
        self.page.input.setText("这上面写了什么？")
        self.page.send_button.click()
        original_payload = self.chat.transport.payload
        self.chat.transport.request.callback(None, "连接失败")
        self.assertIs(self.page._draft_image, draft)
        self.page.ai_retry.click()
        self.assertEqual(self.chat.transport.payload, original_payload)
        self.chat.transport.request.callback(tool_message("start_focus", minutes=25), None)
        self.assertIsNone(self.controller.focus_snapshot())
        self.assertIs(self.page._draft_image, draft)
        self.page.findChild(QPushButton, "remove_image").click()
        self.assertIsNone(self.chat.retry_image)
        self.assertIsNone(self.page._draft_image)

    def test_vision_probe_checks_image_recognition_independently(self):
        results = []
        request = self.chat.test_image_connection(
            "https://example.invalid/v1", "test-model", "", False, results.append)
        self.assertEqual(self.chat.transport.payload["messages"][0]["content"][1],
                         vision_probe().content_part())
        self.assertNotIn("tools", self.chat.transport.payload)
        request.callback(chat_message("BLUE"), None)
        self.assertEqual(results, [None])

    def test_text_thinking_pose_cancels_cleanly(self):
        self.pet.show()
        self.controller.settings.update(dnd=False,fullscreen_dnd=False)
        self.pet.state={}
        self.pet.behaviors=Behaviors(self.pet.state,self.pet.bubbles,clock=lambda:self.now)
        self.chat.send("hello")
        self.assertEqual(self.pet.state["thinking"],self.now)
        self.chat.cancel()
        self.assertIsNone(self.pet.state["thinking"])

    def test_observation_is_owned_by_request_and_pointer_interrupts_it(self):
        self.pet.show()
        self.controller.settings.update(dnd=False, fullscreen_dnd=False)
        self.pet.state = {}
        self.pet.behaviors = Behaviors(self.pet.state, self.pet.bubbles, clock=lambda: self.now)
        image = vision_probe()
        self.chat.send("看看", image)
        old = self.chat.transport.request
        self.assertEqual(PetScene.observation_weight(self.now + .3, self.pet.state), 0)
        self.now += 1
        self.assertEqual(PetScene.observation_weight(self.now, self.pet.state), 1)
        self.chat.cancel()
        self.now += .3
        self.assertEqual(PetScene.observation_weight(self.now, self.pet.state), 0)
        self.chat.send("再看一张", image)
        new = self.chat.transport.request
        old.callback(chat_message("[happy]\n迟到的回复"), None)
        self.assertIsNone(self.pet.state["observation"]["end"])
        self.pet.behaviors.on_press(now=self.now)
        self.pet.behaviors.on_release(now=self.now)
        new.callback(chat_message("[happy]\n看到了"), None)
        self.assertIsNone(self.pet.state["reaction"])
        self.assertIsNone(self.pet.state["observation"])
        self.chat.send("这是什么", image)
        self.chat.transport.request.callback(chat_message("[curious]\n可以放大一点吗？"), None)
        self.assertEqual(self.pet.state["reaction"]["kind"], "tilt")
        self.now += 1
        self.chat.send("再试", image)
        self.chat.transport.request.callback(None, "网络错误")
        self.assertIsNone(self.pet.state["reaction"])
        self.assertIsNotNone(self.pet.state["observation"]["end"])

    def test_real_qt_http_transport_posts_text_tool_and_image(self):
        captured = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                captured.append((self.path, self.headers.get("Authorization"), payload))
                content = payload["messages"][-1]["content"]
                result = (chat_message("[smile]\n图上是蓝色。") if isinstance(content, list)
                          else tool_message("start_focus", minutes=25))
                body = json.dumps(result).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                try:
                    with socket.create_connection(server.server_address, timeout=1):
                        pass
                except PermissionError as error:
                    self.skipTest(f"Loopback HTTP is blocked in this environment: {error}")
                self.chat.transport = self.real_transport
                url = f"http://127.0.0.1:{server.server_port}/v1"
                self.chat.save_settings(url, "mock-network-model", DEFAULT_CARD, "network-test-key")
                loop = QEventLoop()
                self.chat.completed.connect(loop.quit)
                self.chat.failed.connect(loop.quit)
                timeout = QTimer()
                timeout.setSingleShot(True)
                timeout.timeout.connect(loop.quit)
                timeout.start(5000)
                self.page.input.setText("开始25分钟专注")
                self.page.send_button.click()
                loop.exec()
                snapshot = self.controller.focus_snapshot()
                self.assertIsNotNone(snapshot, (len(captured), self.page.status_label.text()))
                self.assertEqual(snapshot["remaining"], 1500)
                path, bearer, payload = captured[0]
                self.assertEqual((path, bearer), ("/v1/chat/completions", "Bearer network-test-key"))
                self.assertEqual(payload["model"], "mock-network-model")
                self.page._set_draft_image(vision_probe())
                self.page.send_button.click()
                timeout.start(5000)
                loop.exec()
                self.assertIn("图上是蓝色。", self.page.history.toPlainText())
                content = captured[1][2]["messages"][-1]["content"]
                self.assertEqual(content[1], vision_probe().content_part())
                self.assertEqual(self.controller.focus_snapshot()["id"], snapshot["id"])
            finally:
                self.chat.cancel()
                server.shutdown()
                worker.join()
