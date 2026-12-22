# -*- coding: utf-8 -*-
"""Compilador portable de DeemixAccess con PyInstaller (Windows y macOS)."""

import argparse
import os
import plistlib
import shutil
import stat
import subprocess
import sys
import tempfile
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


def _rmtree_force(path: Path):
    if not path.exists():
        return

    def _onexc(func, p, _exc):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except Exception:
            pass

    shutil.rmtree(path, onexc=_onexc)


def main():
    parser = argparse.ArgumentParser(description="Compila DeemixAccess con PyInstaller.")
    parser.add_argument("--universal2", action="store_true", help="Compila binario universal2 en macOS.")
    parser.add_argument("--target-arch", default="", help="Arquitectura objetivo en macOS (x86_64, arm64, universal2).")
    args = parser.parse_args()

    dist_dir = BASE_DIR / "dist"
    build_dir = BASE_DIR / "build"
    _rmtree_force(build_dir)

    use_temp_win = (sys.platform == "win32")
    temp_root = Path(tempfile.mkdtemp(prefix="deemix_pyi_")) if use_temp_win else None
    pyi_dist = (temp_root / "dist") if temp_root else dist_dir
    pyi_work = (temp_root / "build") if temp_root else build_dir

    try:
        cmd = [
            sys.executable, "-m", "PyInstaller",
            "--noconfirm",
            "--windowed",
            "--name", APP_NAME,
            "--distpath", str(pyi_dist),
            "--workpath", str(pyi_work),
            "--collect-all", "deemix",
            "--collect-all", "deezer",
            "--collect-all", "spotipy",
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

        if use_temp_win:
            src_app = pyi_dist / APP_NAME
            dst_app = dist_dir / APP_NAME
            dst_app.mkdir(parents=True, exist_ok=True)
            _rmtree_force(dst_app / "_internal")
            exe_dst = dst_app / f"{APP_NAME}.exe"
            if exe_dst.exists():
                os.chmod(exe_dst, stat.S_IWRITE)
                exe_dst.unlink()
            stale_dist_zip = dist_dir / f"{APP_NAME}.zip"
            if stale_dist_zip.is_file():
                try:
                    stale_dist_zip.unlink()
                except Exception:
                    pass
            shutil.copytree(src_app, dst_app, dirs_exist_ok=True)
            target = dst_app
        elif sys.platform == "darwin":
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
    finally:
        if temp_root:
            _rmtree_force(temp_root)


if __name__ == "__main__":
    main()
