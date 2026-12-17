"""Transparent desktop shell, gesture routing, animated hit-testing and tray menu."""
import ctypes
import math
import time

from PySide6.QtCore import QEvent, QPoint, QPointF, QTimer, Qt
from PySide6.QtGui import QActionGroup, QCursor, QPainter
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon, QWidget

from . import config
from .behaviors import Behaviors, EventBus
from .bubbles import BubbleManager
from .expressions import LABELS
from .faces import TITLES
from .gestures import Gestures
from .reaction_card import ReactionCard
from .life import Inertia
from .cels import corridor, travel
from .scene import BUBBLE_BAND, PET_H, PetScene
from .motion.director import Pose
from .ui_theme import apply_theme, colors, icon, resolved_dark

from .character_art import brand_icon

user32 = ctypes.windll.user32
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
if ctypes.sizeof(ctypes.c_void_p) == 8:
    _GetWLS = user32.GetWindowLongPtrW
    _SetWLS = user32.SetWindowLongPtrW
else:
    _GetWLS = user32.GetWindowLongW
    _SetWLS = user32.SetWindowLongW
_GetWLS.restype = ctypes.c_ssize_t
_GetWLS.argtypes = [ctypes.c_void_p, ctypes.c_int]
_SetWLS.restype = ctypes.c_ssize_t
_SetWLS.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]


def set_click_through(hwnd, enable):
    style = _GetWLS(hwnd, GWL_EXSTYLE)
    if enable:
        style |= WS_EX_LAYERED | WS_EX_TRANSPARENT
    else:
        style = (style | WS_EX_LAYERED) & ~WS_EX_TRANSPARENT
    _SetWLS(hwnd, GWL_EXSTYLE, style)


