"""V3.9 shoulder/elbow choreography on the V3.5 body, with painted prop grips."""
from math import sin,cos,pi
from PySide6.QtGui import QTransform
from .faces import asset,overlay
from .motion.director import ease,envelope

PIVOT={"fist":(286,371),"palm":(241,371),"point":(205,371),
       "grasp":(278,370),"salute":(242,371),"bite":(210,374)}
FOOD={"milk_tea_hot","milk_tea_cold","cake"}


def hand(p,side):
    """Return local shoulder angle, absolute forearm angle and painted hand."""
    key,k,u=p.name,p.k,p.u
    if k<.012:
        return None
    left=side<0
    phase=p.phase
    target=None
    if key=="decline":
        target=(13,8+14*sin(3*phase),"palm")
    elif key=="full":
        target=(4,102+5*cos(2*phase),"grasp")
    elif key=="fold":
        target=(-22,88 if left else 60,"fist")
    elif key in ("receive","read","notice","warm_nod","chilly","clap"):
        wave=sin(4*phase)
        spread={"chilly":56+9*wave*side,"clap":39+21*cos(3*phase),"warm_nod":47,
                "read":36+2*sin(phase),"notice":42,"receive":42}[key]
        target=(0,spread,"salute" if key=="clap" else "fist" if key in ("chilly","warm_nod") else "grasp")
    elif key in FOOD:
        sip=envelope((u-.22)/.52,.245)
        if key=="cake":
            target=(6-9*sip,61-39*sip,"bite" if .156<u<.49 else "fist") if left else (3,54,"grasp")
        else:
            target=(10-14*sip,69-32*sip,"grasp")
    elif key in ("tie","tidy"):
        target=(2,49+5*sin(2*phase),"grasp") if key=="tie" and left else None
        if key=="tidy":
            target=(12,96+27*sin(2*phase+side),"grasp")
    elif key=="shake" and left:
        target=(20,11+24*sin(3*phase),"palm")
    elif key=="listen" and left:
        target=(48,17,"grasp")
    elif key=="peek_face":
        target=(62,30 if not left else 31-43*ease((u-.48)/.14),"salute")
    elif key in ("cheer","dance","stretch_side","head_lift","calendar","see_you","music"):
        a,b,_=p.arm(side)
        if key=="see_you" and left or key=="music" and not left:
            return None
        if key in ("cheer","dance","head_lift","calendar","stretch_side") and a>65:
            target=(min(118,a-10),-24 if a>88 else 8,"fist" if key in ("cheer","stretch_side") else "palm")
        elif key=="music":
            target=(26,8+16*cos(4*phase),"point")
        else:
            target=(min(122,max(4,a-14)),max(-50,min(75,180-(a+b) if b>0 else 180+a+b)),
                    "fist" if key in ("cheer","stretch_side") else "palm")
    elif key=="salute" and left:
        target=(109,8,"salute")
    elif key=="proud":
        target=(45,140,"fist")
    elif key=="bow":
        target=(0,110,"grasp")
    elif key=="sneeze":
        target=(0,43-14*envelope((u-.26)/.55),"fist")
    elif key=="halo" and left:
        target=(95,7,"point")
    elif key=="dodge":
        target=(20,23,"palm")
    if target is None:
        return None
    a,b,sprite=target
    start=-152 if key in ("see_you","cheer","dance","listen","music","salute","head_lift","calendar","shake","halo","stretch_side","peek_face","dodge","decline") else 208
    return -side*a*k,-side*(start+(b-start)*k),sprite


def paint(draw,parts,p,arms,head):
    k=p.k
    key=p.name
    if not arms:
        return
    front=[]
    for side,(x,y,b,sprite) in arms.items():
        parts[sprite]=asset(sprite)
        scale=.81 if key in ("peek_face","salute","fold") else .69 if sprite=="bite" else .66
        # Both hands use the same local elbow anchor, with opposite chirality.
        tr=(QTransform().translate(x,y).rotate(b).scale(-side*scale,scale)
            .translate(*(-v for v in PIVOT[sprite])))
        if sprite=="grasp" and key in ("receive","read","notice","cake","milk_tea_hot","milk_tea_cold"):
            draw(sprite,tr,name="grip-l" if side<0 else "grip-r")
        else:
            front.append((sprite,tr,side))
    mx,my=head.map(744.,866.)
    def prop(name,x,y,w,angle=0.,effect=False):
        overlay(draw,parts,name,x,y,w,QTransform(),region="" if effect else "body",
                angle=angle,opacity=k,name=name)
    if key.startswith("milk_tea"):
        sip=envelope((p.u-.22)/.52,.245)
        x=576+(mx-576)*sip
        top=853-(853-my)*sip
        prop("tea",x,top+116,149)
        if key.endswith("hot"):
            prop("sweat",x+90,top+34+8*sin(p.phase*3),24,effect=True)
        else:
            prop("sparkle",x-74,top+93,39,effect=True)
    elif key=="cake":
        prop("cake",663,896+38*(1-k),170,-4)
    elif key in ("receive","read","notice"):
        name={"read":"book","notice":"notice","receive":"gift"}[key]
        prop(name,576,900+54*(1-k)+4*sin(p.phase*2),250 if key=="read" else 212,
             3*sin(2*p.phase) if key=="read" else 0.)
    for sprite,tr,side in front:
        draw(sprite,tr,name="grip-l" if side<0 else "grip-r")
    if key=="full":
        prop("heart",764,668,64,12,effect=True)
    if key=="warm_nod":
        prop("heart",576,811-40*k,104+9*sin(3*p.phase),effect=True)
    if key in ("music","dance","head_lift","calendar","clap"):
        name={"head_lift":"check","clap":"sparkle","calendar":"sparkle"}.get(key,"note")
        prop(name,966+14*sin(p.phase),430-112*k,106,9*sin(3*p.phase),True)
    if key=="calendar":
        prop("sparkle",194,550-130*k,81,20,True)
