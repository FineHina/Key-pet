"""AI connection settings and editable character card."""
import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout,
    QLabel, QLineEdit, QPlainTextEdit, QPushButton, QScrollArea, QTabWidget, QVBoxLayout,
    QWidget,
)

from .ai_settings import CARD_FIELDS, DEFAULT_CARD, load_card, validate_card


class AiSettingsDialog(QDialog):
    def __init__(self, chat, parent=None):
        super().__init__(parent)
        self.chat = chat
        self._test_request = None
        self.setWindowTitle("KEI · AI 设置")
        self.resize(600, 585)
        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        tabs.setObjectName("aiSettingsTabs")
        layout.addWidget(tabs)
        connection = QWidget()
        form = QFormLayout(connection)
        current = chat.settings
        self.url = QLineEdit(current["base_url"])
        self.url.setMaxLength(1024)
        self.model = QLineEdit(current["model"])
        self.model.setMaxLength(150)
        self.model.setPlaceholderText("输入服务商提供的模型 ID")
        self.key = QLineEdit()
        self.key.setMaxLength(1024)
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setPlaceholderText("留空沿用此地址的已保存 Key")
        self.remove_key = QCheckBox("清除此地址保存的 API Key")
        self.remove_key.toggled.connect(lambda checked: self.key.setEnabled(not checked))
        form.addRow("服务地址", self.url)
        form.addRow("模型", self.model)
        form.addRow("API Key", self.key)
        form.addRow("", self.remove_key)
        note = QLabel("AI 对话会把角色卡、当前消息和近期对话发送给此服务。"
                      "看图需要支持图片输入的模型。连接测试使用预设内容。"
                      "API Key 存在 Windows 凭据管理器。")
        note.setWordWrap(True)
        form.addRow(note)
        self.test_button = QPushButton("测试聊天与工具调用")
        self.test_button.clicked.connect(self._test)
        self.image_test_button = QPushButton("测试图片识别")
        self.image_test_button.clicked.connect(self._test_image)
        tests = QHBoxLayout()
        tests.addWidget(self.test_button)
        tests.addWidget(self.image_test_button)
        form.addRow("", tests)
        tabs.addTab(connection, "API 连接")

        card_page = QWidget()
        card_layout = QVBoxLayout(card_page)
        buttons = QHBoxLayout()
        for title, handler in (("导入 JSON", self._import_card),
                               ("导出 JSON", self._export_card),
                               ("恢复内置凯伊", lambda: self._set_card(DEFAULT_CARD))):
            button = QPushButton(title)
            button.clicked.connect(handler)
            buttons.addWidget(button)
        buttons.addStretch()
        card_layout.addLayout(buttons)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        fields = QWidget()
        fields.setObjectName("assistantBody")
        scroll.viewport().setObjectName("assistantViewport")
        editor = QFormLayout(fields)
        self.fields = {}
        for field, (label, limit) in CARD_FIELDS.items():
            if limit <= 60:
                widget = QLineEdit()
                widget.setMaxLength(limit)
            else:
                widget = QPlainTextEdit()
                widget.setFixedHeight(64 if field == "first_mes" else 76)
            self.fields[field] = widget
            editor.addRow(label, widget)
        self._set_card(current["card"])
        scroll.setWidget(fields)
        card_layout.addWidget(scroll, 1)
        tabs.addTab(card_page, "角色卡")

        self.status = QLabel()
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        self.buttons.button(QDialogButtonBox.Save).setText("保存")
        self.buttons.button(QDialogButtonBox.Save).setProperty("role", "primary")
        self.buttons.button(QDialogButtonBox.Cancel).setText("取消")
        self.buttons.accepted.connect(self._save)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)

    def _set_card(self, card):
        for field, widget in self.fields.items():
            if isinstance(widget, QLineEdit):
                widget.setText(card[field])
            else:
                widget.setPlainText(card[field])

    def _card(self):
        return validate_card({field: (widget.text() if isinstance(widget, QLineEdit)
                                      else widget.toPlainText())
                              for field, widget in self.fields.items()})

    def _import_card(self):
        path, _ = QFileDialog.getOpenFileName(self, "导入角色卡", "", "JSON (*.json)")
        if path:
            try:
                self._set_card(load_card(path))
            except (OSError, ValueError) as error:
                self.status.setText(str(error))
            else:
                self.status.setText("已载入角色卡，保存后启用。")

    def _export_card(self):
        try:
            card = self._card()
            path, _ = QFileDialog.getSaveFileName(self, "导出角色卡", "角色卡.json", "JSON (*.json)")
            if path:
                Path(path).write_text(json.dumps(card, ensure_ascii=False, indent=2) + "\n",
                                      encoding="utf-8")
                self.status.setText("角色卡已导出。")
        except (OSError, ValueError) as error:
            self.status.setText(str(error))

    def _save(self):
        try:
            self.chat.save_settings(self.url.text(), self.model.text(), self._card(),
                                    self.key.text(), self.remove_key.isChecked())
        except (OSError, ValueError) as error:
            self.status.setText(str(error))
        else:
            self.accept()

    def _test(self):
        self._test_busy(True)
        self.status.setText("正在测试聊天…")
        try:
            self._test_request = self.chat.test_connection(
                self.url.text(), self.model.text(), self.key.text(), self.remove_key.isChecked(),
                self._test_progress, self._test_finished)
        except (OSError, ValueError) as error:
            self._test_finished(str(error))

    def _test_image(self):
        self._test_busy(True)
        self.status.setText("正在发送测试图…")
        try:
            self._test_request = self.chat.test_image_connection(
                self.url.text(), self.model.text(), self.key.text(), self.remove_key.isChecked(),
                lambda error: self._test_finished(error, "图片识别测试已通过。"))
        except (OSError, ValueError) as error:
            self._test_finished(str(error))

    def _test_busy(self, busy):
        for widget in (self.url, self.model, self.remove_key, self.test_button, self.image_test_button,
                       self.buttons.button(QDialogButtonBox.Save)):
            widget.setEnabled(not busy)
        self.key.setEnabled(not busy and not self.remove_key.isChecked())

    def _test_progress(self, text=None, request=None):
        if text:
            self.status.setText(text)
        if request:
            self._test_request = request

    def _test_finished(self, error, success="聊天与工具调用测试均已通过。"):
        self._test_request = None
        self._test_busy(False)
        self.status.setText(error or success)

    def done(self, result):
        if self._test_request:
            self._test_request.cancel()
            self._test_request = None
        super().done(result)
