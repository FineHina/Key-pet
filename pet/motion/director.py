"""Finite actions and continuous pose controls. All times are monotonic seconds."""
from dataclasses import dataclass
from math import pi, sin, cos, tanh
from .timeline import BEATS
from ..behaviors import OBSERVE_DELAY, OBSERVE_RELEASE


@dataclass(frozen=True)
class Motion:
    label: str
    duration: float
    idle: bool = False
    mode: str = "once"


class Repertoire:
    def __init__(self):
        self.clips = {
            "wave": Motion("挥手问候", 1.8),
            "delight": Motion("开心闭眼笑", 1.15),
            "pat": Motion("摸头 · 闭眼", 1.7),
            "halo": Motion("光环共鸣", 1.5),
            "fold": Motion("抱臂抗议", 2.3),
            "peek": Motion("偷偷观察", 3.4, True),
            "comb": Motion("整理头发", 2.6, True),
            "tie": Motion("整理领带", 2.1, True),
            "stretch": Motion("伸个懒腰", 3.5, True),
            "yawn": Motion("揉眼打哈欠", 3.6, True),
            "doze": Motion("点头瞌睡", 4.8, True),
            "sleep": Motion("闭眼睡觉", 9, True),
            "work": Motion("坐姿操作平板", 6),
            "think": Motion("单手托腮思考", 3.5, True),
            "inspect": Motion("前倾歪头观察", 2.6),
            "cake": Motion("吃蛋糕", 3.5),
            "milk_tea_hot": Motion("喝热奶茶", 3.8),
            "milk_tea_cold": Motion("喝冰奶茶", 3.3),
            "receive": Motion("收下礼物", 2.7),
            "walk": Motion("散步步态", 5.2),
            "lift": Motion("提起与落地", 2.5),
            **BEATS,
            "blush": Motion("双手捧脸害羞", 2.6),
            "angry": Motion("双手叉腰生气", 2.3),
            "relax": Motion("坐在方块上休息", 4.8),
            "jog": Motion("轻快小跑", 3.4),
            "turnaround": Motion("转身回望", 2.4),
            "hug_knees": Motion("抱膝小憩", 5.4),
            "desk_nap": Motion("趴桌午睡", 6.8),
            "story_time": Motion("坐读故事", 5.8),
            "clap": Motion("拍手庆祝", 2.25),
            "dodge": Motion("躲开指尖", 1.5),
            "tidy": Motion("整理外套", 2.2),
            "decline": Motion("轻轻谢绝", 2.5),
            "full": Motion("吃饱啦", 3.1),
        }

    def __iter__(self):
        return iter(self.clips)

    def __len__(self):
        return len(self.clips)

    def __getitem__(self, name):
        return self.clips[name]

    @property
    def metadata(self):
        return self.behavior_metadata()

    def behavior_metadata(self):
        return {name: vars(clip) for name, clip in self.clips.items()}


def ease(value):
    u = min(max(value, 0.), 1.)
    return u*u*(3-2*u)


def envelope(u, edge=.22):
    return ease(u/edge)*ease((1-u)/edge)


def observation(t, state):
    obs = state.get("observation")
    if not obs:
        return 0.
    end = obs.get("end")
    weight = ease(((min(t, end) if end is not None else t)-obs["start"]-OBSERVE_DELAY)/.32)
    return weight if end is None else weight*(1-ease((t-end)/OBSERVE_RELEASE))


def action_at(t, st, repertoire):
    if st.get("dragging"):
        return "drag", (t-st.get("drag_start", t)), 1.
    animation = st.get("animation")
    if animation and animation["clip"] in repertoire.clips:
        name = animation["clip"]
        u = (t-animation["t0"])/repertoire[name].duration
        return name, u, envelope(u)
    action = st.get("reaction") or st.get("idle_action")
    if not action and st.get("thinking") is not None:
        age = t-st["thinking"]
        return "think",.5,ease((age-.38)/.32)
    if action:
        u = (t-action["t0"])/action["dur"]
        return action.get("item", action["kind"]), u, envelope(u)
    return "", 0., 0.


