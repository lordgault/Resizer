"""Detección del tipo de aplicación de un lanzador (Qt, Electron, Chromium, GTK, Java).

Parte de Resizer, prototipo 0.1. Solo usa la biblioteca estándar.
Son reglas sencillas: lo que no se reconoce queda como «desconocido» y no se
le pone nada automático.

v0.1 (11-12-2026): primera versión.
v0.1.2 (11-12-2026): se guarda la versión de GTK (3 o 4) en Deteccion.version,
  porque GTK 3 admite GDK_DPI_SCALE con decimales y GTK 4 no (probado en el PC
  del usuario con Brasero y Calculadora).
v0.2 (11-12-2026): funciona dentro de Flatpak: las rutas del PC se leen a través
  de anfitrion.py (/run/host) y los programas se buscan en el PATH del PC.
v0.1.1 (11-12-2026): correcciones tras probar con las 77 apps del PC del usuario:
  Chromium y CEF (Brave, Spotify) aparte de Electron; Qt enlazado de forma
  estática (Telegram); regla de Java más estricta (LibreOffice salía como Java);
  scripts que llaman a otro programa; scripts de gjs y Python con GTK; apps de
  terminal; versión de GTK en el motivo.
v0.6 (17-12-2026): método para Java (escala entera); marcas en la carpeta del
  programa (LibreOffice con GTK 3, navegadores de Mozilla, Qt con carpeta qml);
  lista propia de apps conocidas (conocidas.py). Probado a mano en el PC del
  usuario con LibreOffice, Autofirma, Proton Mail Bridge, Mullvad Browser,
  Remmina y Proton VPN (registro, entradas 76-78).
v0.9 (28-12-2026): scripts de Python que cargan el programa de otra carpeta (AE-5
  Control), versión de GTK en los scripts de Python, XTerm, y apps con su propio
  ajuste de tamaño (Steam).
v1.0 (01-01-2027): lanzadores que abren un script con su intérprete («python3 app.py»,
  «sh -c "app"»), y versión de GTK en scripts de gjs y en Flatpak hechas con Python o gjs.

Función que usará la ventana:
  - detectar(lanzador) -> Deteccion(tipo, metodo, motivo)
"""

import configparser
import glob
import os
import re
import struct
import sys
from dataclasses import dataclass

import anfitrion
import conocidas
from traduccion import _  # noqa: E402  (v0.3)
from lanzadores import (
    _valor_clave, destinos_de_script, es_flatpak_run, programa_efectivo, trozos_exec)

# Tipo detectado -> método de escala que usa Resizer.
# Chromium y CEF aceptan la misma opción que Electron (--force-device-scale-factor).
METODO_POR_TIPO = {"qt": "qt", "electron": "electron", "chromium": "electron", "gtk": "gtk",
                   "java": "java",  # v0.6: java con JAVA_TOOL_OPTIONS (solo escala entera)
                   "xterm": "xterm"}  # v0.9: letra más grande


@dataclass
class Deteccion:
    tipo: str      # qt, electron, chromium, gtk, java, xterm, terminal, propio o desconocido
    metodo: str    # qt, electron, gtk, java o '' si no hay método automático
    motivo: str    # explicación corta de por qué
    version: str = ""  # versión de GTK ("2", "3", "4", "x11") o '' si no se sabe
    consejo: str = ""  # v0.9: tipo «propio»: dónde se cambia el tamaño dentro de la app


def _resultado(tipo, motivo, version=""):
    return Deteccion(tipo, METODO_POR_TIPO.get(tipo, ""), motivo, version)


def _version_gtk(etiqueta):
    return etiqueta.split()[-1] if etiqueta.startswith("GTK") else ""


def _desconocido(motivo):
    return Deteccion("desconocido", "", motivo)


# ---------------------------------------------------------------------------
# Bibliotecas que pide un ejecutable (ELF, sin ejecutarlo)
# ---------------------------------------------------------------------------

