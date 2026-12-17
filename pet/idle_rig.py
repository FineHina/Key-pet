"""Articulated V3.1 standing pose in the 1152 x 1600 reference coordinate system."""
from functools import lru_cache
from math import cos, sin, tanh
from .motion.director import ease

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QPainterPath, QTransform
from PySide6.QtSvg import QSvgRenderer

from .art_poses import ROOT, GROUND
from . import life, faces, acting
from .character_renderer import (BUBBLE_BAND, PET_H, PET_W, CharacterFrame,
                                 CharacterLayer, image_alpha)

LAYERS = ROOT / "idle" / "layers"
PARTS = ROOT / "parts"
RATIO = .35
SOLE = 570


def pivot(x, y, degrees=0., dx=0., dy=0., sx=1., sy=1.):
    return QTransform().translate(x+dx,y+dy).rotate(degrees).scale(sx,sy).translate(-x,-y)


def place(x, y, scale):
    return QTransform().translate(x,y).scale(scale,scale)


def supports(p, living=False):
    if living and p.name in ("comb","shift") and not p.work and p.mood in ("default","smile","blush"):
        return True
    return (p.name in ("", "sway", "look", "peek", "inspect", "tilt", "nod",
                       "pat", "doze") and not p.work and not p.jump and
            p.mood in ("default", "smile", "blush", "embarrassed"))


def register(parts, key, image, left=0):
    mask = image_alpha(image)
    rows = (mask > 0).any(axis=1).nonzero()[0]
    cols = (mask > 0).any(axis=0).nonzero()[0]
    if not rows.size:
        raise ValueError(key)
    x, y = int(cols[0]), int(rows[0])
    w, h = int(cols[-1])-x+1, int(rows[-1])-y+1
    img = image.copy(x,y,w,h).convertToFormat(QImage.Format_ARGB32_Premultiplied)
    parts[key] = img, mask[y:y+h,x:x+w].copy(), QRectF(left+x,y,w,h)

@lru_cache(maxsize=1)
def load_idle():
    """Crop only empty padding. Anchors remain in the source pixel system."""
    parts = {}

    def load(path):
        img = QImage(str(path))
        if img.isNull() or not img.hasAlphaChannel():
            raise ValueError(f"缺少透明角色图层 {path.name}")
        return img

    for key in ("fall-l","fall-r","head","bow","forelock","torso",
                "upper-l","upper-r","sleeve-l","sleeve-r","hand-l","hand-r",
                "leg-l","leg-r","boot-l","boot-r"):
        register(parts, key, load(LAYERS / (key+".png")))
    for key in ("mouth-rest","mouth-smile","mouth-laugh","mouth-o"):
        register(parts, key, load(PARTS / (key+".png")))
    for key in ("liner","sclera-lashes","closed","irises","brows","blush"):
        image = load((LAYERS if key=="liner" else PARTS) / (key+".png"))
        for suffix, start in (("-l",0),("-r",384)):
            register(parts, key+suffix,image.copy(start,0,384,image.height()),start)
    svg = QSvgRenderer(str(PARTS / "halo.svg"))
    if not svg.isValid():
        raise ValueError("光环图层不可用")
    ring = QImage(880,696,QImage.Format_ARGB32_Premultiplied)
    ring.fill(Qt.transparent)
    with QPainter(ring) as painter:
        svg.render(painter)
    register(parts, "halo",ring)
    return parts


# Clipping masks follow the two painted lash contours in sclera-lashes.png.
# Never squash the iris to represent eyelid movement.
def eye_opening(right):
    path = QPainterPath()
    path.moveTo(147,120)
    path.cubicTo(187,80,292,70,319,132)
    path.cubicTo(321,193,297,230,254,228)
    path.cubicTo(185,230,158,198,147,120)
    if right:
        return QTransform().translate(780,0).scale(-1,1).map(path)
    return path


OPENINGS = (eye_opening(False), eye_opening(True))