class Pose:
    """Independent tracks, expressed in design pixels and joint angles."""
    def __init__(self, t, st, repertoire):
        name, u, k = action_at(t, st, repertoire)
        self.name, self.u, self.k = name, u, k
        self.duration = None
        if st.get("animation") and name in repertoire.clips:
            self.duration = repertoire[name].duration
        elif name == "relax" and st.get("reaction"):
            self.duration = st["reaction"]["dur"]
        self.previous = None
        self.t = t
        phase = u*2*pi
        self.phase = phase
        self.mood = st.get("expression", "default")
        self.face_override = st.get("face_override")
        self.v4 = False
        self.path = st.get("walk_path")
        self.reaction_duration = (st.get("reaction") or {}).get("dur")
        self.beat = BEATS.get(name)
        self.joints = self.beat.sample(u) if self.beat else None
        self.eye = ""
        self.mouth = ""
        self.closure = st.get("closure",float(st.get("blink",False)))
        self.lid_progress = min(1., max(0., self.closure / .78))
        self.blink = self.lid_progress >= 1.
        self.voice = st.get("voice_level", 0.)
        self.gx, self.gy = st.get("gaze", (0., 0.))
        self.track = st.get("head_track", self.gx)
        self.work = st.get("focus_weight", float(st.get("focus_quiet", False)))
        if name == "work":
            self.work = max(self.work, k)
        elif name and name not in ("nod", "warm_nod", "tilt", "look", "sway"):
            self.work *= 1-k
        self.rest = k if name in ("sleep", "relax") else 0.
        self.sit = max(self.rest, self.work)
        quiet = 1-.78*self.sit
        observe = max(observation(t, st), k if name == "inspect" else 0.)
        self.drag_elapsed = max(0., t-st.get("drag_start",t)) if name in ("drag","land") else 0.
        self.drag_lag = st.get("drag_lag", tanh(st.get("sway",0.)/7) if name in ("drag","land") else 0.)
        self.vertical_lag = st.get("vertical_lag",0.)
        self.turn_lag = st.get("turn_lag",0.)
        release = st.get("released_at")
        if release is None and name=="land" and st.get("reaction"):
            release = st["reaction"]["t0"]
        self.since_release = t-release if release is not None else -1.
        self.drag = float(name == "drag")
        self.land = 0.
        if name == "lift":
            self.drag = ease(u*6)*(1-ease((u-.67)*9))
            self.land = sin(pi*min(1., max(0., (u-.76)*4.2)))
        if name == "land":
            self.land = sin(pi*u)
        self.walk = k if name == "walk" else 0.
        self.stride = sin(phase*6)*self.walk
        self.direction = st.get("direction", 1) if name in ("walk","jog") else 1
        self.jump = 0.
        if name == "delight":
            self.jump = max(0., sin(pi*(u-.12)/.6))*k
        if st.get("hop_t0") is not None:
            self.jump = max(0., sin(pi*(t-st["hop_t0"])/.55))*(1.25 if st.get("hop_big") else .75)
        self.breath = 3.6*sin(t*1.86)*quiet
        self.dy = 34*self.sit-29*self.jump+14*self.land-5*abs(self.stride)
        self.sway = st.get("sway", 0.)+sin(t*3.7)*self.drag*3
        self.lean = 2.2*self.stride
        self.tilt = 1.65*sin(t*1.1+.65)*quiet+4.4*self.track+8*observe
        self.nod = 1.6*sin(t*1.86+.6)+7*observe+6*self.work
        self.zoom = 1+.046*observe+.045*self.work
        self.tilt += 5*self.work
        self.glint = k if name in ("halo","warm_nod","delight","receive","proud") else 0.
        self.air = quiet*sin(t*1.55)+self.sway*.45+2*self.jump-3*self.land
        self.press = bool(st.get("pressed") and not self.drag)
        if self.press:
            self.nod += 5
        if name in ("look","sway","peek","embarrassed","tilt","blush","curious","pat","think","comb"):
            d = sin(phase) if name in ("look","sway","peek","blush") else 1
            self.tilt += k*d*(10 if name != "think" else -10)
            self.lean += 3*d*k
            if name in ("look","peek","think"):
                self.gx, self.gy = d*k, -k
        if name in ("nod","warm_nod","receive","hop","tie","pat"):
            self.nod += 10*sin(pi*u)*k
        if name == "yawn":
            self.tilt += k*(13+2*sin(phase*2))
            self.nod += k*(5-3*sin(phase*3))
        if name == "wave":
            self.tilt -= 6*k
        if name in ("head_lift","proud","stretch","delight"):
            self.nod -= 9*k
        if name in ("angry","dark_angry","shake"):
            self.tilt += 6*sin(phase*2)*k
        if name == "blush" and k>.2:
            self.mood = "blush"
        if name in ("fold", "angry") and k>.2:
            self.mood = "angry"
        if self.mood in ("angry","dark_angry"):
            self.gx = -.8
        if name in ("sleep","relax","doze"):
            dip = self.rest if self.rest else k*(.5-.5*cos(phase*2))
            self.nod += 16*dip
            self.tilt -= 12*dip
            if dip>.35:
                self.eye = "closed"
        if name in ("pat","stretch","yawn") and k>.42 or st.get("petting"):
            self.eye = "closed"
            self.mouth = "o" if name == "yawn" else "smile"
            self.mood = "blush"
        if name in ("wave","delight","receive","proud") and k>.25 and self.mood not in ("angry","dark_angry"):
            self.mood = "happy" if name == "delight" else "smile"
        if self.work:
            self.gy = self.work
            self.gx *= 1-self.work
        if self.drag:
            self.mouth = "o"
            self.mood = "embarrassed"
        if name in ("cake","milk_tea_hot","milk_tea_cold") and .34<u<.81:
            self.eye = "closed"
            self.mouth = "o" if name!="cake" or u<.54 else "smile"

        if self.beat:
            self.tilt += self.joints[0]
            self.nod += self.joints[1]
            if k>.2 and self.mood=="default":
                self.mood = self.beat.mood
            if name=="read":
                self.gx,self.gy = k*sin(phase*2),k
            if (name=="bow" and .26<u<.74 or name=="sneeze" and .44<u<.75
                    or name=="peek_face" and .18<u<.55 or name=="music" and k>.5):
                self.eye = "closed"
            if name in ("dance","stretch_side","cheer"):
                self.lean = self.joints[0]*.42
                self.dy -= k*9*abs(sin(phase*2))

    def ease_from(self, previous, progress):
        # Ease joint angles, never cross-fade complete images or hit maps.
        self.previous = {side: previous.arm(side) for side in (-1,1)}
        self.mix = ease(progress)
        for key in ("dy","tilt","nod","lean","zoom","sit","breath","air","drag","sway"):
            start = getattr(previous,key)
            setattr(self,key,start+(getattr(self,key)-start)*self.mix)

    def arm(self, side):
        a,b,palm = self._arm(side)
        # Relaxed posture: left sleeve down, opposite hand at the tie.
        if not self.drag and self.mood not in ("angry","dark_angry"):
            relaxed = self.name in ("look","sway","peek","inspect","tilt","embarrassed","halo","land","doze")
            holding = side>0 and self.name in ("pat","comb","think","blush")
            settle = (1. if relaxed or holding else 1-self.k)*(1-self.work)
            if side>0:
                a += (9+.7*self.air-a)*settle
                b += (-139+1.3*self.air-b)*settle
            else:
                a += (16+.8*self.air-a)*settle
                b += (-7-b)*settle
        if self.previous:
            x,y,was_open = self.previous[side]
            a = x+(a-x)*self.mix
            b = y+(b-y)*self.mix
            if self.mix<.5:
                palm = was_open
        return a,b,palm

    def _arm(self, side):
        """Two joint rotations in local (left arm) space. Positive turns out."""
        name, u, k = self.name, self.u, self.k
        a = 16 + side*24*self.stride + 1.5*self.air
        b = -5
        palm = False
        if self.work>.001 and not self.drag:
            return a+26*self.work, (-158+3*sin(self.t*5) if side<0 else -138)*self.work, False
        if self.drag:
            return a+55*self.drag+4*side*self.sway, -16, True
        if self.joints:
            start = 2 if side<0 else 4
            return self.joints[start], self.joints[start+1],name in ("dance","see_you","head_lift") and k>.5
        if self.mood in ("angry","dark_angry"):
            return 1, -97, False
        if name == "yawn":
            return (108 if side<0 else 94), (119 if side<0 else -235), False
        if name == "wave" and side<0:
            a += 51*k
            b += (98+15*sin(self.phase*3))*k
            palm = True
        elif name in ("stretch","delight","hop"):
            a += (113 if name=="stretch" else 58)*k
            b += 28*k
            palm = True
        elif name in ("comb","think","tie","blush","pat") and side<0:
            if name=="comb":
                a += (23+9*sin(self.phase))*k
                b += (139+8*cos(self.phase))*k
            else:
                a += (1 if name=="tie" else -34)*k
                b -= (122 if name=="tie" else 145)*k
        elif name in ("receive","cake","milk_tea_hot","milk_tea_cold"):
            a += 16*k
            b -= (126 if name=="receive" else 135)*k
            if name=="cake" and side>0:
                b -= 31*envelope((u-.2)/.52,.35)
        elif name in ("proud","curious","warm_nod"):
            b -= 88*k
        elif name in ("sleep","relax"):
            b -= 63*k
        return a,b,palm and (k>.3 or self.drag>0)
