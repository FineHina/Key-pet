"""V3.6 expression controls. Artwork stays registered to the head coordinate system."""
from dataclasses import dataclass
from functools import lru_cache
from math import sin
from PySide6.QtGui import QImage,QTransform
from .art_poses import ROOT
from .expressions import LABELS

ART=ROOT.parent/"pet_v4"

@dataclass(frozen=True)
class Expression:
    lip:str="rest"
    lid:float=1.
    iris:float=1.
    brow:float=0.
    height:float=0.
    blush:float=.38
    effect:str=""
    shut:str=""
    glance:float=0.

F=Expression
MOODS={
    "default":F(), "smile":F("smile",.91,1.05,4,-10,.73),
    "happy":F("laugh",blush=.9,shut="joy"),
    "embarrassed":F("o",.93,.87,14,8,.95,"sweat",glance=-.6),
    "dark_angry":F("frown",.62,.72,-24,31,.2,"vein"),
    "angry":F("pout",.83,.87,-21,18,.64,"vein"),
    "blush":F("soft",.87,1.07,11,2,1.,glance=.64),
    "cry":F("ah",brow=22,blush=.85,effect="tear",shut="squeezed"),
    "blink":F("soft",shut="wink"), "glance":F(glance=-1.,brow=5),
    "ponder":F("pout",.85,.94,6,-9,.29,glance=.86),
    "focused":F("rest",.87,.96,-13,9,.21),
    "joyful":F("ee",blush=.8,effect="sparkle",shut="joy"),
    "smug":F("pleased",.68,1.,-6,-14,.61,glance=.38),
    "hopeful":F("soft",1.,1.12,5,-12,.84,"sparkle"),
    "hurt":F("pout",.85,1.1,19,15,.94,"tear"),
    "sad":F("frown",.69,1.,16,6,.51,glance=-.42),
    "uneasy":F("ee",.78,.88,14,-3,.63,"sweat",glance=.64),
    "surprise":F("oo",1.,.71,6,-23,.54,"alert"),
    "puzzled":F("o",.94,.98,12,-12,.5,"query",glance=.46),
    "blank":F("rest",1.,.72,0,-10,.18),
    "deadpan":F("rest",.54,.91,-3,3,.25,"sweat"),
    "sleepy":F("oo",.47,1.,14,11,.49),
    "asleep":F("rest",brow=9,blush=.43,shut="closed"),
}
TITLES={**LABELS,"blink":"眨眼","glance":"观察","ponder":"思考","focused":"认真",
        "joyful":"开怀","smug":"得意","hopeful":"期待","hurt":"委屈","sad":"难过",
        "uneasy":"紧张","surprise":"惊讶","puzzled":"困惑","blank":"发呆",
        "deadpan":"无语","sleepy":"困倦","asleep":"熟睡"}


@lru_cache(maxsize=64)
def asset(name):
    from .idle_rig import register
    img=QImage(str(ART/"parts"/(name+".png")))
    if img.isNull() or not img.hasAlphaChannel():
        raise ValueError("4.0 透明图层缺失 "+name)
    result={}
    register(result,name,img)
    return result[name]


def centered(rect,x,y,width,mirror=False,angle=0):
    c=rect.center()
    k=width/rect.width()
    return QTransform().translate(x,y).rotate(angle).scale(-k if mirror else k,k).translate(-c.x(),-c.y())


def mouth(p,base):
    level=min(1.,max(0.,p.voice))
    if level<=.07:
        return base,1.
    if base in ("frown","pout","rest") and level<.27:
        lip="o"
    elif level<.36:
        lip="ee" if base in ("smile","soft","laugh","pleased") else "oo"
    elif base in ("frown","pout","ah") or p.mood in ("angry","dark_angry"):
        lip="ah"
    else:
        lip="laugh"
    return lip,.70+.47*level