def es_elf(ruta):
    try:
        with open(anfitrion.local(ruta), "rb") as f:
            return f.read(4) == b"\x7fELF"
    except OSError:
        return False


def bibliotecas_elf(ruta):
    """Nombres DT_NEEDED de un ELF de 64 bits. Lista vacía si no es ELF."""
    try:
        with open(anfitrion.local(ruta), "rb") as f:
            cabecera = f.read(64)
            if len(cabecera) < 64 or cabecera[:4] != b"\x7fELF" or cabecera[4] != 2:
                return []
            orden = "<" if cabecera[5] == 1 else ">"
            e_shoff = struct.unpack_from(orden + "Q", cabecera, 0x28)[0]
            e_shentsize, e_shnum = struct.unpack_from(orden + "HH", cabecera, 0x3A)
            if not e_shoff or not e_shnum:
                return []
            f.seek(e_shoff)
            tabla = f.read(e_shentsize * e_shnum)
            # Cada sección: nombre, tipo, flags, addr, offset, size, link, info, align, entsize
            secciones = [struct.unpack_from(orden + "IIQQQQIIQQ", tabla, i * e_shentsize)
                         for i in range(e_shnum)]
            dinamica = next((s for s in secciones if s[1] == 6), None)  # SHT_DYNAMIC
            if not dinamica:
                return []
            cadenas = secciones[dinamica[6]]
            f.seek(cadenas[4])
            dynstr = f.read(cadenas[5])
            f.seek(dinamica[4])
            datos = f.read(dinamica[5])
    except (OSError, struct.error, IndexError):
        return []
    nombres = []
    for i in range(0, len(datos) - 15, 16):
        etiqueta, valor = struct.unpack_from(orden + "qQ", datos, i)
        if etiqueta == 0:
            break
        if etiqueta == 1 and valor < len(dynstr):  # DT_NEEDED
            fin = dynstr.find(b"\x00", valor)
            nombres.append(dynstr[valor:fin].decode("utf-8", "replace"))
    return nombres


def tipo_por_bibliotecas(nombres):
    """(tipo, etiqueta) según las bibliotecas enlazadas."""
    texto = " ".join(nombres)
    if "libcef.so" in texto:
        return "chromium", "CEF (Chromium)"
    if "libQt6" in texto:
        return "qt", "Qt 6"
    if "libQt5" in texto:
        return "qt", "Qt 5"
    if "libgtk-4.so" in texto:
        return "gtk", "GTK 4"
    if "libgtk-3.so" in texto:
        return "gtk", "GTK 3"
    if "libgtk-x11-2.0" in texto:
        return "gtk", "GTK 2"
    if "libjvm.so" in texto or "libjli.so" in texto:
        return "java", "Java"
    return "", ""


# Cadenas que delatan un toolkit aunque esté enlazado de forma estática o se
# cargue al arrancar (dlopen). Se buscan dentro del ejecutable.
HUELLAS = (
    (b"QT_SCALE_FACTOR", "qt", _("Qt incluido dentro del programa")),
    (b"libgtk-4.so", "gtk", _("carga GTK 4 al arrancar")),
    (b"libgtk-3.so", "gtk", _("carga GTK 3 al arrancar")),
    # (el número de versión se saca del motivo en detectar_ejecutable)
)
LIMITE_BUSQUEDA = 400 * 1024 * 1024  # no leer más de 400 MB por archivo


def tipo_por_huellas(ruta):
    """Busca las HUELLAS dentro del archivo, por trozos."""
    solape = max(len(h[0]) for h in HUELLAS)
    try:
        with open(anfitrion.local(ruta), "rb") as f:
            anterior, leido = b"", 0
            while leido < LIMITE_BUSQUEDA:
                trozo = f.read(4 * 1024 * 1024)
                if not trozo:
                    break
                leido += len(trozo)
                bloque = anterior + trozo
                for huella, tipo, motivo in HUELLAS:
                    if huella in bloque:
                        return tipo, motivo
                anterior = bloque[-solape:]
    except OSError:
        pass
    return "", ""


