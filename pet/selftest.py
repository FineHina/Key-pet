"""No user settings, lock, rewards or speech during packaged verification."""
from pathlib import Path
from tempfile import TemporaryDirectory
from PySide6.QtGui import QImage,QPainter
from . import config
from .scene import PetScene
from .audio import VoiceLibrary
from .storage import Storage
from .faces import TITLES
from .character_art import brand_icon


def verify(app):
    with TemporaryDirectory() as tmp:
        config.PATH=str(Path(tmp)/"config.json")
        config.save({"mute":True})
        if not config.load()["mute"] or brand_icon().isNull():
            raise RuntimeError("config or icon")
        db=Storage(Path(tmp)/"check.sqlite3")
        db.conn.close()
        voices=VoiceLibrary()
        if not voices.sources or any(not (voices.root/entry["file"]).is_file()
                                     for entry in voices.sources.values()):
            raise RuntimeError("missing voice")
        scene=PetScene()
        scene.idle_v3=True
        target=QImage(*scene.size_for(.42),QImage.Format_ARGB32_Premultiplied)
        for key in scene.animations:
            for u in (.02,.075,.26,.5,.8):
                state={"animation":{"clip":key,"t0":0.}}
                frame=scene.sample(scene.animations[key].duration*u,state,.42)
                if any(l.name=="bangs" for l in frame.layers):
                    raise RuntimeError("unexpected fallback "+key)
                target.fill(0)
                with QPainter(target) as painter:
                    frame.paint(painter)
        for k in TITLES:
            scene.sample(1.,{"face_override":k},.42)
        if scene.idle_error or scene.gesture_errors or scene.joint_errors or scene.release_errors:
            raise RuntimeError("partial atlas")
        scene.idle_v3=False
        scene.sample(.4,{},.42)


        # Exercise imports reached only after constructing the assistant and studio.
        from PySide6.QtWidgets import QSystemTrayIcon
        from .window import PetWindow
        from .motion_studio import MotionStudio
        show=QSystemTrayIcon.show
        try:
            QSystemTrayIcon.show=lambda *_:None
            window=PetWindow(assistant_database=Path(tmp)/"assistant.sqlite3")
        finally:
            QSystemTrayIcon.show=show
        try:
            window._hit.stop()
            window._frame.stop()
            window.assistant.timer.stop()
            window.assistant.panel.refresh()
            studio=MotionStudio(window.scene)
            studio.running(False)
            if studio.face.count()!=24 or studio.actions.count()!=len(scene.animations):
                raise RuntimeError("studio catalogue")
            studio.close()
        finally:
            window.assistant.shutdown()
            window.tray.hide()
            window.deleteLater()
            app.processEvents()
