"""Lista propia de apps conocidas (v0.6, 17-12-2026).

Para las apps que Resizer no puede reconocer mirando sus archivos (por ejemplo,
una AppImage, que no se puede abrir sin ejecutarla) o que necesitan un ajuste
especial. Solo entran apps cuyo ajuste se ha PROBADO en un equipo real; cada
entrada dice dónde y cuándo.

Cada entrada:
  ids        nombres del lanzador (.desktop) sin la extensión, en minúsculas
  programas  nombres del programa de la línea Exec, en minúsculas
  tipo       qt, electron, chromium, gtk, java, xterm o propio (v0.9: la app no hace
             caso al lanzador, pero tiene su propio ajuste de tamaño)
  version    para gtk: "3", "4" o "x11" (solo escala entera y en modo X11)
  consejo    para «propio»: dónde se cambia el tamaño (sí se enseña en la ventana)
  prueba     de dónde sale el dato (no se enseña en la ventana)

Para proponer una app nueva: abrir un aviso (issue) en
https://github.com/lordgault/Resizer con el nombre de la app, la línea Exec
de su lanzador y el ajuste que le funciona.
"""

import os

from traduccion import _

CONOCIDAS = (
    {
        "nombre": "pCloud",
        "ids": ("appimagekit-pcloud", "pcloud"),
        "programas": ("pcloud", "pcloud.appimage", "pcloud-launcher.sh"),
        "tipo": "electron",
        "version": "",
        "prueba": "PC de Patrick, Ubuntu + GNOME, 12-12-2026 (registro, entradas 51 y 57)",
    },
    {
        "nombre": "Proton VPN",
        "ids": ("proton.vpn.app.gtk",),
        "programas": ("protonvpn-app",),
        "tipo": "gtk",
        "version": "x11",
        "prueba": "PC de Patrick, Ubuntu + GNOME (Wayland), 17-12-2026: GDK_SCALE solo "
                  "funciona con GDK_BACKEND=x11 (registro, entradas 76-78)",
    },
    {
        "nombre": "aMule",
        "ids": ("org.amule.amule",),
        "programas": ("amule.appimage",),
        "tipo": "gtk",
        "version": "3",
        "prueba": "PC de Patrick, Ubuntu + GNOME (Wayland), 22-12-2026: crece con "
                  "GDK_DPI_SCALE=1.5 (registro, entrada 96)",
    },
    {
        "nombre": "IBus",
        "ids": ("org.freedesktop.ibus.setup",),
        "programas": ("ibus-setup",),
        "tipo": "gtk",
        "version": "3",
        "prueba": "PC de Patrick, Ubuntu + GNOME (Wayland), 22-12-2026: crece con "
                  "GDK_DPI_SCALE=1.5 (registro, entrada 96)",
    },
    {
        "nombre": "im-config",
        "ids": ("im-config",),
        "programas": ("im-config",),
        "tipo": "gtk",
        "version": "3",
        "prueba": "PC de Patrick, Ubuntu + GNOME (Wayland), 22-12-2026: crece con "
                  "GDK_DPI_SCALE=1.5 (registro, entrada 96)",
    },
    {
        "nombre": "NVIDIA X Server Settings",
        "ids": ("nvidia-settings",),
        "programas": ("nvidia-settings",),
        "tipo": "gtk",
        "version": "3",
        "prueba": "PC de Patrick, Ubuntu + GNOME (Wayland), 22-12-2026: crece con "
                  "GDK_DPI_SCALE=1.5 (registro, entrada 96)",
    },
    {
        "nombre": "XTerm",
        "ids": ("debian-xterm", "debian-uxterm", "xterm", "uxterm"),
        "programas": ("xterm", "uxterm"),
        "tipo": "xterm",
        "version": "",
        "prueba": "PC de Patrick, 28-12-2026: a escala 2 se ve el doble de grande con "
                  "-fa Monospace -fs 14 (registro, entradas 106 y 108)",
    },
    {
        "nombre": "Steam",
        "ids": ("steam", "com.valvesoftware.steam"),
        "programas": ("steam",),
        "tipo": "propio",
        "version": "",
        "consejo": _("Steam no hace caso a la escala de su lanzador. Cámbiala dentro de Steam: en "
                     "sus ajustes, apartado Accesibilidad."),
        "prueba": "PC de Patrick, 28-12-2026: ni STEAM_FORCE_DESKTOPUI_SCALING ni "
                  "-forcedesktopscaling; sí el ajuste de Accesibilidad (registro, entradas 96, "
                  "105 y 106)",
    },
)


def buscar(id_lanzador, programa):
    """Entrada de CONOCIDAS que corresponde al lanzador, o None."""
    id_corto = id_lanzador.lower()
    if id_corto.endswith(".desktop"):
        id_corto = id_corto[:-8]
    nombre_programa = os.path.basename(programa).lower()
    for app in CONOCIDAS:
        if id_corto in app["ids"] or nombre_programa in app["programas"]:
            return app
    return None