def marcas_chromium(carpeta):
    """'electron', 'chromium' o '' según los archivos que hay junto al programa."""
    existe = lambda nombre: os.path.exists(anfitrion.local(os.path.join(carpeta, nombre)))
    if existe("resources/app.asar") or existe("resources/app"):
        return "electron"
    if existe("libcef.so"):
        return "chromium"
    if existe("v8_context_snapshot.bin") or existe("chrome_100_percent.pak"):
        # Navegadores basados en Chromium (Brave, Chrome...) o Electron sin app.asar.
        return "chromium"
    return ""


def marcas_carpeta(carpeta):
    """(tipo, motivo, version) según lo que hay junto al programa (v0.6).

    Sirve para programas que arrancan con un script y cargan el toolkit
    después, así que ni sus bibliotecas ni sus scripts lo delatan.
    """
    existe = lambda nombre: os.path.exists(anfitrion.local(os.path.join(carpeta, nombre)))
    # LibreOffice: dibuja con un «plugin» VCL; en GNOME usa el de GTK 3.
    if existe("libvclplug_gtk3lo.so"):
        return "gtk", _("LibreOffice con su módulo de GTK 3"), "3"
    if existe("libvclplug_gtk4lo.so"):
        return "gtk", _("LibreOffice con su módulo de GTK 4"), "4"
    if existe("libvclplug_qt6lo.so") or existe("libvclplug_qt5lo.so") or existe("libvclplug_kf5lo.so"):
        return "qt", _("LibreOffice con su módulo de Qt"), ""
    # Firefox y sus derivados (Mullvad Browser, Tor Browser...) usan GTK 3.
    if existe("libxul.so") and existe("libmozgtk.so"):
        return "gtk", _("navegador de Mozilla (GTK 3)"), "3"
    # Apps Qt que traen sus propios archivos QML (Proton Mail Bridge).
    if os.path.isdir(anfitrion.local(os.path.join(carpeta, "qml"))) \
            and os.path.isdir(anfitrion.local(os.path.join(carpeta, "plugins"))):
        return "qt", _("trae las carpetas qml y plugins de Qt"), ""
    return "", "", ""


# ---------------------------------------------------------------------------
# Scripts
# ---------------------------------------------------------------------------

RE_EXEC = re.compile(r'^\s*exec\s+(?:-\S+\s+)*"?([^\s"]+)', re.MULTILINE)
RE_PY_GTK = re.compile(r"(gi\.repository|require_version\(\s*['\"]Gtk|^\s*(from|import)\s+\S*gtk)",
                       re.MULTILINE | re.IGNORECASE)
RE_JAVA = re.compile(r"(^|[\s/\"'])java\s+(-\S+\s+)*-jar\b|^\s*exec\s+\S*java\b", re.MULTILINE)


# Formas de pedir una versión de GTK en Python y en gjs (v1.0). Adw es de GTK 4 y
# Handy, de GTK 3.
RE_VERSION_GTK = re.compile(
    r"""require_version\(\s*['"]G[td]k['"]\s*,\s*['"]([234])\.0['"]"""
    r"""|gi://G[td]k\?version=([234])\.0"""
    r"""|\bversions(?:\.G[td]k|\[['"]G[td]k['"]\])\s*=\s*['"]([234])\.0['"]"""
    r"""|['"]?\bG[td]k['"]?\s*:\s*['"]([234])\.0['"]""")
RE_ADW = re.compile(r"""require_version\(\s*['"]Adw['"]|gi://Adw\b|^\s*from\s+gi\.repository\s+import\s[^\n]*\bAdw\b"""
                    r"""|\bconst\s*\{[^}]*\bAdw\b[^}]*\}\s*=\s*imports\.gi""", re.MULTILINE)
