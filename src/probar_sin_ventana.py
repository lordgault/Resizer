"""Prueba de la parte sin ventana de Resizer (prototipo 0.1, 11-12-2026).

Solo lee: muestra los lanzadores, el tipo detectado y cómo quedaría la línea
Exec con la escala pedida. No escribe nada.

Uso:
  python3 probar_sin_ventana.py                  # todas las apps, escala 1,3
  python3 probar_sin_ventana.py pinokio obs vlc  # solo las que contengan esos nombres
  python3 probar_sin_ventana.py --escala 1.25 obs
  python3 probar_sin_ventana.py --metodo qt vlc  # método manual en lugar del automático
  python3 probar_sin_ventana.py --completo obs   # muestra también la copia entera
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from deteccion import detectar          # noqa: E402
from lanzadores import buscar_lanzadores, escala_actual, generar_copia  # noqa: E402


def main():
    p = argparse.ArgumentParser(description="Prueba sin ventana de Resizer (solo lectura).")
    p.add_argument("filtros", nargs="*", help="parte del nombre o del id de las apps")
    p.add_argument("--escala", type=float, default=1.3)
    p.add_argument("--metodo", choices=["qt", "electron", "gtk", "java"], help="método manual")
    p.add_argument("--completo", action="store_true", help="muestra la copia entera")
    p.add_argument("--ocultos", action="store_true", help="incluye lanzadores ocultos")
    args = p.parse_args()

    filtros = [f.lower() for f in args.filtros]
    lanzadores = buscar_lanzadores(incluir_ocultos=args.ocultos)
    if filtros:
        lanzadores = [l for l in lanzadores
                      if any(f in l.nombre.lower() or f in l.id.lower() for f in filtros)]
    if not lanzadores:
        print("No he encontrado lanzadores con esos nombres.")
        return

    resumen = {}
    for l in lanzadores:
        d = detectar(l)
        metodo = args.metodo or d.metodo
        resumen[d.tipo] = resumen.get(d.tipo, 0) + 1
        print(f"== {l.nombre}  ({l.id})")
        print(f"   archivo:   {l.ruta}  [{l.origen}]")
        if l.original:
            print(f"   tapa a:    {l.original.ruta}  [{l.original.origen}]")
        if l.escala_resizer:
            print(f"   copia hecha por Resizer, escala {l.escala_resizer}")
        ajuste = escala_actual(l.exec)
        if ajuste:
            print(f"   ya tiene:  {ajuste}")
        print(f"   tipo:      {d.tipo}  ({d.motivo})")
        print(f"   método:    {metodo or 'ninguno'}{' (manual)' if args.metodo else ''}")
        propuesta = generar_copia(l, args.escala, metodo, d.version)
        print(f"   Exec ahora:   {propuesta.exec_antes}")
        print(f"   Exec con {args.escala:g}: {propuesta.exec_despues or '(no se aplicaría)'}")
        for aviso in propuesta.avisos:
            print(f"   aviso:     {aviso}")
        if args.completo and propuesta.texto:
            print(f"   --- copia que se guardaría en {propuesta.ruta_destino} ---")
            print(propuesta.texto, end="")
            print("   --- fin ---")
        print()
    print("Resumen por tipo:", ", ".join(f"{t}: {n}" for t, n in sorted(resumen.items())))
    print("No se ha escrito nada.")


if __name__ == "__main__":
    main()
