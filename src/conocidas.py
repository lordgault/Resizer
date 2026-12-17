"""Lista propia de apps conocidas (v0.6, 17-12-2026).

Para las apps que Resizer no puede reconocer mirando sus archivos (por ejemplo,
una AppImage, que no se puede abrir sin ejecutarla) o que necesitan un ajuste
especial. Solo entran apps cuyo ajuste se ha PROBADO en un equipo real; cada
entrada dice dónde y cuándo.

Cada entrada:
  ids        nombres del lanzador (.desktop) sin la extensión, en minúsculas
  programas  nombres del programa de la línea Exec, en minúsculas
  tipo       qt, electron, chromium, gtk o java
  version    para gtk: "3", "4" o "x11" (solo escala entera y en modo X11)
  prueba     de dónde sale el dato (no se enseña en la ventana)

Para proponer una app nueva: abrir un aviso (issue) en
https://github.com/lordgault/Resizer con el nombre de la app, la línea Exec
de su lanzador y el ajuste que le funciona.
"""

import os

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