RE_HANDY = re.compile(r"""require_version\(\s*['"]Handy['"]|gi://Handy\b""")
RE_PY_IMPORT = re.compile(r"^\s*(?:from|import)\s+([A-Za-z_]\w*)", re.MULTILINE)
# os.path.join(algo, "..", "share", "programa"): carpetas que el script añade a sys.path.
RE_PY_CARPETA = re.compile(r"os\.path\.join\(\s*\w+\s*((?:,\s*['\"][^'\"]+['\"]\s*)+)\)")


# Rutas fijas entre comillas: las carpetas que Meson escribe en los scripts (pkgdatadir).
RE_RUTA_FIJA = re.compile(r"""['"](/(?:app|usr|opt|home)/[^'"\n]+)['"]""")
RE_ID_APP = re.compile(r"\b[A-Za-z][\w-]*(?:\.[A-Za-z_][\w-]*){2,}\b")


def version_gtk_de_texto(texto):
    """Versión de GTK que pide un script de Python o de gjs, o ''."""
    m = RE_VERSION_GTK.search(texto)
    if m:
        return next(g for g in m.groups() if g)
    if RE_ADW.search(texto):
        return "4"
    return "3" if RE_HANDY.search(texto) else ""


def _ruta_de_app(ruta, raiz):
    """Ruta por la que se lee; en una Flatpak, /app es la carpeta «files» de la app."""
    if raiz and ruta.startswith("/app/"):
        return os.path.join(raiz, ruta[5:])
    return anfitrion.local(ruta)


def version_gtk_de_gjs(texto, carpeta, raiz=""):
    """Versión de GTK de un script de gjs: en él o en el .gresource con su código."""
    version = version_gtk_de_texto(texto)
    if version:
        return version
    carpetas = [_ruta_de_app(r, raiz) for r in RE_RUTA_FIJA.findall(texto)]
    carpetas += [anfitrion.local(os.path.normpath(os.path.join(carpeta, "..", "share", i)))
                 for i in sorted(set(RE_ID_APP.findall(texto)))]
    archivos = []
    for c in carpetas:
        if c.endswith(".gresource"):
            archivos.append(c)
        elif os.path.isdir(c):
            archivos += sorted(glob.glob(os.path.join(glob.escape(c), "*.gresource")))
    for archivo in archivos[:10]:
        try:
            with open(archivo, "rb") as f:
                version = version_gtk_de_texto(f.read(8 * 1024 * 1024).decode("utf-8", "replace"))
        except OSError:
            continue
        if version:
            return version
    return ""


def tipo_de_python(texto):
    """Qt o GTK por lo que importa un archivo de Python, o None."""
    if "PyQt" in texto or "PySide" in texto:
        return _resultado("qt", _("script de Python con PyQt/PySide"))
    if RE_PY_GTK.search(texto):
        return _resultado("gtk", _("script de Python con GTK"), version_gtk_de_texto(texto))
    return None


def tipo_de_paquete_python(texto, carpeta, raiz=""):
    """Script corto que carga el programa de una carpeta suya (v0.9, por AE-5 Control).

    Solo se mira junto al script y en las carpetas que él mismo nombra, no en las
    bibliotecas del sistema: que una app importe una con GTK no dice nada seguro.
    """
    bases = [carpeta]
    for partes in RE_PY_CARPETA.findall(texto):
        bases.append(os.path.normpath(os.path.join(carpeta, *re.findall(r"['\"]([^'\"]+)['\"]", partes))))
    # v1.0: la carpeta fija que deja Meson (pkgdatadir = '/usr/share/programa').
    for ruta in RE_RUTA_FIJA.findall(texto):
        if ruta.count("/") >= 3 and not ruta.rstrip("/").endswith(("packages", "/locale")):
            bases.append(_ruta_de_app(ruta, raiz))
    encontrado = None
    for modulo in RE_PY_IMPORT.findall(texto):
        if modulo in sys.stdlib_module_names or modulo == "gi":
            continue
        for base in bases:
            paquete = anfitrion.local(os.path.join(base, modulo))
            if os.path.isdir(paquete):
                archivos = sorted(glob.glob(os.path.join(glob.escape(paquete), "**", "*.py"),
                                            recursive=True))[:200]
            elif os.path.isfile(paquete + ".py"):
                archivos = [paquete + ".py"]
            else:
                continue
            for archivo in archivos:
                try:
                    with open(archivo, "rb") as f:
                        d = tipo_de_python(f.read(65536).decode("utf-8", "replace"))
                except OSError:
                    continue
                if d and (d.version or d.tipo == "qt"):
                    return d
                encontrado = encontrado or d   # GTK sin versión: puede decirla otro archivo
            break
    return encontrado


