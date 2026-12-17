"""Exercise a transparent PetWindow with isolated settings, no assistant or tray."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication
from pet import config
from pet.window import PetWindow

def main():
    app=QApplication.instance() or QApplication([])
    with TemporaryDirectory() as tmp, patch.object(config,"PATH",str(Path(tmp)/"config.json")), \
            patch("pet.window.QSystemTrayIcon.show"):
        config.save({"mute":True,"x":32,"y":32,"scale":.42})
        pet=PetWindow(enable_assistant=False)
        pet._hit.stop()
        pet._frame.stop()
        try:
            # Real window-system surface, without stealing focus or obscuring work.
            pet.setWindowOpacity(0.)
            pet.show()
            app.processEvents()
            pet._preview_animation("comb")
            def draw():
                pet._tick_frame()
                pet.repaint()
                app.processEvents()
                return {l.name for l in pet.displayed_character_frame.layers}
            pet.state["animation"]["t0"]=time.monotonic()-1.
            assert "brush" in draw()
            pet._grab_off=QPoint(0,0)
            pet._last_gp_x,pet._last_gp_y=32,32
            pet._dispatch([("drag_start",{"now":time.monotonic(),"region":"head"})])
            for i in range(1,13):
                pet._dispatch([("drag_move",{"position":(32+8*i,32+4*i)})])
                time.sleep(.016)
                assert "tips-l" in draw()
            assert pet.state["drag_lag"]>.15 and pet.state["vertical_lag"]>.07
            pet._dispatch([("drag_end",{"now":time.monotonic()})])
            start=time.monotonic()
            while time.monotonic()-start<1.4:
                draw()
                time.sleep(.016)
            assert "forelock" in draw() and abs(pet.state["drag_lag"])<.003
            assert not (pet.scene.idle_error or pet.scene.gesture_errors or pet.scene.joint_errors)
            print("OK",app.platformName(),"window, grooming, two-axis drag, landing, recovery")
        finally:
            pet.hide()
            pet.tray.hide()
            pet.deleteLater()
            app.processEvents()


if __name__=="__main__":
    main()