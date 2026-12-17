"""Painted action cels, registered to the V3 sole line and shared SVG halo."""
from functools import lru_cache
from math import sin

from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage, QPainterPath, QTransform

from .art_poses import GROUND, ROOT
from . import joint_rig, life, faces
from .character_renderer import BUBBLE_BAND, PET_H, PET_W, CharacterFrame, CharacterLayer
from .gesture_rig import Key, KEYS, select as earlier_action, sample as earlier_frame
from .idle_rig import RATIO, SOLE, load_idle, pivot, place, register, sample_idle
from .motion.director import ease

ART = ROOT / "ensemble"
# Exclusive bottom, uniform registration scale, weight axis, waist pivot, crown.
POSES = {
    "wave": Key(1341, 1., 586, (576,817), (582,14,0)),
    "blush": Key(1386, .963, 571, (576,817), (507,14,-7)),
    "angry": Key(1374, .975, 561, (566,877), (564,13,0)),
    "yawn": Key(1344, .995, 582, (580,817), (516,14,-7)),
    "relax": Key(1374, .969, 560, (575,778), (565,8,0)),
    "work": Key(1370, .978, 565, (580,880), (601,16,4)),
    "sleep": Key(1369, .971, 561, (600,852), (730,34,15)),
    "lift": Key(1315, .976, 562, (536,138), (538,14,-3)),
    "prepare": Key(1342, .984, 579, (577,948), (570,14,0)),
}
OVERLAYS = {"wave":("wave","middle"), "work":("tap",), "yawn":("rub",),
            "relax":("swing",), "lift":("kick",)}
BLINK = {"wave","work","relax","blush","angry","lift"}


@lru_cache(maxsize=14)
def layers_for(key, joints=False):
    layers = {}
    names = ["upper","lower"]
    if key in BLINK:
        names.append("closed")
    if key in OVERLAYS and not joints:
        names.extend(OVERLAYS[key])
    if joints:
        names.remove("lower" if key in joint_rig.LEGS else "upper")
        if key=="wave":
            names.remove("closed")
    for name in names:
        path = ART/"parts"/f"{key}-{name}.png"
        image = QImage(str(path))
        if not image.hasAlphaChannel() or image.size().toTuple() != (1122,1402):
            raise ValueError(f"请检查动作图层 {path.name}")
        register(layers, name, image)
    layers["halo"] = load_idle()["halo"]
    return layers


@lru_cache(maxsize=9)
def head_zone(key):
    # Hit-test only. Raised hands in front of the face belong to the body.
    region = QPainterPath()
    region.addRect(0,0,1122,610 if key in ("sleep","work","relax") else 580)
    cuffs = {"wave": ((233,475,170,144),), "blush": ((408,520,132,98),(640,493,126,130)),
             "yawn": ((302,468,199,157),(684,406,212,177))}
    for rect in cuffs.get(key, ()):
        exclusion = QPainterPath()
        exclusion.addEllipse(*rect)
        region = region.subtracted(exclusion)
    return region


def select(p, state):
    if p.name == "drag":
        return "lift", 1.
    if p.name == "land":
        return "prepare", p.k
    if p.name in POSES and p.name != "prepare":
        if p.mood in ("cry","dark_angry"):
            return None
        expression = state.get("expression", "default")
        if state.get("animation") and expression not in ("default", p.name):
            return None
        return p.name, p.k
    if not p.name:
        if p.work:
            return "work", p.work
        if p.mood in ("blush","angry"):
            return p.mood, 1.
    return earlier_action(p,state)


def stage_key(key, amount, p):
    """Keep passing poses brief, independent of the hold time of a clip."""
    if p.name == "drag":
        return key
    if p.name == "land":
        return "prepare" if p.u < .46 else "idle"
    if p.duration:
        edge = min(p.u,1-p.u)*p.duration
        if edge < .034:
            return "idle"
        if edge < .135 and key != "angry":
            return "prepare"
        if key in ("work","sleep") and edge < .39:
            return "relax"
    elif p.name in ("blush","angry"):
        # The mood can outlast the reaction. Don't snap back to idle between them.
        if p.u < .075 and key == "blush":
            return "prepare"
    elif amount < .08:
        return "idle"
    elif amount < .38:
        return "relax" if key == "work" else "prepare"
    return key


