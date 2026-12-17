"""Layered illustration rig: one pose shared by paint, hit testing and popup placement."""
from functools import lru_cache
from pathlib import Path
import math
import xml.etree.ElementTree as ET

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QPainterPath, QTransform
from PySide6.QtSvg import QSvgRenderer

from .character_renderer import (
    BUBBLE_BAND, PET_H, PET_W, RIGHT_MARGIN, CharacterFrame, CharacterLayer, image_alpha,
)
from .wardrobe import load_illustrations
from . import idle_rig, ensemble, joint_rig, faces, cels
from .motion.director import Pose, Repertoire, ease, envelope, observation

ASSETS = Path(__file__).resolve().parents[1] / "assets" / "pet_v2"
CENTER = PET_W/2
FOOT_Y = 568
HEAD_SCALE = .93
CHIN_LIFT = 10.5


@lru_cache(maxsize=1)
def load_parts():
    """Rasterize tight per-part surfaces once. No SVG parsing during paint."""
    source = ASSETS / "rig.svg"
    svg = QSvgRenderer(str(source))
    if not svg.isValid():
        raise ValueError(f"无法加载新版桌宠素材 {source}")
    result = load_illustrations(ASSETS)
    for element in ET.parse(source).getroot():
        name = element.get("id")
        if not name:
            continue
        box = svg.boundsOnElement(name)
        if box.isEmpty():
            raise ValueError(f"空白图层 {name}")
        img = QImage(math.ceil(box.width()*2), math.ceil(box.height()*2),
                     QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        with QPainter(img) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            svg.render(painter, name, QRectF(img.rect()))
        result[name] = img, image_alpha(img), box
    return result


def joint(x, y, angle=0, dx=0, dy=0, sx=1., sy=1.):
    tr = QTransform()
    tr.translate(x+dx, y+dy)
    tr.rotate(angle)
    tr.scale(sx, sy)
    tr.translate(-x, -y)
    return tr


MIRROR = joint(CENTER, 0, sx=-1)


# The visible opening follows the "white" path in rig.svg. Eyelids move
# independently of gaze, so the iris stays round throughout a blink.
EYE_OPENING = QPainterPath()
EYE_OPENING.moveTo(162, 235)
EYE_OPENING.quadTo(187, 222, 206, 240)
EYE_OPENING.lineTo(205, 248)
EYE_OPENING.quadTo(202, 255, 196, 257)
EYE_OPENING.quadTo(188, 258, 181, 257)
EYE_OPENING.quadTo(167, 254, 162, 235)
EYE_OPENING.closeSubpath()


class PetScene:
    observation_weight = staticmethod(observation)

    def __init__(self):
        self.idle_error = None
        self.gesture_errors = {}
        self.joints_v34 = True
        self.life_v35 = True
        self.release_v4 = True
        self.release_errors = {}
        self.joint_errors = {}
        self.idle_v3 = False
        self.animations = Repertoire()

    @property
    def parts(self):
        return load_parts()

    def size_for(self, scale):
        return int(PET_W * scale) + RIGHT_MARGIN, int(PET_H * scale) + BUBBLE_BAND

    def paint(self, painter, now, state, scale):
        self.sample(now, state, scale).paint(painter)

    def hit_region(self, position, now, state, scale):
        return self.sample(now, state, scale).hit_region(position)

    def sample(self, now, state, scale, *, pose=None):
        p = pose or Pose(now, state, self.animations)
        p.v4 = (self.idle_v3 and self.release_v4 and self.life_v35 and not self.idle_error
                and p.name not in self.release_errors)
        if p.v4:
            try:
                special=cels.special(p)
                if special:
                    return cels.sample(special[0],p,scale,special[1])
                passing=cels.passing(p.name or ("work" if p.work else ""),p)
                if passing:
                    return cels.sample(passing,p,scale)
                if p.face_override and p.name in faces.CONTACTS:
                    return ensemble.sample(p.name,p.k,p,scale,living=True)
                if (p.name and p.name not in ensemble.POSES and p.name not in ensemble.KEYS
                        and p.name not in ("drag","land")):
                    return idle_rig.sample_idle(p,scale,living=True)
                if not p.name and not p.work and (p.face_override or p.mood in ("cry","dark_angry") or p.jump):
                    return idle_rig.sample_idle(p,scale,living=True)
            except ValueError as error:
                import warnings
                self.release_errors[p.name]=str(error)
                warnings.warn(str(error),RuntimeWarning)
                p.v4=False
        if self.idle_v3 and not self.idle_error:
            action = ensemble.select(p, state)
            if action and action[0] not in self.gesture_errors:
                try:
                    if self.joints_v34 and action[0] not in self.joint_errors:
                        try:
                            return ensemble.sample(*action, p, scale, living=self.life_v35)
                        except joint_rig.MissingJoint as error:
                            # Only downgrade this action if its 3.3 drawing still loads.
                            frame = ensemble.sample(*action, p, scale, articulated=False)
                            import warnings
                            self.joint_errors[action[0]] = str(error)
                            warnings.warn(f"关节不可用，沿用 3.3：{error}", RuntimeWarning)
                            return frame
                    return ensemble.sample(*action, p, scale, articulated=False)
                except ValueError as error:
                    import warnings
                    self.gesture_errors[action[0]] = str(error)
                    warnings.warn(f"新版姿势不可用：{error}", RuntimeWarning)
        if self.idle_v3 and not self.idle_error and idle_rig.supports(p,self.life_v35):
            try:
                return idle_rig.sample_idle(p, scale, living=self.life_v35)
            except ValueError as error:
                # Optional local assets may be absent on a public checkout.
                import warnings
                self.idle_error = str(error)
                warnings.warn(f"新版待机资源不可用，已回退到 2.4：{error}", RuntimeWarning)
        layers = []
        screen = QTransform().translate(0, BUBBLE_BAND).scale(scale, scale)

        def draw(name, transform, region="body", opacity=1., *, clip=None, part=None):
            if opacity <= .001:
                return
            image, alpha, box = self.parts[part or name]
            layers.append(CharacterLayer(image, alpha, transform*screen, region=region,
                                         opacity=min(1.,opacity), rect=box, name=name, clip=clip))

        base = joint(CENTER, FOOT_Y, p.lean, dy=p.dy, sy=1-.031*p.land,
                     sx=(1+.04*p.land)*p.direction)
        base *= joint(CENTER, 210, p.sway)
        body = joint(CENTER, 444, dy=p.breath*.25, sy=1-p.breath/180)*base
        # Rotate about the base of the jaw. Limit the travel into the collar
        # when the character nods, preserving the gap above the tie.
        size = HEAD_SCALE * p.zoom
        lift = CHIN_LIFT - 9*math.tanh(p.nod/11)
        head = joint(CENTER, 296, p.tilt, p.track*4, -lift, size, size)*body
        draw("shadow", joint(CENTER, FOOT_Y, sx=1-.15*p.jump), "", .96-.8*p.drag-.3*p.jump)
        # Hair hangs from the crown. Filter the head tilt down to the ends.
        fall = joint(223, 179, .22*p.tilt + 1.6*p.air,
                     dx=p.track*4,sx=1.24,sy=1.035-.11*p.sit)
        draw("back",fall*body)
        draw("seat", joint(CENTER,568,sy=p.sit), "body", p.sit)
        standing = 1-ease((p.sit-.55)/.45)
        for side, mirror in ((-1,QTransform()),(1,MIRROR)):
            step = p.stride*side
            lift = max(0., step)
            thigh = joint(191,436, 15*step + p.drag*(14+side*7*math.sin(5*now))
                          -p.sit*9+11*p.jump, dy=-8*lift, sy=1-.47*p.sit)
            knee = joint(191,480, 19*lift+p.drag*(10+side*9)-p.sit*3,
                         dy=-23*p.sit-8*lift, sy=1-.12*p.sit)
            draw("thigh", joint(191,436,sx=1.23)*thigh*mirror*base,opacity=standing)
            # Place the shin at the rotated knee without inheriting thigh foreshortening.
            shin = knee*joint(191,436,15*step+p.drag*(14+side*7*math.sin(5*now))
                              -p.sit*9+11*p.jump,dy=-8*lift)*mirror*base
            draw("knee",shin,opacity=standing)
            draw("boot", joint(191,480,sx=1.23)*shin,opacity=standing)
        arms = []
        for side,mirror in ((-1,QTransform()),(1,MIRROR)):
            a,b,palm = p.arm(side)
            tuck = 17*p.k if p.name=="yawn" else 14*p.k if p.name=="wave" and side<0 else 0
            upper = joint(170,328,a,dx=tuck)*mirror*body
            lower = joint(170,380,b)*upper
            rub = p.name == "yawn" and p.k > .4
            if rub:
                # Aim each fist at its own cheek in head space, even during a tilt.
                target = head * upper.inverted()[0]
                x, y = target.map(180. if side<0 else 266., 263.+3*math.sin(p.phase*4+side))
                dx, dy = x-170, y-380
                weight = ease((p.k-.4)/.44)
                turn = math.degrees(math.atan2(-dx,dy))
                delta = (turn-b+180)%360-180
                reach = math.hypot(dx,dy)/64
                lower = joint(170,380,b+weight*delta,sy=1+(reach-1)*weight)*upper
            straight = abs(b) < 12 and not palm
            if straight:
                lower = joint(170,328,a+b*.45)*mirror*body
                draw("relaxed",lower)
            else:
                draw("upper",upper)
                draw("elbow",upper)
            arms.append((lower,palm,b,straight,rub))
        draw("torso", joint(223,300,sx=1.075,sy=.97)*body)
        for mirror in (QTransform(), MIRROR):
            sitting = joint(194,445,dx=-2,dy=16*(1-p.sit)-14,sy=.85)*mirror
            draw("sittingLeg", sitting*joint(223,445,6,dx=7)*base, opacity=1-standing)
        draw("neck", body)
        halo = joint(CENTER,72,3+3*math.sin(now*1.12)+p.glint*12*math.sin(p.phase*2),
                     dy=4*math.sin(now*2.1)-5*p.glint+8*p.jump, sx=1+.11*p.glint, sy=1+.11*p.glint)
        draw("halo", joint(223,72,dy=-1)*halo*head, "halo")
        draw("head", head, "head")
        self._face(draw, head, p)
        self._arms(draw,body,p,arms,head)
        if p.glint:
            for m in (QTransform(), MIRROR):
                draw("spark",joint(112,111,20*p.u,dy=-18*p.u)*m*head,"",p.glint)
        if p.rest:
            draw("sleep",joint(361,154,5*math.sin(now*2),dy=6*math.sin(now*2))*head,"",p.rest)
        return CharacterFrame(tuple(layers), QRectF(0,BUBBLE_BAND,PET_W*scale,PET_H*scale))

    @staticmethod
    def _face(draw, head, p):
        mood = p.mood
        angry = mood in ("angry","dark_angry")
        shy = mood in ("blush","embarrassed","cry")
        if mood=="dark_angry":
            draw("dark", head, "head")
        eye = p.eye or ("joy" if mood=="happy" else "closed" if p.blink else "")
        wings = []
        for side,mirror in ((-1,QTransform()),(1,MIRROR)):
            tr = joint(184,245,dy=4)*mirror*head
            draw("blush", tr, "head", 1 if shy else .91 if mood in ("happy","smile") else .68)
            angle = 20 if angry else -15 if shy else 13*p.work
            draw("brow",joint(184,215,angle,dy=3 if angry else -4 if shy else -3)*tr,"head")
            if eye:
                draw("sleepy" if p.name=="yawn" and eye=="closed" else eye,tr,"head")
            else:
                opening = .74 if angry or p.press else 1.07 if shy or mood=="smile" else 1.
                blink = p.lid_progress
                height = opening * (1 - blink**1.5) * (1-.17*p.work)
                tilt = (-5 if shy else 9 if angry else 6*p.work) * (1 - blink)
                lid = joint(184,250,tilt,sy=height)
                # Crossfade to a full-weight lash as the opening narrows.
                closing = max(0., (blink-.55)/.45)
                draw("white",lid*tr,"head")
                dx = -1.6 - side*(p.gx*3.5 + (2 if shy else 0))
                gaze = joint(188,244,dx=dx,dy=p.gy*(2+2*p.work))
                aperture = (lid * gaze.inverted()[0]).map(EYE_OPENING)
                draw("iris",gaze*tr,"head",clip=aperture)
                draw("lashes",lid*tr,"head",1-closing)
                wings.append((lid*tr, 1-closing))
                if closing:
                    draw("closed",joint(184,250,tilt,dy=-16*height)*tr,"head",closing**.5)
                if mood=="cry":
                    draw("tear",joint(155,266,dy=6*math.sin(p.t*3)**2)*tr,"head")
        mouth = p.mouth or {"smile":"smile","happy":"open","embarrassed":"o",
                            "blush":"frown","cry":"frown","angry":"frown"}.get(mood,"neutral")
        if p.voice>.07 and not p.mouth and not p.rest:
            mouth = "open" if p.voice>.35 else "o"
        draw(mouth,joint(223,280,sx=1.65,sy=1.28)*head if p.name=="yawn" and mouth=="o" else head,"head")
        draw("bangs",joint(220,132,.38*p.air)*head,"head")
        for transform, opacity in wings:
            draw("wing", transform, "head", opacity)

    @staticmethod
    def _arms(draw,body,p,arms,head):
        for lower,palm,_,straight,rub in arms:
            if not straight:
                draw("coatCuff" if rub or palm else "sleeve",lower)
        if p.beat and p.beat.prop:
            floating = p.beat.prop in ("note","confetti","heart")
            offset = -35*p.u if floating else 45*(1-p.k)
            draw(p.beat.prop,joint(223,360,dy=offset)*body,"" if floating else "body",p.k)
        if p.work:
            tablet = joint(223,360,-1,dx=14,dy=30*(1-p.work),sy=.83)*body
            draw("tablet",tablet,"body",p.work)
            draw("screen",tablet,"body",p.work)
            # The palms are behind the device. Only the curled fingers are
            # visible at the two edges as the left index finger taps.
            tapping = joint(165,350,dx=-4,dy=3.6*math.sin(p.t*5))*tablet
            draw("hold",tapping,"body",p.work,part="tap")
            draw("hold",joint(165,350,dx=5,dy=26)*MIRROR*tablet,"body",p.work)
        if p.name=="receive":
            draw("gift",joint(223,370,dy=50*(1-p.k))*body,"body",p.k)
        elif p.name.startswith("milk_tea"):
            # The tip of the straw follows the mouth, not the neck.
            local = head * body.inverted()[0]
            mx,my = local.map(223.,280.)
            sip = envelope((p.u-.2)/.7,.25)
            cup = joint(223,280,dx=(mx-223)*sip,dy=(my-280)*sip+14*(1-sip)+36*(1-p.k))*body
            draw("tea",cup,"body",p.k)
            if p.name.endswith("hot"):
                draw("steam",joint(220,305,dy=6*math.sin(p.t*6))*cup,"",p.k)
        elif p.name=="cake":
            draw("cake",joint(223,380,dy=50*(1-p.k))*body,"body",p.k)
            bite = envelope((p.u-.2)/.52,.35)
            local = head * body.inverted()[0]
            mx,my = local.map(223.,280.)
            draw("fork",joint(223,279,dx=(mx-223)*bite,dy=65*(1-bite)+(my-280)*bite)*body,"body",p.k)
        for index,(lower,palm,angle,_,rub) in enumerate(arms):
            if rub:
                # The sleeve can foreshorten. The fist keeps a constant size.
                scale_y = math.hypot(lower.m21(),lower.m22())
                draw("rub",joint(170,444,sy=1/scale_y)*lower,opacity=1-p.work)
            elif palm:
                draw("palm",joint(170,430,sx=-.92,sy=.92)*lower,"body",1-p.work)
            else:
                at_collar = index==1 and p.name in ("pat","comb","think","blush")
                relaxed = p.name in ("","tilt","look","peek","sway","inspect","halo","doze","embarrassed")
                grip = abs(angle)>55 and (p.mood in ("angry","dark_angry") or not (at_collar or relaxed))
                draw("grip" if grip else "hand",lower,"body",1-p.work)
