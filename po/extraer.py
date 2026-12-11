"""Saca los textos traducibles del código y pone al día los .po (v0.3, 11-12-2026).

Busca en src/*.py las llamadas _("…") y C_("contexto", "…") con texto fijo y:
  - escribe po/resizer.pot (la plantilla, con todos los textos en español);
  - en cada po/<idioma>.po conserva las traducciones que ya había, añade los textos
    nuevos sin traducir y deja los que ya no se usan como comentario (#~).

Uso, desde la carpeta del proyecto:
  python3 -B po/extraer.py
No necesita gettext ni nada instalado aparte de Python.
"""

import ast
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(AQUI, "..", "src")
sys.path.insert(0, SRC)
from traduccion import leer_po  # noqa: E402

IDIOMAS = ("en", "fr", "de", "it")


def textos_del_codigo():
    """Lista ordenada de (contexto o None, texto, ['archivo:línea', ...])."""
    vistos = {}
    for nombre in sorted(os.listdir(SRC)):
        if not nombre.endswith(".py"):
            continue
        ruta = os.path.join(SRC, nombre)
        with open(ruta, encoding="utf-8") as f:
            arbol = ast.parse(f.read(), ruta)
        for nodo in ast.walk(arbol):
            if not (isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Name)):
                continue
            args = nodo.args
            if nodo.func.id == "_" and len(args) == 1:
                contexto, texto = None, args[0]
            elif nodo.func.id == "C_" and len(args) == 2 and isinstance(args[0], ast.Constant):
                contexto, texto = args[0].value, args[1]
            else:
                continue
            if not (isinstance(texto, ast.Constant) and isinstance(texto.value, str)):
                print(f"Aviso: {nombre}:{nodo.lineno}: _() sin texto fijo, no se traduce.")
                continue
            clave = (contexto, texto.value)
            vistos.setdefault(clave, []).append(f"{nombre}:{nodo.lineno}")
    return sorted(vistos.items(), key=lambda e: e[1][0].split(":")[0] + f"{int(e[1][0].split(':')[1]):06d}")


def _po(texto):
    """Texto como cadena de .po, partida en líneas en los saltos de línea."""
    escapado = texto.replace("\\", "\\\\").replace('"', '\\"').replace("\t", "\\t")
    partes = escapado.split("\n")
    if len(partes) == 1:
        return f'"{escapado}"'
    trozos = [p + "\\n" for p in partes[:-1]] + ([partes[-1]] if partes[-1] else [])
    return '""\n' + "\n".join(f'"{t}"' for t in trozos)


def cabecera(idioma):
    return (
        'msgid ""\n'
        'msgstr ""\n'
        '"Project-Id-Version: Resizer\\n"\n'
        f'"Language: {idioma}\\n"\n'
        '"MIME-Version: 1.0\\n"\n'
        '"Content-Type: text/plain; charset=UTF-8\\n"\n'
        '"Content-Transfer-Encoding: 8bit\\n"\n'
    )


def escribir(ruta, idioma, textos, traducidos, nota=""):
    lineas = []
    if nota:
        lineas += [f"# {l}" for l in nota.splitlines()]
    lineas.append(cabecera(idioma))
    usados = set()
    for (contexto, texto), sitios in textos:
        usados.add((contexto, texto))
        lineas.append("#: " + " ".join(sitios))
        if "{" in texto:
            lineas.append("#, python-brace-format")
        if contexto is not None:
            lineas.append(f"msgctxt {_po(contexto)}")
        lineas.append(f"msgid {_po(texto)}")
        lineas.append(f"msgstr {_po(traducidos.get((contexto, texto), ''))}")
        lineas.append("")
    for (contexto, texto), traduccion in traducidos.items():
        if (contexto, texto) not in usados and traduccion:
            if contexto is not None:
                lineas += ["#~ msgctxt " + l for l in _po(contexto).splitlines()]
            lineas += ["#~ msgid " + l for l in _po(texto).splitlines()]
            lineas += ["#~ msgstr " + l for l in _po(traduccion).splitlines()]
            lineas.append("")
    with open(ruta, "w", encoding="utf-8") as f:
        f.write("\n".join(lineas).rstrip("\n") + "\n")


def principal():
    textos = textos_del_codigo()
    escribir(os.path.join(AQUI, "resizer.pot"), "", textos, {},
             "Plantilla de traducción de Resizer. Se genera con po/extraer.py: no editar a mano.")
    for idioma in IDIOMAS:
        ruta = os.path.join(AQUI, idioma + ".po")
        traducidos, nota = {}, ""
        if os.path.exists(ruta):
            with open(ruta, encoding="utf-8") as f:
                nota = "\n".join(l[2:] for l in f.read().splitlines()
                                 if l.startswith("# "))
            for e in leer_po(ruta):
                if e["id"]:
                    traducidos[(e["contexto"], e["id"])] = e["texto"]
        escribir(ruta, idioma, textos, traducidos, nota)
        faltan = sum(1 for (c, t), _s in textos if not traducidos.get((c, t)))
        print(f"{idioma}.po: {len(textos)} textos, {faltan} sin traducir")


if __name__ == "__main__":
    principal()