def sample(key, amount, p, scale, *, still=False, articulated=True, living=False):
    living = living and articulated and not still
    frame_key = key if still else stage_key(key, amount, p)
    if articulated and not still and p.name=="land":
        frame_key = "lift" if p.u < .67 else "prepare"
    if frame_key == "idle":
        return sample_idle(p,scale,living=living)
    if frame_key in KEYS:
        return earlier_frame(frame_key,1.,p,scale,still=still,living=living)
    key = frame_key
    joints = articulated and not still and key in joint_rig.AXES
    parts = layers_for(key, joints)
    if joints:
        parts = {**parts, **joint_rig.load(key)}
    hair = life.split(key) if living else {}
    if hair:
        parts = {**parts, **hair}
    spec = POSES[key]
    t = p.t
    phase = p.phase
    breath = sin(1.86*t)
    tilt, dip = .35*sin(1.7*t), -2.5*breath
    height = 0.
    extra = None
    base = "lower"
    if key == "wave":
        tilt = .56*sin(phase*3-.4)
        swing = sin(phase*3)
        if not joints and swing < -.54:
            extra = "wave"
        elif not joints and swing < .35 and p.closure <= .38:
            extra = "middle"
    elif key == "work":
        cycle = (p.u*p.duration if p.duration and p.name=="work" else t) % 2.3
        if not joints and (.42 < cycle < .65 or .84 < cycle < 1.03):
            extra = "tap"
        dip = 2.6*sin(2.65*t) + 1.5*(extra is not None)
    elif key == "yawn":
        tilt = -.6*sin(phase*2)
        dip = 3*sin(phase*2+.33)
        if not joints and (p.u < .23 or .32 < p.u < .42 or .61 < p.u < .72 or p.u > .81):
            extra = "rub"
    elif key == "blush":
        tilt, dip = .63*sin(3.3*t), 2.5*sin(4*t)
    elif key == "angry":
        tilt, dip = .36*sin(12*t), 2.8*sin(9*t)
    elif key == "relax":
        if not joints and (p.name != "relax" or sin(phase*2) < -.25):
            base = "swing"
    elif key == "sleep":
        tilt, dip = .33*sin(1.42*t), 3.4*sin(1.42*t-.46)
    elif key == "lift":
        # Fixed point near the crown. Legs lag the pointer's horizontal pull.
        tilt = max(-5.,min(5., .46*p.sway+1.2*sin(4.4*t)))
        height = (47+5*sin(4.7*t))*(1 if p.name=="drag" else ease(p.drag))
        if joints:
            tilt,height = joint_rig.suspension(p)
        dip = 0.
        if not joints and sin(4.8*p.u if p.name=="drag" else phase*2)<-.28:
            base = "kick"
    elif key == "prepare":
        dip = 2.9*sin(phase)
    if living:
        breath = life.breath(t,key)
        tilt += .19*sin(1.24*t+.28)+.095*breath
        if key in ("relax","wave"):
            dip = -3.6*breath
        elif key=="sleep":
            tilt = .43*life.breath(t,key,.2)
            dip = -5.2*breath
        elif key=="angry":
            dip = -3.3*breath + 1.05*sin(9*t)
        elif key=="prepare":
            dip += 9*life.impact(p)
        elif key=="lift":
            tilt += .58*life.lag(p)
            dip = 3*life.impact(p)
        else:
            dip -= 1.65*breath
    if still:
        tilt = dip = height = 0.
        extra = None
        base = "lower"

    stage = (QTransform().translate(PET_W*scale/2,BUBBLE_BAND+SOLE*scale)
             .scale(RATIO*scale,RATIO*scale).translate(-576,-GROUND))
    lower = place(576-spec.axis*spec.size,GROUND-spec.sole*spec.size-height,spec.size)
    upper = pivot(*spec.joint,tilt,dy=dip)*lower
    rx,ry,angle = spec.ring
    x,y = upper.map(float(rx),float(ry))
    halo = place(-209,-238,.475)*QTransform().rotate(
        angle+tilt+(0 if still else 1.2*sin(1.9*t)))
    halo *= QTransform().translate(x,y+(0 if still else 6*sin(2.1*t-.4)))
    if living:
        a,dx,dy = life.halo(p,key)
        halo = place(-209,-238,.475)*QTransform().rotate(angle+tilt+a)
        halo *= QTransform().translate(x+dx,y+dy)
    layers = []

    def draw(part, transform, region, name, zone=None):
        image,alpha,rect = parts[part]
        layers.append(CharacterLayer(image,alpha,transform*stage,region,rect=rect,
                                     name=name,head_zone=zone))

    draw("halo",halo,"halo","halo")
    root = upper if key=="lift" else lower
    if hair:
        life.hair_layers(draw,key,p,root)
        draw(key,root,"body","base")
    else:
        draw(base,root,"body","base" if base=="lower" else base)
    draw("upper",upper,"body",key,head_zone(key))
    if not still and "closed" in parts and (faces.blink(p) if p.v4 else p.closure>.38):
        draw("closed",upper,"head","closed")
    if p.v4:
        faces.act(layers,key,p,upper*stage)
    if joints:
        joint_rig.draw_limbs(draw,key,p,upper,lower)
    if extra:
        draw(extra,upper,"body",{"wave":"palm","middle":"middle","rub":"rub","tap":"tap"}[extra],
             head_zone(key) if extra=="rub" else None)
    return CharacterFrame(tuple(layers),QRectF(0,BUBBLE_BAND,PET_W*scale,PET_H*scale),
                          detail_scale=2.)
