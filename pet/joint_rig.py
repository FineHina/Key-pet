"""V3.4 joint tracks. Angles in degrees, pivots in source art pixels."""
from functools import lru_cache
from math import cos, pi, sin

from PySide6.QtGui import QImage

from .art_poses import ROOT
from .idle_rig import pivot, register
from .motion.director import ease

class MissingJoint(ValueError):
    """Missing or corrupt extra layer, with the V3.3 rig still available."""


ART = ROOT/"joints"
# The axis names are also used by the studio overlay. Parent names refer to
# the registered waist/seat transforms, not to the window or the mouse.
AXES = {
    "wave": {"arm": (424,703)},
    "work": {"arm": (409,736)},
    "yawn": {"left": (434,683), "right": (731,659)},
    "relax": {"left": (566,984), "right": (675,983)},
    "lift": {"left": (508,1009), "right": (689,976)},
}
LEGS = {"relax","lift"}


@lru_cache(maxsize=len(AXES))
def load(key):
    names = list(AXES[key])
    names.extend(("lower","front") if key in LEGS else ("upper",))
    if key not in LEGS:
        names.append({"wave":"closed","work":"shoulder","yawn":"front"}[key])
    if key=="yawn":
        names.append("mouth")
    parts = {}
    for name in names:
        path = ART/"parts"/f"{key}-{name}.png"
        image = QImage(str(path))
        if not image.hasAlphaChannel() or image.size().toTuple() != (1122,1402):
            raise MissingJoint(f"请检查关节图层 {path.name}")
        try:
            register(parts,name,image)
        except ValueError as error:
            raise MissingJoint(path.name) from error
    return parts


def press(t, start):
    """Approach, hold at contact, then recoil. Zero velocity at both ends."""
    return ease((t-start)/.124) * (1-ease((t-start-.165)/.145))


def tracks(key, p):
    """Return local rotations with independent timing for opposing limbs."""
    phase = p.phase
    if key == "wave":
        arc = 3*phase
        return {"arm": 8.5-13.2*sin(arc)-1.1*sin(2*arc-.45)}
    if key == "work":
        t = (p.u*p.duration if p.duration and p.name=="work" else p.t) % 2.3
        touch = press(t,.40) + press(t,.81)
        return {"arm": -8.2 + 9.6*touch - .72*sin(2*pi*t/2.3)*(1-touch)}
    if key == "yawn":
        rub = phase*3.5
        return {"left": 4.5-6.7*cos(rub), "right": -4.6+6.5*cos(rub-.76)}
    if key == "relax":
        if p.name != "relax":
            return {"left": 0., "right": 11.}
        return {"left": 3.5-4.3*sin(2*phase-.65), "right": 4.5-7.1*sin(2*phase)}
    # Drag is open-ended (u is time in seconds), lift preview has two beats.
    beat = 4.8*p.drag_elapsed if p.name in ("drag","land") else phase*2
    lag = max(-3.,min(3.,p.sway*.36))
    return {"left": -3+12*sin(beat-.43)+lag, "right": 2+10*sin(beat+.46)+lag}


def suspension(p):
    """Continuous drag and release. The preview runs on its own fixed timeline."""
    if p.name == "drag":
        weight = 1.
    elif p.name == "land":
        weight = 1.-ease(p.u/.67)
    else:
        weight = ease((p.u-.045)/.21)*ease((.956-p.u)/.26)
    sway = p.sway
    if p.name == "land":
        sway += 3*sin(p.t*3.7)*weight
    angle = max(-5.,min(5., .46*sway+1.2*sin(4.4*p.t)))
    return angle*weight, (47+5*sin(4.7*p.t))*weight


def draw_limbs(draw,key,p,upper,lower):
    parent = lower if key=="relax" else upper
    angles = tracks(key,p)
    if key=="work":
        draw("shoulder",upper,"body","shoulder")
        # The shoulder rolls forward during contact. The forearm rotates
        # relative to it, so the painted fingertip reaches the glass.
        reach = 8.5*ease((angles["arm"]+7.5)/8.9)
        parent = pivot(424,655,-reach)*upper
        angles["arm"] += reach
    if key=="yawn" and (p.u < .19 or p.u > .80):
        draw("mouth",upper,"head","mouth-ease")
    if key == "lift":
        draw("front",parent,"body","cover")
    for name,axis in AXES[key].items():
        transform = pivot(*axis,angles[name])*parent
        draw(name,transform,"body","joint-"+name)
    if key in ("relax","yawn"):
        draw("front",parent,"body","cover")