# «python3 /ruta/app.py» dentro de un script, con o sin exec (v1.0).
RE_ABRE_SCRIPT = re.compile(r"""^\s*(?:exec\s+)?(?:\S*/)?(python[0-9.]*|gjs)\s+(?:-[a-zA-Z]+\s+)*["']?(/[^\s"'$]+)""",
                            re.MULTILINE)


def tipo_de_script(ruta, profundidad, interprete="", raiz=""):
    """Scripts: pistas en el texto, o el programa al que llaman con 'exec'.

    interprete: con qué lo abre el lanzador (v1.0), por si el script no lo dice.
    raiz: carpeta «files» si es de una app Flatpak (v1.0).
    """
    try:
        with open(anfitrion.local(ruta), "rb") as f:
            inicio = f.read(65536)
    except OSError:
        return None
    if not inicio.startswith(b"#!") and not interprete:
        return None
    texto = inicio.decode("utf-8", "replace")
    primera = interprete or texto.splitlines()[0]
    if "gjs" in primera:
        return _resultado("gtk", _("script de gjs (GNOME/GTK)"),
                          version_gtk_de_gjs(texto, os.path.dirname(ruta), raiz))
    if "python" in primera:
        d = tipo_de_python(texto)
        if d is None or (d.tipo == "gtk" and not d.version):
            # v1.0: también si se ve GTK pero no su versión.
            otro = tipo_de_paquete_python(texto, os.path.dirname(ruta), raiz)
            d = otro if otro and (d is None or otro.version) else d
        if d:
            return d
    if RE_JAVA.search(texto):
        return _resultado("java", _("script que lanza java"))
    if profundidad < 2:
        # v0.2.4: también «exec "$APP"» con APP fijada en el propio script.
        for destino in RE_EXEC.findall(texto) + destinos_de_script(ruta):
            if "$" in destino:
                continue
            if not os.path.isabs(destino):
                destino = anfitrion.which(destino) or os.path.join(os.path.dirname(ruta), destino)
            if os.path.exists(anfitrion.local(destino)) \
                    and anfitrion.real(destino) != anfitrion.real(ruta):
                d = detectar_ejecutable(destino, profundidad + 1)
                if d.tipo != "desconocido":
                    d.motivo = _("el script llama a {programa}: {motivo}").format(programa=destino, motivo=d.motivo)
                    return d
        for otro, destino in RE_ABRE_SCRIPT.findall(texto):
            if os.path.isfile(anfitrion.local(destino)) and anfitrion.real(destino) != anfitrion.real(ruta):
                d = tipo_de_script(anfitrion.real(destino), profundidad + 1, otro)
                if d:
                    d.motivo = _("el script llama a {programa}: {motivo}").format(programa=destino, motivo=d.motivo)
                    return d
    return None


# ---------------------------------------------------------------------------
# Programas del sistema
# ---------------------------------------------------------------------------