class PetWindow(QWidget):
    def __init__(self, enable_assistant=True, assistant_database=None):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.NoDropShadowWindowHint | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.scene = PetScene()
        self.studio = None
        self.displayed_character_frame = None
        self.bus = EventBus()
        self.bubbles = BubbleManager()
        self.reaction_card = ReactionCard(self, self.bubbles.expressions)
        self.state = {"dragging": False, "blink": False, "sway": 0.0}
        self.behaviors = Behaviors(
            self.state, self.bubbles,
            animation_clips=self.scene.animations.behavior_metadata())
        hints = QApplication.instance().styleHints()
        self.gestures = Gestures(double_interval=hints.mouseDoubleClickInterval() / 1000,
                                 drag_distance=hints.startDragDistance())
        for event in ("press", "release", "click", "double_click", "long_press",
                      "hover", "drag_start", "drag_end", "cancel"):
            self.bus.on(event, getattr(self.behaviors, "on_" + event))

        cfg = config.load()
        self.s = float(cfg.get("scale", 0.42))
        self.card_mode = cfg.get("card_mode", "text")
        self.state["wander"] = cfg.get("wander", False)
        self.state["battery_saver"] = cfg.get("battery_saver",False)
        self.scene.idle_v3 = cfg.get("idle_v3", True)
        self.state["natural_idle"] = self.scene.idle_v3
        self._walk = None
        self._last_tick = time.monotonic()
        self._pose = self._transition = None
        self._apply_size()
        self._hwnd = None
        self._passthrough = None
        self._grab_off = QPoint()
        self._last_gp_x = self._last_gp_y = None
        self._trailing = Inertia(), Inertia(), Inertia()
        self._pull_x = self._pull_y = 0.
        self._sway_target = 0.0
        self._hover_since = None
        self._hover_fired = False
        self._menu = None
        self._tray_init()
        self._place(cfg)
        self._home = self.pos()
        self._frame = QTimer(self)
        self._frame.timeout.connect(self._tick_frame)
        self._frame.start(16)
        self._hit = QTimer(self)
        self._hit.timeout.connect(self._tick_hit)
        self._hit.start(30)
        if enable_assistant:
            from .assistant import AssistantController
            self.assistant = AssistantController(self, database=assistant_database, parent=self)
            self.assistant.attach_windows()
            self.assistant.changed.connect(self._update_assistant_status)
            self.assistant.shortcuts_changed.connect(self._refresh_shortcut_menu)
            self._refresh_shortcut_menu()

    def _refresh_shortcut_menu(self):
        previous = self.tray.contextMenu()
        self.tray.setContextMenu(self._tray_menu())
        if previous is not None:
            previous.deleteLater()
        self._update_assistant_status()

    def _open_shortcut(self, shortcut_id):
        try:
            self.assistant.open_shortcut(shortcut_id)
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, "无法打开快捷工具", str(error))

    def _update_assistant_status(self):
        if hasattr(self, "tray"):
            self.tray.setToolTip(self.assistant.tray_status())
        tray_menu = self.tray.contextMenu() if hasattr(self, "tray") else None
        for menu in (tray_menu, self._menu):
            if menu is not None and menu.isVisible() and hasattr(menu, "dnd_action"):
                self._sync_menu(menu)

    def _sync_menu(self, menu):
        count = len(self.assistant.pending_notifications())
        menu.assistant_action.setText(f"KEI 助手（{count} 项待处理）" if count else "KEI 助手")
        manual = self.assistant.settings.get("dnd", False)
        effective = self.assistant.policy.is_dnd()
        menu.dnd_action.setChecked(manual)
        menu.dnd_action.setText("手动勿扰 · 已开启" if manual else
                                "手动勿扰 · 自动勿扰中" if effective else "手动勿扰")
        snapshot = self.assistant.focus_snapshot()
        menu.quick_focus.setEnabled(not snapshot or snapshot.get("state") not in ("running", "paused"))

    def _quick_focus(self, minutes, kind):
        try:
            self.assistant.start_focus(minutes, kind)
        except ValueError as error:
            QMessageBox.warning(self, "无法开始计时", str(error))

    def _apply_size(self):
        self.setFixedSize(*self.scene.size_for(self.s))

    def _place(self, cfg):
        if cfg.get("x") is not None and cfg.get("y") is not None:
            self.move(int(cfg["x"]), int(cfg["y"]))
        else:
            g = self.screen().availableGeometry()
            self.move(g.right() - self.width() - 30, g.bottom() - self.height() + 2)

    def _save_cfg(self, *, placement=True):
        if placement:
            self._home = self.pos()
        config.save({"x": self._home.x(), "y": self._home.y(), "scale": self.s})

    def _display_setting(self, key, value):
        config.save({key:value})
        if key=="card_mode":
            self.card_mode = value
        elif key=="idle_v3":
            self.scene.idle_v3 = value
            self.state["natural_idle"] = value
            self.update()
        else:
            self.state[key] = value
            if not value:
                if self._walk:
                    self.behaviors.stop_animation()
                    self._walk = None
                self.move(self._home)

    def _follow(self, now):
        elapsed = now-self._last_tick
        dt = min(.1, max(0.,elapsed))
        self._last_tick = now
        st = self.state
        point = self.mapFromGlobal(QCursor.pos())
        dx = point.x()-223*self.s
        dy = point.y()-BUBBLE_BAND-246*self.s
        factor = min(1.,max(0.,(460-math.hypot(dx,dy))/150))
        if st.get("quiet") or st.get("dragging") or st.get("focus_quiet"):
            factor = 0.
        x,y = st.get("gaze",(0.,0.))
        speed = 1-math.exp(-dt*16)
        x += (factor*math.tanh(dx/90)-x)*speed
        y += (factor*math.tanh(dy/100)-y)*speed
        st["gaze"] = x,y
        last_head = st.get("head_track",0.)
        st["head_track"] = last_head+(x-last_head)*(1-math.exp(-dt*5))
        last = st.get("focus_weight",0.)
        st["focus_weight"] = last+(float(st["focus_quiet"])-last)*(1-math.exp(-dt*7))
        if st["focus_weight"]<.001:
            st["focus_weight"]=0.
        st["sway"] += (self._sway_target-st["sway"])*(1-math.exp(-dt*16))
        self._sway_target *= math.exp(-dt*6)
        st["drag_lag"] = self._trailing[0].step(elapsed,self._pull_x*.14)
        st["vertical_lag"] = self._trailing[1].step(elapsed,self._pull_y*.14)
        st["turn_lag"] = self._trailing[2].step(elapsed,12*(st["head_track"]-last_head))
        self._pull_x = self._pull_y = 0.

    def _walk_step(self, now):
        st = self.state
        action = st.get("animation")
        if not action or action["clip"]!="walk" or self.behaviors.animation_previewing:
            self._walk = None
            st.pop("walk_path",None)
            st["direction"] = 1
            return
        if st.get("quiet") or not st.get("wander"):
            self.behaviors.stop_animation()
            self._walk = None
            return
        if not self._walk or self._walk[0] is not action:
            screens=[s.availableGeometry() for s in QApplication.screens()]
            span=corridor(screens,self.x(),self.y()+BUBBLE_BAND,round(446*self.s),round(PET_H*self.s))
            if not span:
                screen=self.screen().availableGeometry()
                span=screen.left(),screen.right()+1-round(446*self.s)
            left,right=span
            direction = 1 if self.x() <= (left+right)/2 else -1
            if self.x()!=self._home.x():
                direction = 1 if self.x()<self._home.x() else -1
            target = self._home.x() if self.x()!=self._home.x() else self.x()+round(direction*(812 if self.scene.idle_v3 else 435)*self.s)
            if not left<=self.x()<=right:
                self.behaviors.stop_animation()
                return
            self._walk = action,self.x(),max(left,min(target,right))
            st["direction"] = direction
            st["walk_path"]=abs(self._walk[2]-self._walk[1])/self.s
        _,start,end = self._walk
        u = min(1.,max(0.,(now-action["t0"])/self.scene.animations["walk"].duration))
        q=travel(u) if self.scene.idle_v3 else u*u*(3-2*u)
        self.move(round(start+(end-start)*q), self.y())

    def paintEvent(self, _):
        now = time.monotonic()
        pose = Pose(now,self.state,self.scene.animations)
        if self._pose and self._pose.name!=pose.name:
            self._transition = (self._pose,now,.085 if pose.name in ("drag","land") else .155)
        if self._transition:
            previous,start,duration = self._transition
            if now-start<duration:
                pose.ease_from(previous,(now-start)/duration)
            else:
                self._transition = None
        self._pose = pose
        frame = self.scene.sample(now, self.state, self.s, pose=pose)
        painter = QPainter(self)
        try:
            painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
            frame.paint(painter)
        finally:
            painter.end()
        self.displayed_character_frame = frame

    def _dispatch(self, events):
        for event, payload in events:
            if event == "drag_start":
                self._reset_hover()
            elif event == "drag_move":
                gp = QPoint(*map(round, payload["position"]))
                self.move(gp - self._grab_off)
                if self._last_gp_x is not None:
                    dx = gp.x() - self._last_gp_x
                    self._pull_x += dx
                    self._pull_y += gp.y() - self._last_gp_y
                    self._sway_target = max(-8.0, min(8.0, self._sway_target + dx * 0.12))
                self._last_gp_x, self._last_gp_y = gp.x(), gp.y()
                continue
            elif event == "drag_end":
                self._save_cfg()
            if event == "hover" and hasattr(self, "assistant") and self.assistant.policy.is_dnd():
                continue
            self.bus.emit(event, **payload)
            if hasattr(self, "assistant"):
                self.assistant.pointer_event(event, payload.get("region"))

    def _tick_frame(self):
        if not self.isVisible():
            return
        now = time.monotonic()
        self._dispatch(self.gestures.tick(now))
        if hasattr(self,"assistant"):
            self.state["voice_level"] = self.assistant.audio.mouth_level()
            self.state["quiet"] = self.assistant._dnd
        if self.state.get("quiet") and not self.behaviors.animation_previewing:
            self.behaviors.stop_animation()
        self.behaviors.tick(now)
        self._follow(now)
        self._walk_step(now)
        self.reaction_card.sync(self.bubbles.active, now, self.s)
        active = any(self.state.get(key) for key in ("animation","pressed","reaction","voice_level","idle_action","observation"))
        if self.state.get("battery_saver"):
            interval = 33 if active else 67
        else:
            interval = 16 if active else 34
        if self._frame.interval()!=interval:
            self._frame.setInterval(interval)
        self.update()

    def _region(self, gp):
        frame = self.displayed_character_frame
        return frame.hit_region(QPointF(self.mapFromGlobal(gp))) if frame is not None else None

    def _over_pet(self, gp):
        return self._region(gp) is not None

    def _reset_hover(self):
        self._hover_since = None
        self._hover_fired = False

    def _tick_hit(self):
        if not self.isVisible():
            return
        now = time.monotonic()
        region = self._region(QCursor.pos())
        want = region is not None or self.gestures.pressed
        if want != self._passthrough:
            self._hwnd = int(self.winId())
            set_click_through(self._hwnd, not want)
            self._passthrough = want
            self.setCursor(Qt.PointingHandCursor if want else Qt.ArrowCursor)
        menu_open = self._menu is not None and self._menu.isVisible()
        if region == "head" and not self.gestures.pressed and not menu_open:
            if self._hover_since is None:
                self._hover_since = now
            elif not self._hover_fired and now - self._hover_since >= 1.5:
                self._hover_fired = True
                if not hasattr(self, "assistant") or not self.assistant.policy.is_dnd():
                    self.bus.emit("hover", region="head", now=now)
                    if hasattr(self, "assistant"):
                        self.assistant.pointer_event("hover")
        else:
            self._reset_hover()

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        gp = event.globalPosition().toPoint()
        region = self._region(gp)
        if region is None:
            return
        self._reset_hover()
        self._grab_off = gp - self.pos()
        self._last_gp_x, self._last_gp_y = gp.x(), gp.y()
        self._dispatch(self.gestures.press((gp.x(), gp.y()), region=region))

    def mouseMoveEvent(self, event):
        if self.gestures.pressed and event.buttons() & Qt.LeftButton:
            gp = event.globalPosition().toPoint()
            self._dispatch(self.gestures.move((gp.x(), gp.y())))

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._dispatch(self.gestures.release())

    def mouseDoubleClickEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        gp = event.globalPosition().toPoint()
        region = self._region(gp)
        if region is not None:
            self._grab_off = gp - self.pos()
            self._last_gp_x, self._last_gp_y = gp.x(), gp.y()
            self._dispatch(self.gestures.double_click((gp.x(), gp.y()), region=region))

    def wheelEvent(self, event):
        if self.gestures.pressed:
            return
        delta = event.angleDelta().y()
        if not delta:
            return
        if self._walk:
            self.behaviors.stop_animation()
            self._walk = None
        old_feet = BUBBLE_BAND + PET_H * self.s
        self.s = max(0.25, min(1.6, self.s * (1.12 if delta > 0 else 1 / 1.12)))
        self._apply_size()
        dy = round(old_feet - BUBBLE_BAND - PET_H * self.s)
        self.move(self.x(), self.y()+dy)
        self._home += QPoint(0,dy)
        self._save_cfg(placement=False)

    def event(self, event):
        if event.type() == QEvent.UngrabMouse and hasattr(self, "gestures"):
            if self.gestures.pressed:
                self._dispatch(self.gestures.cancel())
        return super().event(event)

    def hideEvent(self, event):
        self._pose = self._transition = None
        self.displayed_character_frame = None
        if hasattr(self, "gestures"):
            self._dispatch(self.gestures.cancel())
            self._reset_hover()
        if hasattr(self, "reaction_card"):
            self.reaction_card.hide()
        super().hideEvent(event)

    def contextMenuEvent(self, event):
        self._dispatch(self.gestures.cancel())
        if self._menu is not None:
            self._menu.close()
            self._menu.deleteLater()
        self._menu = self._tray_menu()
        self._menu.popup(event.globalPos())

    def _tray_init(self):
        self.tray = QSystemTrayIcon(brand_icon(), self)
        self.tray.setToolTip("KEI · 凯伊桌宠")
        self.tray.setContextMenu(self._tray_menu())
        self.tray.activated.connect(
            lambda reason: self.setVisible(not self.isVisible())
            if reason == QSystemTrayIcon.ActivationReason.DoubleClick else None)
        self.tray.show()

    def _tray_menu(self):
        menu = QMenu(self)
        def update_theme():
            settings = self.assistant.settings if hasattr(self, "assistant") else {}
            dark = resolved_dark(settings.get("assistant_theme", "system"))
            if menu.property("darkTheme") != dark:
                apply_theme(menu, dark)
                t = colors(menu)
                for action in menu.actions():
                    if action.data():
                        action.setIcon(icon(action.data(), t["accent"], 17))

        menu.aboutToShow.connect(update_theme)
        if hasattr(self, "assistant"):
            menu.assistant_action = menu.addAction("KEI 助手", lambda: self.assistant.open_panel())
            menu.assistant_action.setData("halo")
            menu.quick_focus = menu.addMenu("快速专注")
            menu.quick_focus.menuAction().setData("focus")
            menu.quick_focus.addAction("专注 25 分钟", lambda: self._quick_focus(25, "focus"))
            menu.quick_focus.addAction("休息 5 分钟", lambda: self._quick_focus(5, "break"))
            menu.addAction("陪伴对话", lambda: self.assistant.open_panel("陪伴对话")).setData("chat")
            interaction = menu.addMenu("互动")
            interaction.menuAction().setData("gift")
            interaction.addAction("喂食与照顾", lambda: self.assistant.open_interaction("care"))
            interaction.addAction("礼物图鉴", lambda: self.assistant.open_interaction("gifts"))
            interaction.addAction("小游戏", lambda: self.assistant.open_interaction("games"))
            shortcuts = menu.addMenu("快捷工具")
            shortcuts.menuAction().setData("tools")
            shortcuts.addAction("管理快捷工具", lambda: self.assistant.open_panel("快捷工具"))
            entries = self.assistant.shortcuts_list()
            if entries:
                shortcuts.addSeparator()
            for entry in entries:
                action = shortcuts.addAction(entry["name"].replace("&", "&&"))
                action.triggered.connect(lambda checked=False, sid=entry["id"]: self._open_shortcut(sid))
            menu.addSeparator()
            menu.dnd_action = menu.addAction("手动勿扰")
            menu.dnd_action.setCheckable(True)
            menu.dnd_action.triggered.connect(lambda enabled: self.assistant.update_settings({"dnd": enabled}))
            menu.addAction("停止语音", self.assistant.stop_audio).setData("sound")
            menu.addSeparator()
            self._sync_menu(menu)
            menu.aboutToShow.connect(lambda: self._sync_menu(menu))
        expressions = menu.addMenu("原立绘表情")
        for kind, label in LABELS.items():
            action = expressions.addAction(label)
            action.triggered.connect(lambda checked=False, k=kind: self._preview(k))
        expressions.addSeparator()
        expressions.addAction("恢复默认", self._restore_default)
        faces_menu = menu.addMenu("角色表情")
        for key,label in TITLES.items():
            item = faces_menu.addAction(label)
            item.triggered.connect(lambda checked=False, k=key: self._face_preview(k))
        menu.addAction("动作工作台",self._inspect_motion)
        animations = menu.addMenu("动作预览")
        groups = {}
        for i,name in enumerate(self.scene.animations):
            clip = self.scene.animations[name]
            if len(self.scene.animations)>24:
                group = i//10
                if group not in groups:
                    groups[group] = animations.addMenu(("日常与互动","陪伴与生活","回应与情绪","活动与彩蛋","表情与休息","日常补充")[group])
                action = groups[group].addAction(clip.label)
            else:
                action = animations.addAction(clip.label)
            action.triggered.connect(
                lambda checked=False, clip_name=name: self._preview_animation(clip_name))
        if len(self.scene.animations):
            animations.addSeparator()
        animations.addAction("恢复普通待机", self._restore_default)
        display = menu.addMenu("显示与位置")
        self._display_menu(display)
        display.addAction("显示 / 隐藏桌宠", lambda: self.setVisible(not self.isVisible()))
        display.addAction("重置位置", self._reset_pos)
        menu.addSeparator()
        menu.addAction("退出桌宠", self._quit)
        update_theme()
        return menu

    def _inspect_motion(self):
        if self.studio is None:
            from .motion_studio import MotionStudio
            self.studio = MotionStudio(self.scene)
        self.studio.showNormal()
        self.studio.raise_()
        self.studio.activateWindow()

    def _display_menu(self, menu):
        idle = menu.addAction("新版待机与姿势（4.0）")
        idle.setCheckable(True)
        idle.triggered.connect(lambda enabled:self._display_setting("idle_v3",enabled))
        saver = menu.addAction("节能模式（待机 15 帧）")
        saver.setCheckable(True)
        saver.triggered.connect(lambda enabled:self._display_setting("battery_saver",enabled))
        walk = menu.addAction("允许自主散步")
        walk.setCheckable(True)
        walk.triggered.connect(lambda enabled:self._display_setting("wander",enabled))
        cards = menu.addMenu("反应卡片")
        group = QActionGroup(cards)
        for key,label in (("text","简短气泡"),("full","完整图文"),("off","关闭")):
            option = cards.addAction(label)
            option.setCheckable(True)
            option.setData(key)
            group.addAction(option)
            option.triggered.connect(lambda checked=False,k=key:self._display_setting("card_mode",k))
        def refresh():
            idle.setChecked(self.scene.idle_v3 and not self.scene.idle_error)
            idle.setEnabled(not self.scene.idle_error)
            if self.scene.idle_error:
                idle.setText("新版待机资源缺失，当前使用 2.4")
            saver.setChecked(self.state["battery_saver"])
            walk.setChecked(self.state["wander"])
            for option in group.actions():
                option.setChecked(option.data()==self.card_mode)
        refresh()
        menu.aboutToShow.connect(refresh)

    def _face_preview(self,key):
        self._restore_default()
        self.state["face_override"]=key
        self.state["expression_until"]=time.monotonic()+5
        self.behaviors.previewing=True
        self.show()
        self.update()

    def _preview(self, kind):
        self._dispatch(self.gestures.cancel())
        self.behaviors.preview(kind)
        if hasattr(self, "assistant"):
            self.assistant.audio.respond(self.bubbles.active, kind)
            self.assistant._last_reaction = self.bubbles.active
        self.show()
        self.reaction_card.sync(self.bubbles.active, time.monotonic(), self.s)
        self.update()

    def _preview_animation(self, name):
        self._dispatch(self.gestures.cancel())
        self.behaviors.preview_animation(name)
        self.show()
        self.update()

    def _restore_default(self):
        self.behaviors.restore_default()
        if hasattr(self, "assistant"):
            self.assistant.stop_audio()
        self.reaction_card.sync(None, time.monotonic(), self.s)
        self.update()

    def _reset_pos(self):
        self.behaviors.stop_animation()
        self._walk=None
        self._place({"x": None, "y": None})
        self._save_cfg()

    def _quit(self):
        self._save_cfg(placement=False)
        if hasattr(self, "assistant"):
            self.assistant.shutdown()
        self.tray.hide()
        QApplication.instance().quit()
