# -*- coding: utf-8 -*-
"""Empaqueta dist/DeemixAccess en DeemixAccess.zip excluyendo datos personales del usuario."""

import os
import shutil
import zipfile
from pathlib import Path


def main():
    base_dir = Path(__file__).resolve().parent
    dist_app = base_dir / "dist" / "DeemixAccess"
    if not dist_app.is_dir():
        raise SystemExit(f"[ERROR] No existe {dist_app}. Ejecuta primero: python build_exe.py")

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

    size_mb = zip_path.stat().st_size / (1024 * 1024)
    print(f"Paquete generado correctamente: {zip_path} ({size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
