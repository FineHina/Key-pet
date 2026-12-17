"""Build KEI from the public runtime files. Never bundle preferences or databases."""
from pathlib import Path
import sys
import subprocess
import json
import shutil

ROOT=Path(__file__).resolve().parents[1]


def build(out):
    pack=out/"KEI"
    if pack.exists():
        raise SystemExit("Choose a new build directory")
    out.mkdir(parents=True,exist_ok=True)
    work=out/"work"
    work.mkdir(exist_ok=True)
    args=[sys.executable,"-m","PyInstaller","--onedir","--windowed","--noupx",
          "--name","KEI","--icon",str(ROOT/"assets/character/kei/kei_avatar_default.png"),
          "--distpath",str(out),"--workpath",str(work),"--specpath",str(work),
          "--log-level","WARN"]
    for mod in ("tkinter","matplotlib","pandas","IPython","pytest","scipy","PyQt5","PyQt6",
                "torch","numba","notebook","jupyter","sphinx","setuptools"):
        args+=["--exclude-module",mod]
    subprocess.run([*args,"main.py"],cwd=ROOT,check=True)
    def include(f):
        dest=pack/"_internal"/f.relative_to(ROOT)
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(f,dest)
    for folder in ("character","ui","differentials","interaction","pet_v2","pet_v3","pet_v4"):
        for f in (ROOT/"assets"/folder).rglob("*"):
            if f.suffix.lower() not in (".png",".json",".svg",".webp",".jpg"):continue
            if folder=="pet_v3" and f.parent.name not in ("parts","layers"):continue
            if folder=="pet_v4" and f.parent.name!="parts":continue
            include(f)
    include(ROOT/"bubbles.json")
    manifest=ROOT/"voice_manifest.json"
    include(manifest)
    for entry in json.loads(manifest.read_text(encoding="utf-8"))["sources"].values():
        f=(ROOT/entry["file"]).resolve()
        if not f.is_relative_to(ROOT/"voices") or f.suffix.lower() not in (".ogg",".wav",".mp3"):
            raise ValueError("voice path")
        include(f)
    shutil.copy2(ROOT/"LICENSE",pack/"LICENSE")
    shutil.copy2(ROOT/"docs"/"4.0使用说明.md",pack/"4.0使用说明.md")
    print(pack)


if __name__=="__main__":
    build(Path(sys.argv[1]).resolve())