def sample_idle(p, scale, *, living=False):
    parts = load_idle()
    reach = stroke = 0.
    if living:
        parts = {**parts,**life.split("head"),**life.split("coat")}
        if p.name=="comb":
            from .joint_rig import load, MissingJoint
            try:
                parts["brush"] = load("wave")["arm"]
                reach,stroke = life.grooming(p)
            except MissingJoint:
                pass
    style = faces.MOODS.get(faces.expression(p),faces.F()) if p.v4 else None
    if p.v4:
        parts = dict(parts)
    t = p.t
    layers = []
    screen = (QTransform().translate(PET_W*scale/2,BUBBLE_BAND+SOLE*scale)
              .scale(RATIO*scale,RATIO*scale).translate(-576,-GROUND))

    def draw(key, transform, region="body", opacity=1., clip=None, name=None):
        if opacity <= .001:
            return
        img, alpha, rect = parts[key]
        layers.append(CharacterLayer(img,alpha,transform*screen,region,min(opacity,1.),
                                     rect,name or key,clip))

    breath = sin(1.84*t-.4) + .14*sin(3.68*t+.35)
    sway = sin(t*1.17)
    shift = bounce = trail = 0.
    if living:
        breath = life.breath(t,p.name)
        bounce = life.impact(p)
        shift = p.k if p.name=="shift" else 0.
        sway = .75*sin(1.13*t+.13*sin(.81*t))+.32*sin(.55*t)+1.6*shift
        trail = p.turn_lag+life.lag(p)
    # Reduced shoulder motion at the waist. Soles stay at y=1570.
    body = place(576-572*.745,GROUND-1264*.745,.745)
    shoulders = pivot(573,820, .36*sway, sy=1+.014*breath)
    if living:
        shoulders = pivot(573,800,.69*sway-.3*reach,dy=5*bounce,sy=1+.016*breath-.026*bounce)
    tilt = p.tilt*.82
    nod = 11*tanh(p.nod/9)
    smile = p.mood=="smile" or p.mouth=="smile"
    shy = p.mood in ("blush","embarrassed")
    hx = p.track*11 + 3*sway
    hy = -5*breath + nod + 1.6*sin(t*1.84-1.1) - 1.5*smile
    if p.v4 and p.voice>.07:
        hy += 3.2*p.voice*(.55+.45*sin(t*8))
    if p.v4 and p.name=="dodge":
        hx += 58*p.k
        tilt += 9*p.k
        shoulders *= pivot(573,820,4*p.k)
    if p.v4 and p.name=="decline":
        tilt+=7*sin(2*p.phase)*p.k
    if p.v4 and p.name=="bow":
        hy += 37*p.k
        shoulders *= pivot(573,820,sy=1-.063*p.k)
    if p.v4 and p.name in ("cake","milk_tea_hot","milk_tea_cold"):
        hy += 6*p.k*sin(4*p.phase)
    if p.v4 and p.jump:
        body = body*QTransform().translate(0,-68*p.jump)
        hy -= 68*p.jump
    if living:
        if p.name=="comb":
            tilt = 1.35*sin(1.1*t)-3.5*reach+1.5*stroke
        hx += 5*sway+3*shift
        hy += -6.3*life.breath(t,p.name,.14)+5*breath-1.6*sin(t*1.84-1.1)+12*bounce+3*stroke
    head = pivot(576,800,tilt,hx,hy,p.zoom,p.zoom)
    # The hair hangs from two roots. Their tips lag the skull at slightly
    # different phases, with the overlap hidden behind the body.
    fall = place(576-622*.938,294,.938)
    for side,suffix in ((-1,"-l"),(1,"-r")):
        angle = .48*sin(1.17*t-.7+side*.33) + .22*sin(t*2.25+side) + tilt*.24
        dy = -3*sin(1.84*t-.9)
        if living:
            angle = (.88*sin(1.13*t-.74+side*.54)+.44*sin(2.15*t+side)+tilt*.31+
                     1.3*trail+side*(1.7*bounce+p.vertical_lag)+(.86*stroke if side<0 else 0.))
            dy = -4*life.breath(t,p.name,.31)+5*bounce
        draw("fall"+suffix, pivot(622,310,angle,hx*.6,dy)*fall)
    arms={}
    for side,suffix in ((-1,"-l"),(1,"-r")):
        draw("leg"+suffix,body)
        draw("boot"+suffix,body)
        arm = pivot(396 if side<0 else 748,352,
                    side*(.52*sin(1.84*t-.7)+.75+1.15*smile+.6*shy))
        if living:
            arm = pivot(396 if side<0 else 748,352,
                        side*(.82*life.breath(t,p.name,.21)+.83+1.15*smile+.6*shy)
                        +.49*sway+((44*reach-19*stroke) if side<0 else 0))
        pose_arm=acting.hand(p,side) if p.v4 else None
        if pose_arm:
            a,b,sprite=pose_arm
            arm=pivot(396 if side<0 else 748,352,a)
        upper = arm*shoulders*body
        if pose_arm:
            anchor=upper.map(324. if side<0 else 820.,461.)
            arms[side]=(*anchor,b,sprite)
            draw("upper"+suffix,upper)
            continue
        forearm = pivot(343 if side<0 else 801,482,side*(.22+.18*sin(1.84*t-1.4)))*upper
        hand = pivot(210 if side<0 else 934,705,side*(1.5*sin(1.84*t-1.9)+2*smile))*forearm
        if side<0 and reach>.001:
            elbow_anchor = upper.map(324.,461.)
        if side>0 or reach<=.001:
            draw("hand"+suffix,hand)
            draw("sleeve"+suffix,forearm)
        draw("upper"+suffix,upper)
    if "coat" in parts:
        for side,suffix in ((-1,"-l"),(1,"-r")):
            r=.51*sin(1.26*t+side*.4)+side*(.44*life.breath(t,p.name,.34)+bounce)
            draw("coat"+suffix,pivot(405 if side<0 else 739,550,r)*shoulders*body)
    draw("coat" if "coat" in parts else "torso",shoulders*body,name="torso")
    ring = place(363,-1,.475)
    if living:
        a,dx,dy = life.halo(p,p.name)
        # Keep the halo rigid even during a close look.
        anchor = head.map(572.,179.)
        draw("halo",ring*pivot(572,179,tilt+a,anchor[0]-572+dx,anchor[1]-179+dy),"halo")
    else:
        draw("halo",ring*pivot(572,179,1.6*sin(t*1.28),dy=9*sin(2.08*t))*head,"halo")
    face = place(106,210,.637)*head
    bow = -1.3*sin(1.84*t-.76)-.25*tilt
    if living:
        bow += 1.5*trail+.85*sin(2.46*t-.5)+2.2*bounce-2*stroke
    draw("bow",pivot(259,576,bow)*face,"head")
    if "fringe" in parts:
        for side,suffix in ((-1,"-l"),(1,"-r")):
            r = (1.35*sin(1.54*t-.59+side*.44)+1.1*trail-.14*tilt+side*bounce
                 + (3.8*stroke if side<0 else 0.))
            draw("head"+suffix,pivot(415 if side<0 else 1060,900,r)*face,"head",name="curl"+suffix)
    draw("head",face,"head")
    if p.name == "pat":
        blink = max(p.lid_progress, ease((p.k-.12)/.65))
    elif p.name == "doze":
        dip = p.k*(.5-.5*cos(2*p.phase))
        blink = max(p.lid_progress, ease((dip-.18)/.42))
    else:
        blink = 1. if p.eye=="closed" else p.lid_progress
    if reach:
        blink = max(blink,ease((stroke-.52)/.44))
    # Short glances only while no external gaze target is driving the eyes.
    free = max(0., 1.-4*(abs(p.gx)+abs(p.gy)))
    glance = free*(.37*tanh(6*sin(.94*t)) + .09*sin(2.17*t))
    both = blink
    for i,(side,suffix) in enumerate(((-1,"-l"),(1,"-r"))):
        blink = both
        if style and (style.shut=="closed" or (style.shut=="wink" and not i)):
            blink=1.
        # Offsets encode the asymmetrical, slightly tilted face in the master.
        cx, cy = ((606,708),(931,699))[i]
        ax = (253,522)[i]
        eye = QTransform().translate(cx,cy).rotate(-2).scale(1.02,1.02)
        cheek = QTransform().translate(cx+side*35,cy+105).scale(.96,.92)
        draw("blush"+suffix,cheek.translate(-(212 if i==0 else 535),-119)*face,
             "head",style.blush if style else .92 if shy else .72 if smile else .38)
        brow = QTransform().translate(cx,cy-191-12*smile+14*blink)
        if style:
            brow=QTransform().translate(cx,cy-191+style.height+14*blink)
            brow.rotate(side*style.brow)
        else:
            brow.rotate(side*(10 if shy else 3 if smile else 0))
        draw("brows"+suffix,brow.scale(.95,1).translate(-(230 if i==0 else 548),-92)*face,"head")
        if style and style.shut in ("joy","squeezed"):
            faces.overlay(draw,parts,style.shut,cx,cy+8,183 if style.shut=="joy" else 123,face,
                          mirror=(not i if style.shut=="joy" else bool(i)),name="closed")
            continue
        if blink < .97:
            opening = (1-blink)*(style.lid if style else 1-.075*smile)
            lid = pivot(ax,201,sy=opening)*QTransform().translate(-ax,-163)*eye
            gaze = QTransform().translate(-ax+side*7+15*(p.gx+glance), -174+10*p.gy+free*2*sin(1.48*t))*eye
            if style:
                gaze = pivot(ax,174,dx=24*style.glance,dy=27*(1-style.lid),
                             sx=style.iris,sy=style.iris)*gaze
            draw("sclera-lashes"+suffix,lid*face,"head")
            clip = (lid*gaze.inverted()[0]).map(OPENINGS[i])
            draw("irises"+suffix,gaze*face,"head",clip=clip,name="iris")
            draw("liner"+suffix,lid*face,"head")
        if blink>.76:
            closed = QTransform().translate(cx,cy+30*blink)
            draw("closed"+suffix,closed.translate(-(221 if i==0 else 549),-180)*face,
                 "head",(blink-.76)/.24,name="closed")
    if "fringe" in parts:
        fringe = .71*sin(1.36*t-.32)+.28*sin(2.38*t)+.83*trail-.087*tilt+.65*bounce
        draw("fringe",pivot(760,420,fringe)*face,"head",name="forelock")
    else:
        draw("forelock",face,"head")
    mouth = "smile" if smile else "o" if p.mood=="embarrassed" else "rest"
    if reach>.72:
        mouth = "smile"
    if p.voice>.07:
        mouth = "laugh" if p.voice>.35 else "o"
    gain=1.
    if style:
        base=style.lip
        if not p.face_override:
            if (smile or reach>.72) and base in ("rest","soft"):
                base="smile"
            if p.name.startswith("milk_tea") and .32<p.u<.65:
                base="o"
            if p.name=="cake" and .31<p.u<.72:
                base="ah" if p.u<.48 else ("pout" if sin(p.phase*11)>0 else "rest")
        mouth,gain=faces.mouth(p,base)
        faces.accent(draw,parts,style,face,p)
    mouth_key = "mouth-"+mouth
    if mouth_key not in parts:
        parts[mouth_key]=faces.asset(mouth)
    pivot_point = parts[mouth_key][2].center()
    k = {"rest":.77,"smile":.85,"o":.75,"laugh":.74}.get(mouth)
    if k is None:
        k=faces.WIDTHS[mouth]/parts[mouth_key][2].width()
    k*=gain
    draw(mouth_key,place(744,866,k).translate(-pivot_point.x(),-pivot_point.y())*face,"head")
    if reach>.001:
        # The original open palm and rounded sleeve travel in one arc about
        # the elbow. Fingers approach the temple, then skim the hair twice.
        angle = -132+166*reach-14*stroke
        elbow = place(*elbow_anchor,.87).rotate(angle).translate(-424,-703)
        draw("brush",elbow,name="brush")
    if arms:
        acting.paint(draw,parts,p,arms,face)
    return CharacterFrame(tuple(layers),QRectF(0,BUBBLE_BAND,PET_W*scale,PET_H*scale),
                          detail_scale=2.)
