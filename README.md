# Resizer

![Icono de Resizer](flatpak/io.github.lordgault.Resizer.svg)

**Español** · [English](#english)

Algunas apps se ven demasiado pequeñas en pantallas de alta resolución, y la escala de GNOME cambia todo el escritorio a la vez. **Resizer agranda solo las apps que elijas**, una a una, desde su lanzador.

![Ventana de Resizer con la lista de apps](capturas/resizer-inicio.png)

> ⚠️ **Hecho con IA.** El código, las traducciones, el icono y la documentación de Resizer los ha escrito Claude, una IA de Anthropic, siguiendo las indicaciones de Patrick, autor del proyecto, que lo ha dirigido y probado en su PC. Revísalo antes de usarlo, como con cualquier programa.

## Qué hace

- Detecta con qué está hecha cada app (Qt, GTK, Electron…) y elige la forma de escalarla:
  - **Qt**: variable `QT_SCALE_FACTOR` (admite decimales, por ejemplo 1,25).
  - **Electron**: opción `--force-device-scale-factor` (admite decimales).
  - **GTK**: `GDK_SCALE`, solo escalas enteras (1 o 2). En GTK 3 con decimales se usa `GDK_DPI_SCALE`, que solo agranda el texto. GTK 4 no admite decimales por app.
- También puedes elegir el método a mano.
- Guarda el cambio en una **copia** del lanzador en `~/.local/share/applications`; el original del sistema no se toca.
- Si el único lanzador de una app está en tu carpeta personal, antes de cambiarlo guarda una **copia de seguridad exacta**.
- **«Quitar ajuste»** lo deja todo como estaba: la copia de Resizer va a la papelera y, si había copia de seguridad, vuelve el lanzador de antes.
- Si la app **arranca sola al iniciar sesión** (como pCloud, que se queda en la bandeja), la escala se pone también en su entrada de `~/.config/autostart`, con copia de seguridad. Si no, la app arrancaría sin escala y su icono del menú solo traería al frente la que ya está abierta.
- Algunas apps, como pCloud, reescriben su archivo de inicio al arrancar y quitan la escala. Para ellas, **«Abrir al iniciar sesión con esta escala»** crea un arranque propio de Resizer (`~/.config/autostart/resizer-….desktop`) que la app no toca; antes hay que desactivar el arranque en los ajustes de la app.
- **«Añadir…»** crea un lanzador para programas o AppImages que no tienen, con el icono de la propia AppImage. Si el programa ya tiene lanzador, te lleva a él en lugar de duplicarlo.
- Interfaz en español, inglés, francés, alemán e italiano, según el idioma del sistema. Las traducciones no están revisadas por hablantes nativos.

Puede que tengas que cerrar sesión y volver a entrar, o reiniciar el equipo, para que el menú de aplicaciones de GNOME note los cambios.

## Instalar

Descarga `resizer-v0.5.1.flatpak` de la [última versión](https://github.com/lordgault/Resizer/releases/latest) e instálalo:

```
flatpak install resizer-v0.5.1.flatpak
```

Necesita el runtime de GNOME 51, que Flatpak descarga de Flathub si no lo tienes.

### Permisos del Flatpak

- Lee el sistema **solo en modo lectura**, para encontrar los lanzadores y detectar el tipo de cada app.
- Escribe solo en `~/.local/share/applications` (las copias de los lanzadores), en `~/.config/autostart` (inicio automático) y en la papelera.
- Para leer el icono de una AppImage, la ejecuta con la opción `--appimage-extract`, que extrae archivos sin abrir el programa.

## Construir

```
flatpak-builder --force-clean --repo=repo builddir flatpak/io.github.lordgault.Resizer.yml
flatpak build-bundle --runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo repo resizer-v0.5.1.flatpak io.github.lordgault.Resizer
```

Para probarlo sin Flatpak (necesita Python 3 con PyGObject, GTK 4 y libadwaita):

```
python3 -B src/resizer.py
```

## Traducciones

Los textos están en español en el código y las traducciones en `po/` (formato gettext). Después de cambiar textos:

```
python3 -B po/extraer.py
```

## Estado

Versión 0.5.1, probada en Ubuntu con GNOME. No se publica en Flathub.

## Licencia

Copyright © 2026 Patrick.

GPL-3.0-or-later. Consulta [LICENSE](LICENSE).

---

<a id="english"></a>
## English

Some apps look too small on high-resolution screens, and GNOME's scaling changes the whole desktop at once. **Resizer enlarges only the apps you choose**, one by one, from their launcher.

![Resizer window with the list of apps](capturas/resizer-inicio.png)

> ⚠️ **Made with AI.** Resizer's code, translations, icon and documentation were written by Claude, an AI by Anthropic, following the instructions of Patrick, the project's author, who directed it and tested it on their PC. Review it before use, as with any program.

- Detects what each app is built with (Qt, GTK, Electron…) and picks how to scale it: `QT_SCALE_FACTOR` for Qt, `--force-device-scale-factor` for Electron, `GDK_SCALE` for GTK (whole numbers only; GTK 3 with decimals uses `GDK_DPI_SCALE`, text only; GTK 4 has no per-app decimal scaling). You can also choose the method by hand.
- Saves the change in a **copy** of the launcher in `~/.local/share/applications`; the system's original is never touched. When an app's only launcher is in your home folder, it keeps an **exact backup** first.
- **“Remove Adjustment”** puts everything back as it was.
- If the app **starts automatically at login** (like pCloud, which stays in the tray), the scale is also set in its `~/.config/autostart` entry, with a backup. Some apps, such as pCloud, rewrite that file and remove the scale; for them, **“Open at login with this scale”** creates Resizer's own autostart entry instead (turn off the app's own autostart first).
- **“Add…”** creates launchers for programs and AppImages that have none, using the AppImage's own icon, without duplicating existing launchers.
- Interface in Spanish, English, French, German and Italian, following the system language. Translations have not been reviewed by native speakers.

You may need to log out and back in, or restart the computer, for GNOME's applications menu to notice changes.

**Install:** download `resizer-v0.5.1.flatpak` from the [latest release](https://github.com/lordgault/Resizer/releases/latest) and run `flatpak install resizer-v0.5.1.flatpak` (needs the GNOME 51 runtime from Flathub). The Flatpak reads the system **read-only** and writes only to `~/.local/share/applications`, `~/.config/autostart` and the Trash.

**Build:** see the commands above. **License:** Copyright © 2026 Patrick. GPL-3.0-or-later, see [LICENSE](LICENSE).
