# -*- coding: utf-8 -*-
"""Compilador portable de DeemixAccess con PyInstaller (Windows y macOS)."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def main():
    dist_dir = BASE_DIR / "dist"
    build_dir = BASE_DIR / "build"
    for p in (build_dir,):
        if p.exists():
            shutil.rmtree(p, ignore_errors=True)

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--windowed",
        "--name", "DeemixAccess",
        "--collect-all", "deemix",
        "--collect-all", "deezer",
        "--collect-all", "accessible_output2",
        "--add-data", f"{BASE_DIR / 'data' / 'docs'}{os.pathsep}data/docs",
    ]
    if sys.platform == "darwin":
        cmd.extend(["--osx-bundle-identifier", "com.deemixaccess.app"])
        if "--universal2" in sys.argv[1:]:
            cmd.extend(["--target-arch", "universal2"])
    cmd.append(str(BASE_DIR / "main.py"))

    print("Ejecutando:", " ".join(cmd))
    res = subprocess.run(cmd, cwd=BASE_DIR)
    if res.returncode != 0:
        sys.exit(res.returncode)

    if sys.platform == "darwin":
        app_bundle = dist_dir / "DeemixAccess.app"
        target = app_bundle / "Contents" / "Resources" if app_bundle.is_dir() else dist_dir / "DeemixAccess"
    else:
        target = dist_dir / "DeemixAccess"

    if target.is_dir():
        for fn in ("MANUAL.md", "TECLAS.md", "README.md", "version.json"):
            src = BASE_DIR / fn
            if src.is_file():
                shutil.copy2(src, target / fn)
        salida = (dist_dir / "DeemixAccess.app") if (sys.platform == "darwin" and (dist_dir / "DeemixAccess.app").is_dir()) else target
        print(f"Compilación completada en: {salida}")


if __name__ == "__main__":
    main()