WIDTHS={"soft":64,"pout":72,"frown":57,"pleased":73,"oo":46,"ah":68,"ee":81,
        "laugh":86,"o":47,"smile":66,"rest":34}


def expression(p):
    if p.face_override:
        return p.face_override
    if p.name in ("cake","milk_tea_hot","milk_tea_cold"):
        if .65<p.u<.86:
            return "smug"
        if p.u>.86:
            return "joyful"
        return "hopeful" if p.u<.35 else "default"
    return {"full":"happy","decline":"uneasy","clap":"joyful","dodge":"surprise","proud":"smug","sneeze":"cry" if .45<p.u<.58 else "uneasy",
            "listen":"puzzled","chilly":"uneasy","read":"focused",
            "shake":"angry","peek_face":"blush","calendar":"joyful",
            "notice":"hopeful","receive":"hopeful"}.get(p.name,p.mood)


def overlay(draw,parts,key,x,y,width,parent,region="head",mirror=False,angle=0,opacity=1.,name=None):
    parts[key]=asset(key)
    draw(key,centered(parts[key][2],x,y,width,mirror,angle)*parent,region,opacity,name=name)


def accent(draw,parts,style,face,p):
    k=style.effect
    if not k:
        return
    if k=="tear":
        for side,x in ((-1,548),(1,992)):
            overlay(draw,parts,k,x,795+6*sin(4*p.t+side),42,face,mirror=side>0)
    else:
        x,y,width={"sparkle":(1114,520,94),"vein":(1050,386,107),
                   "query":(1170,354,88),"alert":(1140,365,66),
                   "sweat":(1070,590,63)}[k]
        overlay(draw,parts,k,x,y+7*sin(4*p.t),width,face,region="")


# Lip centres, pose angle, width of the painted mouth to occlude, cheek centres.
CONTACTS={
    "wave":(589,527,-4,98,((462,510),(705,496))),
    "relax":(613,567,0,71,((490,543),(704,546))),
    "work":(623,589,0,43,((523,551),(733,549))),
    "angry":(577,534,0,71,((459,509),(674,509))),
    "blush":(608,535,-9,66,((507,512),(717,465))),
    "lift":(574,531,-3,65,((467,496),(661,480))),
    "think":(608,511,-10,40,((463,506),(701,449))),
    "inspect":(597,576,14,53,((512,505),(736,559))),
    "delight":(573,520,-3,151,((455,495),(681,487))),
}


def blink(p):
    return p.closure>.38 or MOODS.get(p.face_override,F()).shut in ("closed","joy","squeezed")


def act(layers,key,p,world):
    from .character_renderer import CharacterLayer
    if key not in CONTACTS or not (p.face_override or p.voice>.07):
        return
    x,y,a,cover,cheeks=CONTACTS[key]
    style=MOODS.get(p.face_override,F())
    lip,gain=mouth(p,style.lip)
    lip={"smile":"soft","o":"oo","rest":"soft"}.get(lip,lip)
    def add(name,u,v,w,angle=0,ratio=1.,mirror=False):
        image,alpha,box=asset(name)
        tr=centered(box,0,0,w,mirror)*QTransform().scale(1,ratio)
        tr*=QTransform().translate(u,v).rotate(angle)
        layers.append(CharacterLayer(image,alpha,tr*world,"head",rect=box,name="face-"+name))
    add("skin",x,y,cover,a,.52 if key in ("wave","relax","blush","work","think") else .92)
    add(lip,x,y,min(48 if key=="work" else 65,WIDTHS[lip]*.72*gain),a)
    if style.effect=="tear":
        for i,(u,v) in enumerate(cheeks):
            add("tear",u,v+5*sin(4*p.t),27,a,mirror=bool(i))
    elif style.effect:
        add(style.effect,x+219,y-228,64 if style.effect!="sweat" else 43)
    elif style.blush>.65:
        for u,v in cheeks:
            add("sparkle",u,v,18)
