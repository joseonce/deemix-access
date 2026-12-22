# -*- coding: utf-8 -*-
"""Crea o actualiza la Release en GitHub y sube DeemixAccess.zip (y macOS ZIP si existe)."""

import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from app.core.version import APP_VERSION


REPO_OWNER = "joseonce"
REPO_NAME = "deemix-access"


def _extract_token(text: str) -> str | None:
    m = re.search(r"(gh[pousr]_[A-Za-z0-9_]+|github_pat_[A-Za-z0-9_]+)", text or "")
    return m.group(1) if m else None


def get_token():
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        return token.strip()

    base_dir = Path(__file__).resolve().parent
    env_file = base_dir / ".env"
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("GITHUB_TOKEN="):
                return line.split("=", 1)[1].strip().strip("'\"")

    for folder in (base_dir, base_dir.parent):
        if folder.is_dir():
            for p in folder.iterdir():
                if p.is_file() and p.name.lower().startswith("github_token"):
                    found = _extract_token(p.read_text(encoding="utf-8"))
                    if found:
                        return found

    try:
        res = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=5)
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except Exception:
        pass
    return None


def _api_request(url: str, token: str, data=None, method: str = "GET", content_type: str | None = None):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": "DeemixAccess-ReleaseUploader/1.0",
    }
    if content_type:
        headers["Content-Type"] = content_type
    if data is not None:
        headers["Content-Length"] = str(len(data))
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw else {}


def _upload_asset(release_data: dict, token: str, file_path: str):
    file_name = os.path.basename(file_path)
    for asset in release_data.get("assets", []):
        if asset.get("name") == file_name:
            print(f"Eliminando asset anterior {file_name} (ID: {asset['id']})...")
            _api_request(
                f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}/releases/assets/{asset['id']}",
                token,
                method="DELETE",
            )
            break

    size_mb = os.path.getsize(file_path) / (1024 * 1024)
    print(f"Subiendo {file_name} ({size_mb:.2f} MB) a GitHub Releases...")
    upload_url = release_data.get("upload_url", "").split("{")[0] + f"?name={file_name}"
    with open(file_path, "rb") as f:
        data = f.read()
    res = _api_request(upload_url, token, data=data, method="POST", content_type="application/zip")
    print(f"[EXITO] Subido: {res.get('browser_download_url')}")


def main():
    token = get_token()
    if not token:
        print("[ERROR] No se encontró GITHUB_TOKEN (ni variable de entorno, ni .env, ni gh auth).")
        sys.exit(1)

    base_dir = os.path.dirname(os.path.abspath(__file__))
    user_data = _api_request("https://api.github.com/user", token)
    print(f"[OK] Autenticado como: {user_data.get('login')}")

    version_file = os.path.join(base_dir, "version.json")
    if not os.path.exists(version_file):
        print("[ERROR] No existe version.json")
        sys.exit(1)

    with open(version_file, "r", encoding="utf-8") as f:
        ver_info = json.load(f)

    version_str = ver_info.get("version", "1.0.0")
    if version_str != APP_VERSION:
        print(f"[ERROR] version.json ({version_str}) no coincide con app/core/version.py ({APP_VERSION}).")
        sys.exit(1)

    win_zip = os.path.join(base_dir, "DeemixAccess.zip")
    if os.path.isfile(win_zip):
        with zipfile.ZipFile(win_zip, "r") as zf:
            zip_ver = json.loads(zf.read("DeemixAccess/version.json").decode("utf-8")).get("version", "")
        if zip_ver != version_str:
            print(
                f"[ERROR] DeemixAccess.zip contiene version.json={zip_ver}, pero se intenta publicar v{version_str}. "
                "Vuelve a ejecutar build_exe.py y build_package.py."
            )
            sys.exit(1)
        print(f"[OK] DeemixAccess.zip verificado para v{zip_ver}")

    tag_name = f"v{version_str}"
    release_name = f"DeemixAccess {tag_name}"

    changelog_lines = ver_info.get("changelog", [])
    relevant_notes = [line for line in changelog_lines if version_str in line] or changelog_lines[:10]
    body_text = "\n".join(f"- {n}" for n in relevant_notes)

    created_as_draft = False
    release_url = f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}/releases/tags/{tag_name}"
    try:
        release_data = _api_request(release_url, token)
        print(f"[INFO] Release existente: {release_data.get('name')} (ID: {release_data.get('id')})")
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        print(f"Creando Release borrador {tag_name} (se publicará al terminar la subida de archivos)...")
        payload = json.dumps({
            "tag_name": tag_name,
            "target_commitish": "main",
            "name": release_name,
            "body": body_text,
            "draft": True,
            "prerelease": False,
        }).encode("utf-8")
        release_data = _api_request(
            f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}/releases",
            token,
            data=payload,
            method="POST",
            content_type="application/json",
        )
        created_as_draft = True
        print(f"[OK] Borrador creado (ID: {release_data.get('id')})")

    mac_zip = os.path.join(base_dir, "DeemixAccess-macOS.zip")
    uploaded = False
    for zp in (win_zip, mac_zip):
        if os.path.isfile(zp):
            _upload_asset(release_data, token, zp)
            uploaded = True

    if not uploaded:
        print("[ERROR] No se encontró DeemixAccess.zip ni DeemixAccess-macOS.zip. Ejecuta build_exe.py y build_package.py primero.")
        sys.exit(1)

    if created_as_draft:
        print(f"Publicando Release {tag_name}...")
        pub_payload = json.dumps({"draft": False}).encode("utf-8")
        release_data = _api_request(
            f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}/releases/{release_data['id']}",
            token,
            data=pub_payload,
            method="PATCH",
            content_type="application/json",
        )
        print(f"[OK] Release publicada: {release_data.get('html_url')}")

    print(f"Página de Release: {release_data.get('html_url')}")


if __name__ == "__main__":
    main()
