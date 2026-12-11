"""Traducción de la interfaz de Resizer (v0.3, 11-12-2026).

Los textos del código están en español, que es el idioma de base. Las traducciones
están en archivos .po (formato de gettext), uno por idioma: en.po, fr.po, de.po e it.po.

El idioma sale del sistema, igual que en gettext: variables LANGUAGE, LC_ALL,
LC_MESSAGES y LANG, por ese orden. Si no hay traducción para ese idioma, se ve
en español.

Resizer lee los .po directamente, sin compilarlos a .mo: así no hace falta
msgfmt ni en el PC ni en el SDK de Flatpak. Se buscan en:
  - <carpeta de este archivo>/../po   (al ejecutar desde la carpeta del proyecto)
  - <carpeta de este archivo>/po      (dentro del Flatpak: /app/share/resizer/po)

Uso en el código:
  from traduccion import _, C_
  _("Guardar")                      -> texto traducido
  _("Guardado en {ruta}").format(ruta=...)
  C_("separador decimal", ",")      -> texto con contexto (pgettext)
"""

import gettext
import os

DOMINIO = "resizer"
AQUI = os.path.dirname(os.path.abspath(__file__))
CARPETAS_PO = (os.path.join(AQUI, "..", "po"), os.path.join(AQUI, "po"))


# ---------------------------------------------------------------------------
# Lector de archivos .po
# ---------------------------------------------------------------------------

def _cadena(texto):
    """Contenido de una cadena entre comillas de un .po ("..." con escapes de C)."""
    texto = texto.strip()
    if len(texto) < 2 or texto[0] != '"' or texto[-1] != '"':
        raise ValueError(f"línea de .po mal formada: {texto!r}")
    salida, i, cuerpo = [], 0, texto[1:-1]
    escapes = {"n": "\n", "t": "\t", '"': '"', "\\": "\\", "r": "\r"}
    while i < len(cuerpo):
        c = cuerpo[i]
        if c == "\\" and i + 1 < len(cuerpo):
            salida.append(escapes.get(cuerpo[i + 1], cuerpo[i + 1]))
            i += 2
        else:
            salida.append(c)
            i += 1
    return "".join(salida)


def leer_po(ruta):
    """Lee un .po y devuelve una lista de entradas (dict con contexto, id, texto, difusa).

    Solo admite lo que usa Resizer: msgctxt, msgid y msgstr (sin plurales).
    """
    entradas = []
    actual = {"contexto": None, "id": None, "texto": None, "difusa": False}
    campo = None

    def cerrar():
        nonlocal actual
        if actual["id"] is not None:
            entradas.append(actual)
        actual = {"contexto": None, "id": None, "texto": None, "difusa": False}

    with open(ruta, encoding="utf-8") as f:
        for linea in f:
            linea = linea.rstrip("\n")
            limpia = linea.strip()
            if not limpia:
                cerrar()
                campo = None
                continue
            if limpia.startswith("#,") and "fuzzy" in limpia:
                actual["difusa"] = True
                continue
            if limpia.startswith("#"):
                continue
            for clave, nombre in (("msgctxt", "contexto"), ("msgid", "id"), ("msgstr", "texto")):
                if limpia.startswith(clave + " "):
                    if nombre == "contexto" and actual["id"] is not None:
                        cerrar()
                    campo = nombre
                    actual[nombre] = _cadena(limpia[len(clave):])
                    break
            else:
                if limpia.startswith('"') and campo:
                    actual[campo] += _cadena(limpia)
                else:
                    raise ValueError(f"{ruta}: no entiendo la línea {linea!r}")
    cerrar()
    return entradas


def catalogo_de_po(ruta):
    """Diccionario {id (con contexto, como gettext): traducción}, sin vacías ni difusas."""
    catalogo = {}
    for e in leer_po(ruta):
        if not e["id"] or not e["texto"] or e["difusa"]:
            continue
        clave = e["id"] if e["contexto"] is None else f"{e['contexto']}\x04{e['id']}"
        catalogo[clave] = e["texto"]
    return catalogo


# ---------------------------------------------------------------------------
# Elección del idioma
# ---------------------------------------------------------------------------

def idiomas_del_sistema():
    """Idiomas pedidos, como gettext: ['fr_FR', 'fr', ...]. Vacío si es C/POSIX."""
    for variable in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        valor = os.environ.get(variable)
        if valor:
            break
    else:
        return []
    idiomas = []
    for parte in valor.split(":"):
        parte = parte.split(".")[0].split("@")[0]
        if not parte or parte in ("C", "POSIX"):
            continue
        for candidato in (parte, parte.split("_")[0]):
            if candidato not in idiomas:
                idiomas.append(candidato)
    return idiomas


class _Traducciones(gettext.GNUTranslations):
    """GNUTranslations rellenada desde un .po en lugar de un .mo."""

    def __init__(self, catalogo):
        gettext.NullTranslations.__init__(self)
        self._catalog = catalogo
        self._charset = "utf-8"
        self.plural = lambda n: int(n != 1)


def cargar(idiomas=None):
    """Traducciones para el primer idioma que tenga .po; si no hay, el español del código."""
    for idioma in (idiomas if idiomas is not None else idiomas_del_sistema()):
        if idioma.split("_")[0] == "es":
            break  # el español es el idioma del código
        for carpeta in CARPETAS_PO:
            ruta = os.path.join(carpeta, idioma + ".po")
            if os.path.isfile(ruta):
                try:
                    return idioma, _Traducciones(catalogo_de_po(ruta))
                except (OSError, ValueError):
                    continue
    return "es", gettext.NullTranslations()


IDIOMA, _traducciones = cargar()


def _(texto):
    return _traducciones.gettext(texto)


def C_(contexto, texto):
    return _traducciones.pgettext(contexto, texto)
