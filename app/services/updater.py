# -*- coding: utf-8 -*-
"""Módulo de actualización automática portable para DeemixAccess (basado en GitHub Releases)."""

import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
import webbrowser
import zipfile

import wx

from app.core.paths import get_root_dir
from app.core.speech import speak
from app.core.version import APP_NAME, APP_VERSION
from app.services.update_transaction import UPDATE_SCRIPT
from app.ui.accessible_controls import AccessibleTextCtrl, habilitar_escape_cierre

log = logging.getLogger(__name__)

GITHUB_OWNER = "joseonce"
GITHUB_REPO = "deemix-access"
CHECK_UPDATE_URL = f"https://raw.githubusercontent.com/{GITHUB_OWNER}/{GITHUB_REPO}/main/version.json"
RELEASES_PAGE_URL = f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"


def get_base_dir() -> str:
    """Retorna el directorio base de la aplicación."""
    return str(get_root_dir())


def parse_version(v_str) -> tuple[int, ...]:
    """Convierte cadenas como '1.0.0' o 'v1.2.3' en tupla de enteros para comparar versiones."""
    try:
        clean = str(v_str).strip().lstrip("vV").strip()
        parts = [int(p) for p in clean.split(".") if p.isdigit()]
        return tuple(parts) if parts else (0, 0, 0)
    except Exception:
        return (0, 0, 0)


def confirm_update_ready():
    """Confirma al script transaccional que la nueva versión arrancó correctamente."""
    ready_targets = []
    env_ready = os.environ.pop("DEEMIX_UPDATE_READY", None)
    if env_ready:
        ready_targets.append(env_ready)

    args = sys.argv[1:]
    for i, arg in enumerate(args):
        if arg == "--update-ready" and i + 1 < len(args):
            ready_targets.append(args[i + 1])
        elif arg.startswith("--update-ready="):
            ready_targets.append(arg.split("=", 1)[1])

    for target in ready_targets:
        clean_target = target.strip("'\"")
        if clean_target:
            try:
                os.makedirs(os.path.dirname(os.path.abspath(clean_target)), exist_ok=True)
                with open(clean_target, "w", encoding="utf-8") as f:
                    f.write("ready")
            except Exception:
                pass


def validar_paquete_zip(zip_path: str, expected_version: str = "") -> str:
    """Valida que el paquete ZIP es íntegro y contiene una versión superior a la instalada."""
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())
        if not any(n.endswith("DeemixAccess.exe") for n in names):
            raise RuntimeError(_("El paquete descargado no contiene DeemixAccess.exe."))

        ver_member = None
        for candidate in ("DeemixAccess/version.json", "version.json"):
            if candidate in names:
                ver_member = candidate
                break

        if not ver_member:
            raise RuntimeError(_("El paquete descargado no contiene version.json para verificar la versión."))

        meta = json.loads(zf.read(ver_member).decode("utf-8"))
        zip_ver = str(meta.get("version", "")).strip()
        if not zip_ver:
            raise RuntimeError(_("El archivo version.json del paquete no especifica ninguna versión."))

        if parse_version(zip_ver) <= parse_version(APP_VERSION):
            raise RuntimeError(
                _(
                    "El paquete descargado contiene la versión {0}, que no es superior a tu versión actual ({1}). "
                    "Se canceló la instalación para evitar bucles entre versiones."
                ).format(zip_ver, APP_VERSION)
            )
        if expected_version and parse_version(zip_ver) < parse_version(expected_version):
            raise RuntimeError(
                _(
                    "El paquete descargado corresponde a la versión {0}, pero se esperaba la versión {1}. "
                    "Se canceló la instalación para evitar bucles entre versiones."
                ).format(zip_ver, expected_version)
            )
        return zip_ver


def check_for_app_update(raise_on_error: bool = False):
    """Consulta version.json en GitHub y devuelve los datos si hay versión superior."""
    try:
        req = urllib.request.Request(
            CHECK_UPDATE_URL,
            headers={
                "User-Agent": f"{APP_NAME}/{APP_VERSION} (Portable)",
                "Cache-Control": "no-cache",
                "Pragma": "no-cache",
            },
        )
        with urllib.request.urlopen(req, timeout=8) as response:
            if response.status == 200:
                content = response.read().decode("utf-8")
                data = json.loads(content)
                remote_ver = data.get("version", "0.0.0")
                if parse_version(remote_ver) > parse_version(APP_VERSION):
                    return data
                return None
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        if raise_on_error:
            raise
    except Exception:
        if raise_on_error:
            raise
    return None


