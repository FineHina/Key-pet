"""Measure real rendered edges, plus clock behaviour on a simulated day."""
from pathlib import Path
import os
import sys
import random
import csv
import json
import time
import tracemalloc
import gc
import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from tools.preview_idle import sheet
from pet.scene import PetScene
from pet.behaviors import Behaviors
from pet.bubbles import BubbleManager
from pet.faces import ART
from pet.character_renderer import image_alpha

OUT=ART/"proofs"


def edges(scene):
    results=[]
    for h in (96,128,192,256,384,512):
        count=0
        times=[]
        for key in scene.animations:
            for u in (.016,.067,.16,.27,.375,.5,.66,.83,.96):
                st={"animation":{"clip":key,"t0":0}}
                t=u*scene.animations[key].duration
                before=time.perf_counter()
                img=sheet(scene,[(t,st)],h,clear=True)
                times.append((time.perf_counter()-before)*1000)
                a=image_alpha(img)
                assert a.max()>=240,(key,u,h)
                if any(row.max()>9 for row in (a[0],a[-1],a[:,0],a[:,-1])):
                    print("edge",key,u,h)
                    count+=1
        results.append([h,len(times),count,round(float(np.median(times)),3),round(float(np.percentile(times,95)),3)])
        print(results[-1],flush=True)
    with (OUT/"sizes.csv").open("w",newline="",encoding="utf-8-sig") as f:
        csv.writer(f).writerows([["高度","帧数","触边帧","离屏绘制中位数毫秒","离屏绘制P95毫秒"],*results])
    assert not sum(row[2] for row in results)


def soak(scene):
    st={"natural_idle":True}
    actor=Behaviors(st,BubbleManager(),clock=lambda:0.,rng=random.Random(913),
                    animation_clips=scene.animations.metadata)
    counts={}
    checkpoints=[]
    # Sample the clock four times per second, rendering a frame every 30 s.
    for i in range(24*3600*4+1):
        t=i/4
        actor.tick(t)
        if i%120==0:
            frame=sheet(scene,[(t,st)],128,clear=True)
            assert image_alpha(frame).max()>240
        event=st["animation"] or st["idle_action"]
        if event and event["t0"]==t:
            key=event.get("clip",event.get("kind"))
            counts[key]=counts.get(key,0)+1
        if i in (8*3600*4,24*3600*4):
            checkpoints.append({"simulated_hours":t/3600,"events":sum(counts.values()),"samples":i//120+1})
    (OUT/"clock.json").write_text(json.dumps(dict(tick_hz=4,real_time=False,checkpoints=checkpoints,counts=counts),
                                             indent=2),encoding="utf8")
    print(checkpoints,flush=True)
    assert counts.get("doze") and counts.get("sleep")


if __name__=="__main__":
    app=QApplication([])
    scene=PetScene()
    scene.idle_v3=True
    OUT.mkdir(exist_ok=True)
    edges(scene)
    soak(scene)
    assert not (scene.idle_error or scene.gesture_errors or scene.joint_errors or scene.release_errors)
