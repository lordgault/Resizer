"""Rutas del sistema anfitrión cuando Resizer va dentro de Flatpak (v0.2, 11-12-2026).

Dentro del sandbox de Flatpak, /usr, /bin, /lib y /etc son los del runtime de
GNOME, no los del PC. Con el permiso --filesystem=host-os, los del PC se ven
en /run/host (documentación de Flatpak, «Sandbox Permissions», consultada el
11-12-2026). Este módulo traduce las rutas. Fuera de Flatpak no cambia nada.

Para probar sin Flatpak se puede poner RESIZER_PREFIJO_HOST=/otra/carpeta.
"""

import os
import shutil

PREFIJO = os.environ.get("RESIZER_PREFIJO_HOST") or (
    "/run/host" if os.path.exists("/.flatpak-info") else "")
EN_FLATPAK = bool(PREFIJO)

# Carpetas que el sandbox tapa con las del runtime.
RESERVADAS = ("/usr", "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/etc")

# PATH típico del PC; dentro del sandbox no se conoce el de verdad.
PATH_HOST = ["/usr/local/sbin", "/usr/local/bin", "/usr/sbin", "/usr/bin", "/sbin", "/bin",
             "/usr/games", "/usr/local/games", "/snap/bin",
             os.path.expanduser("~/.local/bin")]


def _quitar_prefijo(ruta):
    if PREFIJO and (ruta == PREFIJO or ruta.startswith(PREFIJO + "/")):
        return ruta[len(PREFIJO):] or "/"
    return ruta


def local(ruta):
    """Ruta del PC -> ruta por la que se lee desde aquí."""
    if not PREFIJO or not os.path.isabs(ruta):
        return ruta
    ruta = _quitar_prefijo(ruta)
    if any(ruta == r or ruta.startswith(r + "/") for r in RESERVADAS):
        return PREFIJO + ruta
    return ruta


def real(ruta):
    """Como os.path.realpath, pero siguiendo los enlaces con rutas del PC."""
    if not PREFIJO:
        return os.path.realpath(ruta)
    ruta = os.path.normpath(_quitar_prefijo(ruta))
    for _ in range(40):
        partes = ruta.strip("/").split("/")
        cambiado = False
        actual = ""
        for i, parte in enumerate(partes):
            siguiente = actual + "/" + parte
            if os.path.islink(local(siguiente)):
                destino = os.readlink(local(siguiente))
                if not os.path.isabs(destino):
                    destino = os.path.join(actual or "/", destino)
                ruta = os.path.normpath(os.path.join(destino, *partes[i + 1:]))
                cambiado = True
                break
            actual = siguiente
        if not cambiado:
            return ruta
    return ruta


def which(nombre):
    """Busca un programa en el PATH del PC. Devuelve la ruta del PC o ''."""
    if not PREFIJO:
        return shutil.which(nombre) or ""
    for carpeta in PATH_HOST:
        candidato = os.path.join(carpeta, nombre)
        lectura = local(candidato)
        if os.path.isfile(lectura) and os.access(lectura, os.X_OK):
            return candidato
    return ""


def mostrar(ruta):
    """Ruta tal como la ve el usuario en su PC."""
    if not PREFIJO or not ruta:
        return ruta
    datos_sandbox = os.environ.get("XDG_DATA_HOME", "")
    if datos_sandbox and ruta.startswith(datos_sandbox + "/applications"):
        return os.path.expanduser("~/.local/share") + ruta[len(datos_sandbox):]
    return _quitar_prefijo(ruta)
