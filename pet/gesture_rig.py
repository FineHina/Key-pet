"""Three V3.2 key poses. Coordinates in the source art, then the V3 stage."""
from dataclasses import dataclass
from functools import lru_cache
from math import sin

from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage, QTransform

from .art_poses import GROUND, ROOT
from . import life, faces
from .character_renderer import BUBBLE_BAND, PET_H, PET_W, CharacterFrame, CharacterLayer
from .idle_rig import RATIO, SOLE, load_idle, pivot, place, register, sample_idle
from .motion.director import observation


@dataclass(frozen=True)
class Key:
    sole: int
    size: float
    axis: int
    joint: tuple
    ring: tuple


# Sole is the bottom, exclusive. Head rotates around neck or finger contact.
KEYS = {
    "delight": Key(1345, .991, 564, (569,578), (553, 17,-3)),
    "inspect": Key(1369, .956, 552, (585,615), (701, 34,13)),
    "think": Key(1346, .99, 574, (550,550), (468, 16,-10)),
}
ART = ROOT/"gestures"


@lru_cache(maxsize=3)
def layers_for(key):
    layers = {}
    for part in (("head","body") if key=="delight" else ("head","body","blink")):
        path = ART/"parts"/f"{key}-{part}.png"
        img = QImage(str(path))
        if not img.hasAlphaChannel() or img.size().toTuple() != (1122,1402):
            raise ValueError(f"请检查姿势图层 {path.name}")
        register(layers, part, img)
    layers["halo"] = load_idle()["halo"]
    return layers


def select(p, state):
    if p.mood in ("angry","dark_angry","cry") or p.drag:
        return None
    if p.name in KEYS:
        # Keep explicit expression overrides in the legacy pose inspector usable.
        expression = state.get("expression", "default")
        if state.get("animation") and expression != "default":
            if p.name != "delight" or expression != "happy":
                return None
        return p.name, p.k
    if not p.name and not p.work:
        weight = observation(p.t,state)
        if weight:
            return "inspect", weight
        if p.mood == "happy":
            return "delight", 1.
    return None


def sample(key, amount, p, scale, *, still=False, living=False):
    living = living and not still
    if not still and amount<.12:
        return sample_idle(p,scale,living=living)
    spec = KEYS[key]
    parts = layers_for(key)
    t = p.t
    motion = 0. if still else 1.
    stage = (QTransform().translate(PET_W*scale/2,BUBBLE_BAND+SOLE*scale)
             .scale(RATIO*scale,RATIO*scale).translate(-576,-GROUND))
    lift = 0.
    if key=="delight":
        lift = 74*p.jump
        tilt = .85*sin(6.8*t)
        dip = 3.1*sin(8*t)
    elif key=="inspect":
        tilt = 1.15*sin(2.3*t) + .55*p.track
        dip = 1.8*sin(t*2.7) + 1.2*p.gy
    else:
        tilt = .9*sin(1.87*t)
        dip = .65*sin(2.1*t-.7)
    hair = life.split(key) if living else {}
    if hair:
        parts = {**parts,**hair}
    if living:
        dip -= 2.4*life.breath(t,key,.12)
        tilt += .19*life.breath(t,key)
    body = place(576-spec.axis*spec.size,GROUND-spec.sole*spec.size-lift*motion,spec.size)
    head = pivot(*spec.joint,tilt*motion,dy=dip*motion)*body
    # Match the independent halo's scale exactly across all three heads.
    rx,ry,angle = spec.ring
    x,y = head.map(float(rx),float(ry))
    halo = place(-209,-238,.475)*QTransform().rotate(
        angle+motion*(tilt+1.15*sin(t*1.9)))
    halo *= QTransform().translate(x,y+motion*6*sin(2.1*t-.4))
    if living:
        a,dx,dy = life.halo(p,key)
        halo = place(-209,-238,.475)*QTransform().rotate(angle+tilt+a)
        halo *= QTransform().translate(x+dx,y+dy)
    layers = []

    def draw(part, transform, region, name):
        image,alpha,rect = parts[part]
        layers.append(CharacterLayer(image,alpha,transform*stage,region,rect=rect,name=name))

    draw("halo",halo,"halo","halo")
    if hair:
        life.hair_layers(draw,key,p,head)
    draw(key if hair else "head",head,"head","head")
    if key!="delight" and (faces.blink(p) if p.v4 else p.closure>.38) and not still:
        draw("blink",head,"head","closed")
    if p.v4:
        faces.act(layers,key,p,head*stage)
    draw("body",body,"body",key)
    return CharacterFrame(tuple(layers),QRectF(0,BUBBLE_BAND,PET_W*scale,PET_H*scale),
                          detail_scale=2.)