def detectar_ejecutable(programa, profundidad=0, interprete=""):
    """Tipo de un programa del sistema por su ruta o nombre."""
    ruta = programa if os.path.isabs(programa) else anfitrion.which(programa)
    if not ruta or not os.path.exists(anfitrion.local(ruta)):
        return _desconocido(_("no encuentro el programa «{programa}»").format(programa=programa))
    real = anfitrion.real(ruta)
    base = os.path.basename(real)
    if base in ("java", "javaw"):
        return _resultado("java", _("se lanza con java"))
    if base.startswith("electron"):
        return _resultado("electron", _("se lanza con electron"))
    marca = marcas_chromium(os.path.dirname(real))
    if marca == "electron":
        return _resultado("electron", _("junto a {programa} hay archivos de Electron").format(programa=real))
    tipo, motivo, version = marcas_carpeta(os.path.dirname(real))
    if tipo:
        return _resultado(tipo, _("junto a {programa}: {motivo}").format(programa=real, motivo=motivo),
                          version)
    tipo, etiqueta = tipo_por_bibliotecas(bibliotecas_elf(real))
    if tipo:
        return _resultado(tipo, _("{programa} usa bibliotecas de {toolkit}").format(programa=real, toolkit=etiqueta),
                          _version_gtk(etiqueta))
    if marca == "chromium":
        return _resultado("chromium", _("junto a {programa} hay archivos de Chromium").format(programa=real))
    if es_elf(real):
        tipo, motivo = tipo_por_huellas(real)
        if tipo:
            version = "4" if "GTK 4" in motivo else ("3" if "GTK 3" in motivo else "")
            return _resultado(tipo, f"{real}: {motivo}", version)
        return _desconocido(_("no reconozco {programa}").format(programa=real))
    d = tipo_de_script(real, profundidad, interprete)
    if d:
        return d
    return _desconocido(_("no reconozco {programa}").format(programa=real))


# ---------------------------------------------------------------------------
# Archivos de una app empaquetada (Flatpak o snap)
# ---------------------------------------------------------------------------

def _busca(carpeta, nombres, niveles=5):
    for n in range(niveles):
        partes = ["*"] * n
        for nombre in nombres:
            if glob.glob(os.path.join(carpeta, *partes, nombre)):
                return True
    return False


def tipo_por_archivos(carpeta):
    """Mira qué trae la app dentro (pocos niveles de carpetas)."""
    if _busca(carpeta, ("resources/app.asar",)):
        return "electron", _("trae resources/app.asar (Electron)")
    if _busca(carpeta, ("libcef.so",)):
        return "chromium", _("trae libcef.so (CEF, Chromium)")
    if _busca(carpeta, ("libQt6Core.so*", "libQt5Core.so*")):
        return "qt", _("trae bibliotecas Qt")
    if _busca(carpeta, ("chrome_100_percent.pak", "v8_context_snapshot.bin")):
        return "chromium", _("trae archivos de Chromium")
    return "", ""


# ---------------------------------------------------------------------------
# Flatpak
# ---------------------------------------------------------------------------

def carpeta_flatpak(app_id):
    for base in (os.path.expanduser("~/.local/share/flatpak/app"), "/var/lib/flatpak/app"):
        carpeta = os.path.join(base, app_id, "current", "active")
        if os.path.isdir(carpeta):
            return carpeta
    return ""


