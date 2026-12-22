# -*- coding: utf-8 -*-
"""Empaqueta dist/DeemixAccess en DeemixAccess.zip verificando coherencia de versión."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from app.core.version import APP_VERSION


def _verificar_version_exe(dist_app: Path, expected_version: str):
    if sys.platform != "win32":
        return
    exe_path = dist_app / "DeemixAccess.exe"
    if not exe_path.is_file():
        raise SystemExit(f"[ERROR] No existe {exe_path}")
    fd, tmp_ver = tempfile.mkstemp(prefix="deemix_ver_", suffix=".txt")
    os.close(fd)
    try:
        res = subprocess.run([str(exe_path), f"--write-version={tmp_ver}"], timeout=25)
        if res.returncode != 0:
            raise SystemExit(f"[ERROR] DeemixAccess.exe devolvió código {res.returncode} al comprobar versión.")
        actual = Path(tmp_ver).read_text(encoding="utf-8").strip()
        if actual != expected_version:
            raise SystemExit(
                f"[ERROR] Desajuste de versión: DeemixAccess.exe reporta '{actual}', "
                f"pero APP_VERSION es '{expected_version}'. Vuelve a ejecutar build_exe.py."
            )
        print(f"[OK] Ejecutable verificado: DeemixAccess.exe reporta v{actual}")
    finally:
        try:
            os.remove(tmp_ver)
        except OSError:
            pass


def main():
    base_dir = Path(__file__).resolve().parent
    dist_app = base_dir / "dist" / "DeemixAccess"
    if not dist_app.is_dir():
        raise SystemExit(f"[ERROR] No existe {dist_app}. Ejecuta primero: python build_exe.py")

    version_json = base_dir / "version.json"
    if not version_json.is_file():
        raise SystemExit("[ERROR] No existe version.json en la raíz del proyecto.")
    ver_meta = json.loads(version_json.read_text(encoding="utf-8"))
    json_ver = str(ver_meta.get("version", "")).strip()
    if json_ver != APP_VERSION:
        raise SystemExit(
            f"[ERROR] version.json indica '{json_ver}', pero app/core/version.py indica '{APP_VERSION}'."
        )

    _verificar_version_exe(dist_app, APP_VERSION)

    for fn in ("MANUAL.md", "TECLAS.md", "README.md", "version.json"):
        src = base_dir / fn
        if src.is_file():
            shutil.copy2(src, dist_app / fn)

    zip_path = base_dir / "DeemixAccess.zip"
    if zip_path.exists():
        zip_path.unlink()

    print("Comprimiendo dist/DeemixAccess en DeemixAccess.zip...")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, _dirs, files in os.walk(dist_app):
            for f in files:
                full_path = Path(root) / f
                rel_path = full_path.relative_to(dist_app)
                parts = rel_path.parts
                if "config" in parts or "logs" in parts or "Descargas" in parts:
                    continue
                arc_name = str(Path("DeemixAccess") / rel_path)
                zf.write(full_path, arc_name)

    with zipfile.ZipFile(zip_path, "r") as zf:
        bundled_ver = json.loads(zf.read("DeemixAccess/version.json").decode("utf-8")).get("version", "")
        if bundled_ver != APP_VERSION:
            raise SystemExit(
                f"[ERROR] DeemixAccess/version.json dentro del ZIP tiene '{bundled_ver}', se esperaba '{APP_VERSION}'."
            )

    size_mb = zip_path.stat().st_size / (1024 * 1024)
    print(f"Paquete generado y verificado correctamente: {zip_path} ({size_mb:.2f} MB, v{APP_VERSION})")


if __name__ == "__main__":
    main()
