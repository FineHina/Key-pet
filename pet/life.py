"""Secondary motion on the 3.5 painted layers. Time is in monotonic seconds."""
from functools import lru_cache
from math import cos, exp, sin, tanh
from warnings import warn

from PySide6.QtGui import QImage

from .art_poses import ROOT
from .motion.director import ease

ART = ROOT/"life"
# Local suspension points on the split lower cels, in original source pixels.
ROOTS = {
    "wave": (303,916,821), "yawn": (303,846,821), "angry": (283,844,881),
    "blush": (309,839,821), "work": (232,871,884), "sleep": (222,887,856),
    "relax": (214,884,782), "lift": (204,930,832), "prepare": (280,854,952),
    "delight": (374,767,607), "inspect": (343,849,634), "think": (351,819,595),
}
# Breathing period and amplitude relative to ordinary standing.
TEMPO = {"sleep":(5.9,.76), "doze":(5.1,.8), "relax":(4.6,.88),
         "delight":(2.25,1.28), "angry":(1.94,1.27), "blush":(2.62,1.13),
         "work":(3.85,.8), "yawn":(4.55,1.2), "lift":(2.7,.56)}


@lru_cache(maxsize=16)
def split(key):
    """Use a complete set or leave the previous pose intact."""
    from .idle_rig import register
    names = (key,key+"-l",key+"-r")
    if key=="head":
        names += ("fringe",)
    size = {"head":(1448,1086), "coat":(1145,1374)}.get(key,(1122,1402))
    parts = {}
    for name in names:
        img = QImage(str(ART/"parts"/(name+".png")))
        try:
            if not img.hasAlphaChannel() or img.size().toTuple()!=size:
                raise ValueError(name)
            register(parts,name,img)
        except ValueError:
            warn(f"缺少有效的 3.5 图层 {name}，该部位沿用旧版",RuntimeWarning)
            return {}
    return parts


def breath(t,key="",delay=0.):
    t -= delay
    period,depth = TEMPO.get(key,(3.65,1.))
    phase = 6.283185307*t/period + .21*sin(.47*t)+.09*sin(.81*t)
    return depth*(.92+.08*sin(.58*t))*(sin(phase-.5)+.14*sin(2*phase+.2))


class Inertia:
    """Exact underdamped oscillator. Pointer impulses are integrated once per tick."""
    def __init__(self):
        self.x = self.v = 0.

    def step(self,dt,impulse=0.):
        if dt>.6:
            self.x=self.v=0.
        dt = max(0.,dt)
        self.v = max(-22., min(22.,self.v+impulse))
        c,s,decay = cos(10*dt),sin(10*dt),exp(-6*dt)
        x,v = self.x,self.v
        self.x = decay*(x*c+(v+6*x)*s/10)
        self.v = decay*(v*c-(136*x+6*v)*s/10)
        return tanh(self.x)


def impact(p):
    """Impact starts when the painted feet reach ground, including after release."""
    if p.name=="lift":
        age = (p.u-.926)*(p.duration or 2.5)
    else:
        age = p.since_release-.155
    if not 0 <= age < 1.1:
        return 0.
    return exp(-5.9*age)*sin(16*age)


def lag(p):
    if p.name=="lift":
        return .66*sin(2*p.phase-.58)*p.drag
    return p.drag_lag


def halo(p,key):
    # Rigid SVG. Never scale the interlocking rectangles independently.
    t = p.t
    quiet = .58 if key in ("sleep","doze") else 1.
    pull = lag(p)
    bounce = impact(p)
    return (quiet*(1.35*sin(1.31*t-.4)+.52*sin(2.38*t))-.95*pull-.84*p.turn_lag,
            -11*pull-5*p.turn_lag+2.1*sin(1.13*t),
            quiet*(7.1*sin(2.04*t-.56)+2.8*sin(1.24*t)) + 18*bounce-10*p.vertical_lag)


def hair_angles(p,key):
    t=p.t
    strength={"lift":1.3,"sleep":.46,"work":.68,"relax":.72,"angry":1.24}.get(key,1.)
    common=3.25*lag(p)+.85*p.turn_lag
    if key=="delight":
        common+=1.25*sin(p.phase-.8)*p.k
    if key=="wave":
        common+=.83*sin(3*p.phase-1.1)
    for side in (-1,1):
        yield (strength*(.85*sin(1.49*t-.8+side*.54)+.41*sin(2.66*t+side))
               +common+side*(2.2*impact(p)+1.45*p.vertical_lag))


def hair_layers(draw,key,p,parent):
    from .idle_rig import pivot
    left,right,top=ROOTS[key]
    for side,x,angle in zip(("-l","-r"),(left,right),hair_angles(p,key)):
        draw(key+side,pivot(x,top,angle)*parent,"body","tips"+side)


def grooming(p):
    """Weight for raising the arm, and two staggered sweeps past the left curl."""
    u=p.u
    reach=ease((u-.025)/.27)*ease((.975-u)/.27)
    stroke=sum(ease((u-a)/.145)*ease((a+.24-u)/.095) for a in (.28,.53))
    return reach,stroke
