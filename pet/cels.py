"""V3.7 passing drawings and V3.8 travel, all registered on the sole line."""
from math import sin,pi
from PySide6.QtCore import QRectF
from PySide6.QtGui import QTransform,QPainterPath
from . import life
from .faces import asset
from .idle_rig import load_idle,place,pivot,SOLE,RATIO,GROUND
from .character_renderer import CharacterFrame,CharacterLayer,BUBBLE_BAND,PET_W,PET_H
from .motion.director import ease

# body axis, crown centre, top of crown, optional standing height adjustment.
ANCHORS={
    "raise":(316,305,9,1.),"gather":(260,248,10,1.),"bend":(207,193,29,.963),
    "sit":(313,293,10,.978),"tablet":(260,248,9,.98),"wake":(207,193,9,.98),
    "knees":(274,261,24,.82),"desk":(255,242,64,.82),
    "rubbing":(248,231,19,.87),"drowsy":(260,243,51,.82),
    "story":(275,257,46,.84),"stretch":(243,231,13,1.),
    "side":(271,250,14,1.),"plant":(268,262,14,1.),"knee":(266,259,14,1.),
    "short":(265,260,15,1.),"push":(267,260,14,1.),"fly":(281,281,14,.86),
    "turn":(275,267,14,1.),"ready":(270,253,14,1.),"rear":(264,261,12,1.),
    "back":(239,240,17,1.),"forward":(274,266,14,1.),"opposite":(266,266,14,1.),
    "cross":(270,262,14,1.),"passing":(269,257,14,1.),
    "stride":(280,267,15,.985),"contact":(268,255,14,.99),
    "run":(282,286,14,.93),"sprint":(278,294,15,.98),
}
PASS={
    "wave":("raise",),"delight":("gather",),"inspect":("bend",),
    "think":("raise","gather"),"blush":("gather",),"angry":("gather",),
    "yawn":("gather",),"relax":("bend","sit"),"work":("bend","sit","tablet"),
    "sleep":("bend","sit","wake"),"lift":("bend",),
}
REST={"hug_knees":"knees","desk_nap":"desk","story_time":"story","stretch":"stretch"}


def passing(key,p):
    """Use actual time for short transitions, independent of clip hold length."""
    if p.name in ("drag","land"):
        return None
    path=PASS.get(key)
    if not path:
        return None
    if not p.duration:
        if p.name and not p.reaction_duration:
            return None
        if p.reaction_duration:
            edge=min(p.u,1-p.u)*p.reaction_duration
        elif not p.name:
            edge=p.work*.52 if key=="work" else p.k*.45
        else:
            return None
    else:
        edge=min(p.u,1-p.u)*p.duration
    if edge<.034:
        return "idle"
    step=.115 if len(path)>=2 else .11
    i=int((edge-.034)/step)
    return path[i] if i<len(path) else None


def travel(u):
    # Slow into the first supporting foot and stop before turning back.
    q=min(1.,max(0.,(u-.085)/.83))
    a=.13
    d=min(q,1-q)
    v=(d*d/(2*a) if d<a else d-a/2)/(1-a)
    return v if q<.5 else 1-v


def corridor(rects,x,y,w,h):
    """Join horizontally adjacent work areas only across a traversable row."""
    spans=sorted((r.left(),r.right()+1) for r in rects if r.top()<=y and r.bottom()+1>=y+h)
    merged=[]
    for lo,hi in spans:
        if merged and lo<=merged[-1][1]:
            merged[-1]=(merged[-1][0],max(hi,merged[-1][1]))
        else:
            merged.append((lo,hi))
    return next(((lo,hi-w) for lo,hi in merged if lo<=x and x+w<=hi),None)


def gait(p):
    u=p.u
    edge=min(u,1-u)
    if edge<.021:
        return "idle",0.
    if edge<.061:
        return "turn",0.
    if edge<.085:
        return "ready",0.
    distance=p.path if p.path is not None else 812.
    steps=max(2,round(distance/203.))
    phase=travel(u)*steps
    index=int(phase)
    frac=phase-index
    if p.name=="jog":
        return ("sprint" if frac<.4 else "run" if frac>.63 else "fly"),40*sin(pi*frac)
    sequence=("forward","plant","cross","knee","opposite","push","passing","short")
    return sequence[int(phase*4+.5)%len(sequence)],0.


def special(p):
    if p.name in ("jog","walk"):
        return gait(p)
    if p.name=="turnaround":
        keys=("idle","turn","ready","rear","back","rear","ready","turn","idle")
        return keys[min(8,max(0,int(p.u*9)))],0.
    key=REST.get(p.name)
    if key:
        edge=min(p.u,1-p.u)
        if edge<.022:
            return "idle",0.
        if edge<.083:
            return ("gather" if key=="stretch" else "bend"),0.
        if key=="desk" and edge<.23:
            return "rubbing",0.
        if key=="knees" and .48<p.u<.76:
            return "drowsy",0.
        if key=="story" and edge<.165:
            return "knees",0.
        return key,0.
    return None


def sample(key,p,scale,lift=0.):
    if key=="idle":
        from .idle_rig import sample_idle
        return sample_idle(p,scale,living=True)
    image,alpha,rect=asset(key)
    axis,crown,top,height=ANCHORS[key]
    # Body and halo are separate layers, never mirror the asymmetric halo.
    direction=-1 if (p.direction<0 or (p.name=="turnaround" and p.u>5/9)) else 1
    size=1328*height/rect.height()
    # Long flying hair needs its own optical centre when the runner turns.
    margin=605/size
    axis=max(rect.right()-margin,min(rect.left()+margin,axis))
    root=QTransform().translate(576,GROUND-lift).scale(size*direction,size).translate(-axis,-rect.bottom())
    stage=(QTransform().translate(PET_W*scale/2,BUBBLE_BAND+SOLE*scale)
           .scale(RATIO*scale,RATIO*scale).translate(-576,-GROUND))
    split=key in ("desk","rubbing","knees","drowsy","story","stretch")
    upper=root
    if split:
        rest="sleep" if key in ("desk","drowsy") else "relax"
        lean=.36*sin(1.57*p.t)
        if key=="stretch":
            lean+=1.25*sin(p.phase)
        upper=pivot(axis,270,lean,dy=-1.65*life.breath(p.t,rest))*root
    x,y=upper.map(float(crown),float(top))
    angle,dx,dy=life.halo(p,key)
    halo=place(-209,-238,.475)*QTransform().rotate(angle)
    halo*=QTransform().translate(x+dx,y+dy)
    ring,mask,box=load_idle()["halo"]
    zone=QPainterPath()
    zone.addRect(0,0,512,top+185)
    layers=(CharacterLayer(ring,mask,halo*stage,"halo",rect=box,name="halo"),
            CharacterLayer(image,alpha,root*stage,"body",rect=rect,name=key,head_zone=zone))
    if split:
        low,mask,box=asset(key+"-base")
        high,hm,hbox=asset(key+"-top")
        layers=(layers[0],CharacterLayer(low,mask,root*stage,"body",rect=box,name="rest-base"),
                CharacterLayer(high,hm,upper*stage,"body",rect=hbox,name=key,head_zone=zone))
    return CharacterFrame(layers,QRectF(0,BUBBLE_BAND,PET_W*scale,PET_H*scale),detail_scale=2.)
