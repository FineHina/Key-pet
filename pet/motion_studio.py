"""Independent pose inspector. Does not emit gestures, play sound or mutate the pet."""
import time
from PySide6.QtCore import Qt, QPointF, QTimer
from PySide6.QtGui import QPainter, QColor, QPen
from PySide6.QtWidgets import (
    QWidget,QPushButton,QHBoxLayout,QVBoxLayout,QLabel,QComboBox,QSlider,QCheckBox,
)
from .scene import BUBBLE_BAND
from .gesture_rig import KEYS
from .ensemble import POSES
from .joint_rig import AXES
from .life import ROOTS
from .faces import TITLES as LABELS
from .character_art import brand_icon


class Canvas(QWidget):
    def __init__(self, studio):
        super().__init__()
        self.studio = studio
        self.setMinimumSize(305,325)
        self.setMouseTracking(True)
        self.frame = None

    def paintEvent(self, event):
        ui = self.studio
        scale = min(self.width()/478, self.height()/658)
        self.origin = QPointF(self.width()/2-223*scale,
                              self.height()/2-290*scale-BUBBLE_BAND)
        elapsed = ui.slider.value()/1000
        state = {"animation":{"clip":ui.actions.currentData(),"t0":0},
                 "expression":ui.face.currentData()}
        if ui.face.currentData()!="default":
            state["face_override"]=ui.face.currentData()
            if ui.scene.idle_v3 and ui.scene.release_v4:
                state["expression"]="default"
        if state["animation"]["clip"] in POSES or state["animation"]["clip"] in KEYS:
            # Reproducible blink timing even when single-stepping in the studio.
            state["closure"] = float(abs((elapsed % 3.1)-1.06)<.058)
        self.frame = ui.scene.sample(elapsed,state,scale)
        with QPainter(self) as painter:
            painter.setRenderHints(QPainter.SmoothPixmapTransform | QPainter.Antialiasing)
            painter.fillRect(self.rect(),QColor("#303047" if ui.dark.isChecked() else "#f2eff8"))
            painter.translate(self.origin)
            self.frame.paint(painter)
            if ui.debug.isChecked():
                controls={"relaxed":(170,328),"upper":(170,328),"sleeve":(170,380),"head":(223,296),
                          "boot":(191,480),"halo":(223,72),"thigh":(191,436)}
                if any(layer.name=="forelock" for layer in self.frame.layers):
                    controls = {"head":(738,926), "halo":(440,288), "torso":(573,820),
                                "upper-l":(396,352), "upper-r":(748,352),
                                "sleeve-l":(343,482), "sleeve-r":(801,482),
                                "hand-l":(210,705), "hand-r":(934,705),
                                "boot-l":(466,1052), "boot-r":(680,1052),
                                "forelock":(760,420), "bow":(259,576), "brush":(424,703),
                                "coat-l":(405,550), "coat-r":(739,550),
                                "curl-l":(415,900), "curl-r":(1060,900)}
                painted = next((l.name for l in self.frame.layers if l.name in POSES), None)
                if painted and self.frame.detail_scale == 2.:
                    spec = POSES[painted]
                    controls = {painted: spec.joint, "halo": (440,288), "base": (spec.axis,spec.sole)}
                    controls.update({"joint-"+k:v for k,v in AXES.get(painted,{}).items()})
                gesture = next((l.name for l in self.frame.layers if l.name in KEYS),None)
                if gesture and self.frame.detail_scale == 2.:
                    key = KEYS[gesture]
                    controls = {"head": key.joint, "halo": (440,288),
                                gesture: (key.axis,key.sole)}
                if (painted or gesture) in ROOTS:
                    left,right,top=ROOTS[painted or gesture]
                    controls.update({"tips-l":(left,top),"tips-r":(right,top)})
                for layer in self.frame.layers:
                    if layer.name in controls:
                        point=layer.transform.map(QPointF(*controls[layer.name]))
                        painter.setPen(QPen(QColor("#673573"),1))
                        painter.setBrush(QColor("#52f5ed"))
                        painter.drawEllipse(point,4,4)

    def mouseMoveEvent(self,event):
        if self.frame:
            region=self.frame.hit_region(event.position()-self.origin)
            self.studio.hit.setText({"head":"头部","body":"身体","halo":"光环"}.get(region,"穿透"))