def launch_portable_updater(zip_path: str):
    """Lanza el instalador transaccional en segundo plano y cierra la aplicación."""
    if sys.platform != "win32":
        raise RuntimeError(_("La instalación automática directa solo está disponible en Windows."))

    base_dir = get_base_dir()
    work = tempfile.mkdtemp(prefix="deemix_update_")
    try:
        package = os.path.join(work, "package.zip")
        shutil.move(zip_path, package)

        settings = {
            "target": base_dir,
            "work": work,
            "zip": package,
            "token": uuid.uuid4().hex,
            "pid": os.getpid(),
            "entry": os.path.basename(sys.executable) if getattr(sys, "frozen", False) else "main.py",
            "python": None if getattr(sys, "frozen", False) else sys.executable,
        }
        settings_path = os.path.join(work, "settings.json")
        script_path = os.path.join(work, "install.ps1")
        with open(settings_path, "w", encoding="utf-8") as stream:
            json.dump(settings, stream, ensure_ascii=False)
        with open(script_path, "w", encoding="utf-8-sig") as stream:
            stream.write(UPDATE_SCRIPT)
        subprocess.Popen(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-WindowStyle",
                "Hidden",
                "-File",
                script_path,
                "-Settings",
                settings_path,
            ],
            cwd=tempfile.gettempdir(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            close_fds=True,
        )
    except Exception:
        shutil.rmtree(work, ignore_errors=True)
        raise

    try:
        app = wx.GetApp()
        if app:
            for win in list(wx.GetTopLevelWindows()):
                try:
                    win.Hide()
                    win.Destroy()
                except Exception:
                    pass
            app.ExitMainLoop()
    except Exception:
        pass

    time.sleep(0.5)
    os._exit(0)