def detectar_flatpak(app_id, orden):
    carpeta = carpeta_flatpak(app_id)
    if not carpeta:
        return _desconocido(_("no encuentro la instalación de {app}").format(app=app_id))
    archivos = os.path.join(carpeta, "files")
    tipo, motivo = tipo_por_archivos(archivos)
    if tipo:
        return _resultado(tipo, _("la app Flatpak {motivo}").format(motivo=motivo))
    metadata = configparser.ConfigParser(interpolation=None)
    try:
        metadata.read(os.path.join(carpeta, "metadata"), encoding="utf-8")
        runtime = metadata.get("Application", "runtime", fallback="")
        orden = orden or metadata.get("Application", "command", fallback="")
    except configparser.Error:
        runtime = ""
    # El programa principal puede llevar Qt dentro aunque el runtime sea de GNOME.
    if orden:
        programa = os.path.join(archivos, "bin", os.path.basename(orden))
        if os.path.exists(programa):
            tipo, etiqueta = tipo_por_bibliotecas(bibliotecas_elf(os.path.realpath(programa)))
            if tipo:
                return _resultado(tipo, _("la app Flatpak usa bibliotecas de {toolkit}").format(toolkit=etiqueta),
                                  _version_gtk(etiqueta))
            if es_elf(programa):
                tipo, motivo = tipo_por_huellas(programa)
                if tipo:
                    version = "4" if "GTK 4" in motivo else ("3" if "GTK 3" in motivo else "")
                    return _resultado(tipo, _("la app Flatpak: {motivo}").format(motivo=motivo), version)
            else:
                # v1.0: scripts de Python y de gjs, para saber la versión de GTK.
                d = tipo_de_script(os.path.realpath(programa), 2, raiz=archivos)
                if d and (d.tipo == "qt" or d.version):
                    d.motivo = _("la app Flatpak: {motivo}").format(motivo=d.motivo)
                    return d
    if runtime.startswith("org.kde."):
        return _resultado("qt", _("runtime {runtime}").format(runtime=runtime))
    if runtime.startswith("org.gnome."):
        return _resultado("gtk", _("runtime {runtime}").format(runtime=runtime))
    return _desconocido(_("runtime {runtime}").format(runtime=runtime or _("desconocido")))


# ---------------------------------------------------------------------------
# Snap
# ---------------------------------------------------------------------------

def detectar_snap(nombre_snap):
    carpeta = os.path.join("/snap", nombre_snap, "current")
    if not os.path.isdir(carpeta):
        return _desconocido(_("no encuentro /snap/{snap}").format(snap=nombre_snap))
    tipo, motivo = tipo_por_archivos(carpeta)
    if tipo:
        return _resultado(tipo, _("el snap {motivo}").format(motivo=motivo))
    try:
        with open(os.path.join(carpeta, "meta", "snap.yaml"), encoding="utf-8") as f:
            yaml = f.read()
    except OSError:
        yaml = ""
    if "kde-" in yaml or "qt5" in yaml.lower() or "qt6" in yaml.lower():
        return _resultado("qt", _("snap.yaml menciona KDE/Qt"))
    if "gnome-" in yaml or "gtk-3" in yaml or "gtk4" in yaml:
        return _resultado("gtk", _("snap.yaml menciona GNOME/GTK"))
    return _desconocido(_("no reconozco el contenido del snap"))


# ---------------------------------------------------------------------------
# Entrada principal
# ---------------------------------------------------------------------------

def detectar(lanzador):
    # Si es una copia de usuario, se mira la línea del original.
    base = lanzador.original if (lanzador.origen == "usuario" and lanzador.original) else lanzador
    if base.terminal:
        return Deteccion("terminal", "", _("se abre dentro de una terminal"))
    linea = base.exec
    trozos = trozos_exec(linea)
    if not trozos:
        return _desconocido(_("el lanzador no tiene línea Exec"))
    # v0.6: primero, la lista propia de apps conocidas (ajustes probados).
    programa, interprete = programa_efectivo(linea, _valor_clave(base.lineas, "Path"))
    conocida = conocidas.buscar(base.id, programa)
    if conocida:
        d = _resultado(conocida["tipo"], _("app conocida: {nombre}").format(nombre=conocida["nombre"]),
                       conocida["version"])
        d.consejo = conocida.get("consejo", "")
        return d
    flatpak = es_flatpak_run(trozos)
    if flatpak:
        orden = next((t[0].split("=", 1)[1] for t in trozos if t[0].startswith("--command=")), "")
        return detectar_flatpak(trozos[flatpak[1]][0], orden)
    if programa.startswith("/snap/bin/"):
        return detectar_snap(os.path.basename(programa).split(".")[0])
    if os.path.basename(programa) == "snap" and len(trozos) > 2 and trozos[1][0] == "run":
        return detectar_snap(trozos[2][0].split(".")[0])
    return detectar_ejecutable(programa, interprete=interprete)