class MotionStudio(QWidget):
    def __init__(self,scene):
        super().__init__()
        self.scene=scene
        self.setWindowTitle("KEI  ·  动作工作台")
        self.setWindowIcon(brand_icon())
        self.resize(540,675)
        self.setStyleSheet("""
            QWidget{background:#fbfaff;color:#302943;font:14px "Microsoft YaHei UI";}
            QComboBox,QPushButton{background:white;padding:6px 10px;border:1px solid #ddd8ec;border-radius:6px;}
            QPushButton:hover{background:#fceaf4;}
            QPushButton#play{background:#ac275e;color:white;border:0;padding:7px 16px;}
            QSlider::groove:horizontal{height:5px;background:#e5e0ed;border-radius:2px;}
            QSlider::sub-page:horizontal{background:#d03578;}
            QSlider::handle:horizontal{width:12px;background:#a11f57;border-radius:6px;margin:-4px 0;}
        """)
        root=QVBoxLayout(self)
        root.setContentsMargins(16,16,16,16)
        root.setSpacing(12)
        top=QHBoxLayout()
        root.addLayout(top)
        self.actions=QComboBox()
        for i,(key,clip) in enumerate(scene.animations.clips.items(),1):
            self.actions.addItem(f"{i:02}  {clip.label}",key)
        self.face=QComboBox()
        for key,label in LABELS.items():
            self.face.addItem(label,key)
        top.addWidget(self.actions,2)
        top.addWidget(self.face,1)
        self.canvas=Canvas(self)
        root.addWidget(self.canvas,1)
        status=QHBoxLayout()
        root.addLayout(status)
        self.dark=QCheckBox("深色背景")
        self.debug=QCheckBox("关节位置")
        self.hit=QLabel("穿透")
        self.counter=QLabel()
        for w in (self.dark,self.debug,QLabel("命中"),self.hit):
            status.addWidget(w)
        status.addStretch()
        status.addWidget(self.counter)
        self.slider=QSlider(Qt.Horizontal)
        root.addWidget(self.slider)
        bottom=QHBoxLayout()
        root.addLayout(bottom)
        self.play=QPushButton("暂停")
        self.play.setObjectName("play")
        self.speed=QComboBox()
        for speed in (1,.5,.25):
            self.speed.addItem(f"{speed} ×",speed)
        prev,nxt = QPushButton("上一帧"),QPushButton("下一帧")
        for w in (self.play,prev,nxt,self.speed):
            bottom.addWidget(w)
        self.timer=QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.tick)
        self.play.clicked.connect(lambda:self.running(not self.timer.isActive()))
        prev.clicked.connect(lambda:self.step(-1))
        nxt.clicked.connect(lambda:self.step(1))
        self.slider.sliderPressed.connect(lambda:self.running(False))
        self.slider.valueChanged.connect(self.refresh)
        self.actions.currentIndexChanged.connect(self.reset)
        self.speed.currentIndexChanged.connect(self.sync)
        self.face.currentIndexChanged.connect(self.canvas.update)
        self.dark.toggled.connect(self.canvas.update)
        self.debug.toggled.connect(self.canvas.update)
        self.reset()

    def reset(self):
        clip=self.scene.animations[self.actions.currentData()]
        self.slider.setRange(0,round(clip.duration*1000))
        self.slider.setValue(0)
        self.sync()
        self.refresh()

    def sync(self):
        self.start=time.monotonic()
        self.offset=self.slider.value()

    def running(self,run):
        self.sync()
        self.play.setText("暂停" if run else "播放")
        if run:
            self.timer.start()
        else:
            self.timer.stop()

    def showEvent(self,event):
        self.running(True)
        super().showEvent(event)

    def hideEvent(self,event):
        self.running(False)
        super().hideEvent(event)

    def step(self,direction):
        self.running(False)
        current = round(self.slider.value()*.03)
        self.slider.setValue(round((current+direction)*1000/30))

    def tick(self):
        t=self.offset+(time.monotonic()-self.start)*1000*self.speed.currentData()
        self.slider.setValue(round(t%self.slider.maximum()))

    def refresh(self):
        self.counter.setText(f"{self.slider.value()/1000:.2f} / {self.slider.maximum()/1000:.2f} s")
        self.canvas.update()