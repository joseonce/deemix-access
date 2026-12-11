# -*- coding: utf-8 -*-
"""Compilador portable de DeemixAccess con PyInstaller (Windows y macOS)."""

import argparse
import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

from app.core.version import APP_NAME, APP_VERSION

BASE_DIR = Path(__file__).resolve().parent


def _patch_macos_info_plist(app_bundle: Path):
    """Configura Info.plist del paquete .app para VoiceOver y Cocoa Retina."""
    plist_path = app_bundle / "Contents" / "Info.plist"
    if not plist_path.is_file():
        return
    with plist_path.open("rb") as f:
        data = plistlib.load(f)
    data["NSPrincipalClass"] = "NSApplication"
    data["NSHighResolutionCapable"] = True
    data["CFBundleName"] = APP_NAME
    data["CFBundleDisplayName"] = APP_NAME
    data["CFBundleIdentifier"] = "com.deemixaccess.app"
    data["CFBundleShortVersionString"] = APP_VERSION
    data["CFBundleVersion"] = APP_VERSION
    data["LSApplicationCategoryType"] = "public.app-category.music"
    with plist_path.open("wb") as f:
        plistlib.dump(data, f)


def main():
    parser = argparse.ArgumentParser(description="Compila DeemixAccess con PyInstaller.")
    parser.add_argument("--universal2", action="store_true", help="Compila binario universal2 en macOS.")
    parser.add_argument("--target-arch", default="", help="Arquitectura objetivo en macOS (x86_64, arm64, universal2).")
    args = parser.parse_args()

    dist_dir = BASE_DIR / "dist"
    build_dir = BASE_DIR / "build"
    if build_dir.exists():
        shutil.rmtree(build_dir, ignore_errors=True)

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--windowed",
        "--name", APP_NAME,
        "--collect-all", "deemix",
        "--collect-all", "deezer",
        "--collect-all", "accessible_output2",
        "--add-data", f"{BASE_DIR / 'data' / 'docs'}{os.pathsep}data/docs",
    ]
    if sys.platform == "darwin":
        cmd.extend([
            "--collect-all", "wx",
            "--collect-all", "appscript",
            "--osx-bundle-identifier", "com.deemixaccess.app",
        ])
        arch = "universal2" if args.universal2 else args.target_arch.strip()
        if arch:
            cmd.extend(["--target-arch", arch])
    cmd.append(str(BASE_DIR / "main.py"))

    print("Ejecutando:", " ".join(cmd))
    res = subprocess.run(cmd, cwd=BASE_DIR)
    if res.returncode != 0:
        sys.exit(res.returncode)

    if sys.platform == "darwin":
        app_bundle = dist_dir / f"{APP_NAME}.app"
        if app_bundle.is_dir():
            _patch_macos_info_plist(app_bundle)
            target = app_bundle / "Contents" / "Resources"
        else:
            target = dist_dir / APP_NAME
    else:
        target = dist_dir / APP_NAME

    if target.is_dir():
        for fn in ("MANUAL.md", "TECLAS.md", "README.md", "version.json"):
            src = BASE_DIR / fn
            if src.is_file():
                shutil.copy2(src, target / fn)
        salida = (dist_dir / f"{APP_NAME}.app") if (sys.platform == "darwin" and (dist_dir / f"{APP_NAME}.app").is_dir()) else target
        print(f"Compilación completada en: {salida}")


if __name__ == "__main__":
    main()