class AppUpdateDialog(wx.Dialog):
    """Diálogo accesible para anunciar una nueva versión y descargarla e instalarla."""

    def __init__(self, parent, update_info: dict):
        super().__init__(
            parent,
            title=_("Nueva versión disponible - {0}").format(APP_NAME),
            size=(560, 420),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
            name=_("Actualización disponible"),
        )
        self.update_info = update_info
        self.v_nueva = update_info.get("version", _("Desconocida"))
        self.fecha = update_info.get("date", "")
        if sys.platform == "darwin":
            import platform
            arch = platform.machine().lower()
            if "arm" in arch or "aarch64" in arch:
                self.download_url = update_info.get("mac_arm64_url") or update_info.get("mac_url") or RELEASES_PAGE_URL
            else:
                self.download_url = update_info.get("mac_intel_url") or update_info.get("mac_url") or RELEASES_PAGE_URL
        else:
            self.download_url = update_info.get("url", "")
        self.fallback_download_url = update_info.get("fallback_url", "")
        self._is_downloading = False

        self._init_ui()
        self.CenterOnParent()
        habilitar_escape_cierre(self)

        speak(
            _("Nueva versión {0} disponible de {1}. Tu versión actual es {2}.").format(
                self.v_nueva, APP_NAME, APP_VERSION
            ),
            interrupt=True,
        )

    def _init_ui(self):
        sizer = wx.BoxSizer(wx.VERTICAL)

        box_header = wx.StaticBox(self, label=_("Información de actualización"))
        sizer_header = wx.StaticBoxSizer(box_header, wx.VERTICAL)
        fecha_txt = f" ({self.fecha})" if self.fecha else ""
        info_txt = _(
            "¡Hay una nueva versión disponible de {0}!\n"
            "• Versión disponible: {1}{2}\n"
            "• Versión instalada actualmente: {3}"
        ).format(APP_NAME, self.v_nueva, fecha_txt, APP_VERSION)
        lbl_versiones = wx.StaticText(box_header, label=info_txt)
        lbl_versiones.SetFont(lbl_versiones.GetFont().Bold())
        sizer_header.Add(lbl_versiones, 0, wx.ALL, 8)
        sizer.Add(sizer_header, 0, wx.EXPAND | wx.ALL, 10)

        sizer.Add(wx.StaticText(self, label=_("&Novedades de esta versión:")), 0, wx.LEFT | wx.RIGHT, 10)
        changelog = self.update_info.get("changelog", [])
        changelog_txt = "\n".join(f"• {c}" for c in changelog) if isinstance(changelog, list) else str(changelog)
        self.txt_changelog = AccessibleTextCtrl(
            self,
            value=changelog_txt,
            style=wx.TE_MULTILINE | wx.TE_READONLY,
            name=_("Novedades de la versión"),
            ayuda_texto=_("Lista de cambios incluidos en la nueva versión. Usa las flechas para leer."),
        )
        sizer.Add(self.txt_changelog, 1, wx.EXPAND | wx.ALL, 10)

        self.gauge = wx.Gauge(self, range=100, style=wx.GA_HORIZONTAL | wx.GA_SMOOTH)
        sizer.Add(self.gauge, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        self.lbl_estado = wx.StaticText(
            self,
            label=_("Pulsa 'Actualizar ahora' para descargar e instalar la actualización."),
        )
        sizer.Add(self.lbl_estado, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_update = wx.Button(self, label=_("&Actualizar ahora"))
        self.btn_update.SetHelpText(_("Descarga e instala automáticamente la nueva versión conservando tu configuración y cookie ARL."))
        self.btn_update.SetDefault()
        self.btn_update.Bind(wx.EVT_BUTTON, self.on_start_download)
        btn_sizer.Add(self.btn_update, 0, wx.RIGHT, 10)

        self.btn_cancel = wx.Button(self, wx.ID_CANCEL, _("&Más tarde"))
        self.btn_cancel.SetHelpText(_("Cierra este aviso y pospone la actualización hasta otro momento."))
        self.btn_cancel.Bind(wx.EVT_BUTTON, self.on_cancel)
        btn_sizer.Add(self.btn_cancel, 0)

        sizer.Add(btn_sizer, 0, wx.ALIGN_RIGHT | wx.RIGHT | wx.BOTTOM, 12)
        self.SetSizer(sizer)
        self.btn_update.SetFocus()

    def on_cancel(self, event):
        if self._is_downloading:
            res = wx.MessageBox(
                _("La descarga de la actualización está en curso.\n¿Deseas cancelarla?"),
                _("Cancelar actualización"),
                wx.YES_NO | wx.ICON_QUESTION,
                self,
            )
            if res != wx.YES:
                return
        self._is_downloading = False
        self.EndModal(wx.ID_CANCEL)

    def on_start_download(self, event):
        if sys.platform == "darwin":
            webbrowser.open(self.download_url or RELEASES_PAGE_URL)
            speak(_("Abriendo la descarga de la nueva versión en el navegador."), interrupt=True)
            self.EndModal(wx.ID_OK)
            return

        if self._is_downloading:
            return
        if not self.download_url:
            wx.MessageBox(
                _("No se especificó la URL de descarga de la actualización."),
                _("Error"),
                wx.OK | wx.ICON_ERROR,
                self,
            )
            return

        self._is_downloading = True
        self.btn_update.Enable(False)
        self.lbl_estado.SetLabel(_("Iniciando descarga de la actualización..."))
        speak(_("Iniciando descarga de la nueva versión. Por favor, espera..."), interrupt=True)
        threading.Thread(target=self._download_worker, daemon=True).start()

    def _download_worker(self):
        fd, temp_zip = tempfile.mkstemp(prefix="deemix_download_", suffix=".zip")
        os.close(fd)
        urls_to_try = [u for u in (self.download_url, self.fallback_download_url) if u]
        last_error = None

        for download_url in urls_to_try:
            try:
                req = urllib.request.Request(
                    download_url,
                    headers={"User-Agent": f"{APP_NAME}/{APP_VERSION} (Portable Updater)"},
                )
                with urllib.request.urlopen(req, timeout=30) as resp, open(temp_zip, "wb") as out_f:
                    total_size = int(resp.headers.get("Content-Length", 0))
                    downloaded = 0
                    block_size = 65536
                    last_reported_pct = -1

                    while True:
                        if not self._is_downloading:
                            out_f.close()
                            try:
                                os.remove(temp_zip)
                            except Exception:
                                pass
                            return

                        chunk = resp.read(block_size)
                        if not chunk:
                            break
                        out_f.write(chunk)
                        downloaded += len(chunk)

                        if total_size > 0:
                            pct = int((downloaded / total_size) * 100)
                            if pct != last_reported_pct:
                                last_reported_pct = pct
                                wx.CallAfter(self._update_progress, pct, downloaded, total_size)

                validar_paquete_zip(temp_zip, self.v_nueva)
                wx.CallAfter(self._on_download_finished, temp_zip)
                return
            except Exception as e:
                last_error = e
                try:
                    with open(temp_zip, "wb"):
                        pass
                except Exception:
                    pass

        try:
            os.remove(temp_zip)
        except FileNotFoundError:
            pass
        wx.CallAfter(self._on_download_error, str(last_error) if last_error else _("Error de descarga desconocido"))

    def _update_progress(self, percent: int, downloaded: int, total: int):
        self.gauge.SetValue(percent)
        mb_down = downloaded / (1024 * 1024)
        mb_total = total / (1024 * 1024)
        self.lbl_estado.SetLabel(_("Descargando: {0}% ({1:.1f} MB de {2:.1f} MB)...").format(percent, mb_down, mb_total))
        if percent in (25, 50, 75):
            speak(_("Descargando actualización: {0} por ciento.").format(percent), interrupt=False)

    def _on_download_finished(self, temp_zip: str):
        self.gauge.SetValue(100)
        self.lbl_estado.SetLabel(_("¡Descarga completada! Preparando la actualización..."))
        self.btn_cancel.Enable(False)

        msg = _(
            "La nueva versión se ha descargado correctamente.\n\n"
            "La aplicación se cerrará ahora para actualizar los archivos.\n"
            "Tu configuración, cookie ARL y descargas se conservarán intactas.\n"
            "Al finalizar, {0} se abrirá automáticamente."
        ).format(APP_NAME)
        speak(
            _("Descarga completada. La aplicación se cerrará para actualizarse y volverá a abrirse automáticamente."),
            interrupt=True,
        )
        try:
            self.Raise()
            self.SetFocus()
        except Exception:
            pass
        wx.MessageBox(msg, _("Actualización descargada - {0}").format(APP_NAME), wx.OK | wx.ICON_INFORMATION, self)
        try:
            self.EndModal(wx.ID_OK)
        except Exception:
            pass
        try:
            launch_portable_updater(temp_zip)
        except Exception as exc:
            wx.MessageBox(
                _("No se pudo iniciar la actualización. La aplicación sigue intacta.\n\n{0}").format(exc),
                _("Error de actualización"),
                wx.OK | wx.ICON_ERROR,
            )

    def _on_download_error(self, err_msg: str):
        self._is_downloading = False
        self.btn_update.Enable(True)
        self.lbl_estado.SetLabel(_("Error al descargar la actualización."))
        speak(_("Se ha producido un error durante la descarga de la actualización."), interrupt=True)
        wx.MessageBox(
            _("No se pudo descargar la nueva versión:\n\n{0}").format(err_msg),
            _("Error de actualización"),
            wx.OK | wx.ICON_ERROR,
            self,
        )


def start_background_check(parent_window):
    """Comprueba actualizaciones en segundo plano al iniciar la aplicación."""
    def _worker():
        time.sleep(2.5)
        try:
            update_info = check_for_app_update(raise_on_error=False)
            if update_info and parent_window:
                wx.CallAfter(lambda: AppUpdateDialog(parent_window, update_info).ShowModal())
        except Exception:
            pass

    threading.Thread(target=_worker, daemon=True).start()


def manual_check_for_updates(parent_window):
    """Comprobación manual lanzada desde el menú Ayuda."""
    speak(_("Comprobando actualizaciones de la aplicación..."), interrupt=True)

    def _worker():
        try:
            update_info = check_for_app_update(raise_on_error=True)
            if update_info:
                wx.CallAfter(lambda: AppUpdateDialog(parent_window, update_info).ShowModal())
            else:
                msg = _("Ya dispones de la versión más reciente de {0} (v{1}).").format(APP_NAME, APP_VERSION)

                def _show_ok():
                    speak(_("Ya tienes instalada la versión más reciente."), interrupt=True)
                    wx.MessageBox(msg, _("Aplicación al día"), wx.OK | wx.ICON_INFORMATION, parent_window)

                wx.CallAfter(_show_ok)
        except Exception as e:
            def _show_err():
                speak(_("No se pudo comprobar las actualizaciones."), interrupt=True)
                wx.MessageBox(
                    _("No se pudo conectar con el servidor de actualizaciones:\n\n{0}").format(e),
                    _("Error de conexión"),
                    wx.OK | wx.ICON_WARNING,
                    parent_window,
                )

            wx.CallAfter(_show_err)

    threading.Thread(target=_worker, daemon=True).start()
