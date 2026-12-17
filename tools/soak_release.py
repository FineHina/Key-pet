"""Wall-clock soak of the offscreen renderer. No pointer, sound or user data."""
import json
import os
from pathlib import Path
import random
import sys
import time
import ctypes
from ctypes import wintypes
from datetime import datetime

os.environ["QT_QPA_PLATFORM"]="offscreen"
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from tools.preview_idle import sheet
from pet.behaviors import Behaviors
from pet.bubbles import BubbleManager
from pet.scene import PetScene
from pet.character_renderer import image_alpha


def resident():
    # PROCESS_MEMORY_COUNTERS, including the two leading DWORD values.
    class Counters(ctypes.Structure):
        _fields_=[("size",wintypes.DWORD),("faults",wintypes.DWORD),
                  ("peak",ctypes.c_size_t),("current",ctypes.c_size_t),
                  ("other",ctypes.c_size_t*6)]
    m=Counters()
    m.size=ctypes.sizeof(m)
    if ctypes.windll.psapi.GetProcessMemoryInfo(wintypes.HANDLE(-1),ctypes.byref(m),m.size):
        return round(m.current/1048576,2)


def run(directory,hours=24.):
    directory.mkdir(exist_ok=True,parents=True)
    start=time.monotonic()
    app=QApplication([])
    s=PetScene()
    s.idle_v3=True
    state={"natural_idle":True}
    actor=Behaviors(state,BubbleManager(),clock=time.monotonic,rng=random.Random(17),
                    animation_clips=s.animations.metadata)
    frames=0
    report=directory/"status.jsonl"
    with report.open("x",encoding="utf8") as f:
        def record(stage):
            row=dict(stage=stage,at=datetime.now().isoformat(timespec="seconds"),pid=os.getpid(),
                     seconds=round(time.monotonic()-start,2),frames=frames,working_MiB=resident())
            print(json.dumps(row),file=f,flush=True)
        record("start")
        last_report=start
        checkpoint=False
        try:
            while True:
                now=time.monotonic()
                if (directory/"STOP").exists():
                    record("stopped")
                    break
                if now-start>=8*3600 and not checkpoint:
                    record("8h")
                    checkpoint=True
                if now-start>=hours*3600:
                    record("finished")
                    break
                actor.tick(now)
                img=sheet(s,[(now,state)],192,clear=True)
                if (image_alpha(img).max()<235 or s.idle_error or s.gesture_errors
                        or s.joint_errors or s.release_errors):
                    raise RuntimeError("missing frame")
                app.processEvents()
                frames+=1
                if now-last_report>=300 or frames in (1,12,60):
                    record("running")
                    last_report=now
                # Low-load cadence. Never queue missed paints across OS suspend.
                time.sleep(max(.01,.25-(time.monotonic()-now)))
        except Exception:
            record("failed")
            raise


if __name__=="__main__":
    run(Path(sys.argv[1]),float(sys.argv[2]) if len(sys.argv)>2 else 24.)
