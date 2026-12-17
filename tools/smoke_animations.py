"""Exercise the desktop window, studio, interactions and cleanup without touching live data."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFontDatabase
from pet import config
from pet.window import PetWindow

app=QApplication([])
app.setQuitOnLastWindowClosed(False)
QFontDatabase.addApplicationFont("C:/Windows/Fonts/msyh.ttc")
with TemporaryDirectory() as tmp, patch.object(config,"PATH",str(Path(tmp)/"config.json")), \
        patch("pet.window.QSystemTrayIcon.show"):
    config.save({"mute":True,"x":20,"y":20})
    window=PetWindow(assistant_database=Path(tmp)/"assistant.sqlite3")
    window._hit.stop()
    window.show()
    window.assistant.play_startup_greeting()
    app.processEvents()
    origin=window.pos()
    window._inspect_motion()
    studio=window.studio
    studio.running(False)
    for i,key in enumerate(window.scene.animations):
        window._preview_animation(key)
        window._tick_frame()
        window.repaint()
        studio.actions.setCurrentIndex(i)
        studio.step(1)
        studio.slider.setValue(studio.slider.maximum()//2)
        app.processEvents()
        assert studio.canvas.frame and window.displayed_character_frame
        assert origin==window.pos()
    studio.actions.setCurrentIndex(12)
    studio.face.setCurrentIndex(1)
    studio.slider.setValue(3250)
    studio.dark.setChecked(True)
    app.processEvents()
    if "--screenshot" in sys.argv:
        output = Path(__file__).resolve().parents[1] / "assets/previews"
        output.mkdir(exist_ok=True)
        assert studio.grab().save(str(output / "studio.png"))
    studio.close()
    assert not studio.timer.isActive()
    window._restore_default()
    for mode in ("text","off","full"):
        window._display_setting("card_mode",mode)
        window._preview("smile")
        assert window.reaction_card.isVisible()==(mode!="off")
        if mode=="full":
            assert not window.reaction_card.image.isNull()
    window._restore_default()
    for item in ("milk_tea_hot","milk_tea_cold","cake","rest"):
        window.assistant.care_for_key(item)
        reaction=window.state["reaction"]
        assert reaction.get("item",reaction["kind"])==("relax" if item=="rest" else item)
    window._display_setting("wander",True)
    window.behaviors.start_animation("walk",0)
    window._walk_step(2.6)
    assert window.pos()!=origin
    window._save_cfg(placement=False)
    assert config.load()["x"]==origin.x()
    window._display_setting("wander",False)
    assert window.pos()==origin
    window.hide()
    window.assistant.shutdown()
    print("OK",studio.actions.count(),"motions, studio, card modes, food and walking")