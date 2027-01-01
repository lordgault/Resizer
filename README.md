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
  - **GTK**: `GDK_SCALE`, solo escalas enteras (1 o 2). En GTK 3 con decimales se usa `GDK_DPI_SCALE`, que solo agranda el texto. GTK 4 no admite decimales por app. En Wayland, GTK no hace caso a `GDK_SCALE`, así que con escala 2 Resizer abre la app en modo X11 (`GDK_BACKEND=x11,wayland`).
  - **Java**: `JAVA_TOOL_OPTIONS=-Dsun.java2d.uiScale`, solo escalas enteras (1 o 2).
  - **XTerm y UXTerm**: letra más grande con `-fa Monospace -fs` (admite decimales; los menús no crecen).
- **Steam** no hace caso a la escala de su lanzador: Resizer te indica que la cambies en los ajustes de Steam, apartado Accesibilidad.
- Reconoce también apps que arrancan con un script intermedio (LibreOffice, navegadores de Mozilla, Remmina…) y tiene una lista propia de apps conocidas con ajustes probados (`src/conocidas.py`). Si una app tuya no se reconoce, abre un aviso en GitHub con su nombre y la línea `Exec` de su lanzador.
- También puedes elegir el método a mano.
- Guarda el cambio en una **copia** del lanzador en `~/.local/share/applications`; el original del sistema no se toca.
- Si el único lanzador de una app está en tu carpeta personal, antes de cambiarlo guarda una **copia de seguridad exacta**.
- **«Quitar ajuste»** lo deja todo como estaba: la copia de Resizer va a la papelera y, si había copia de seguridad, vuelve el lanzador de antes.
- **«Quitar todos…»**, en Inicio, hace lo mismo con todas las apps ajustadas a la vez. Úsalo antes de desinstalar Resizer si no quieres conservar los ajustes: al desinstalarlo, los lanzadores ajustados se quedan como están.
- Te avisa en **«Para revisar»** si una app ajustada ya no está en el equipo (su lanzador se quedaría en el menú sin abrir nada) o si una actualización ha cambiado su lanzador original.
- Si la app **arranca sola al iniciar sesión** (como pCloud, que se queda en la bandeja), la escala se pone también en su entrada de `~/.config/autostart`, con copia de seguridad. Si no, la app arrancaría sin escala y su icono del menú solo traería al frente la que ya está abierta.
- Algunas apps, como pCloud, reescriben su archivo de inicio al arrancar y quitan la escala. Para ellas, **«Abrir al iniciar sesión con esta escala»** crea un arranque propio de Resizer (`~/.config/autostart/resizer-….desktop`) que la app no toca; antes hay que desactivar el arranque en los ajustes de la app.
- El escritorio puede abrir algunas apps de GNOME sin usar su lanzador, a través de su servicio D-Bus. Para que tampoco pierdan la escala, Resizer guarda una copia de ese servicio en `~/.local/share/dbus-1/services`; «Quitar ajuste» la manda a la papelera.
- **«Añadir…»** crea un lanzador para programas o AppImages que no tienen, con el icono de la propia AppImage. Si el programa ya tiene lanzador, te lleva a él en lugar de duplicarlo.
- Interfaz en español, inglés, francés, alemán e italiano, según el idioma del sistema. Las traducciones no están revisadas por hablantes nativos.

Si la app ya estaba abierta, ciérrala del todo antes de probar. Puede que tengas que cerrar sesión y volver a entrar, o reiniciar el equipo, para que el menú de aplicaciones de GNOME note los cambios.

**Si vienes de la 0.6 o anterior:** en Wayland, los ajustes de apps GTK con escala 2 podían no tener efecto. Resizer los marca desde la 0.8 en amarillo; elige la app y pulsa «Guardar» para rehacerlos.

**Si vienes de la 0.8 o la 0.9:** si en Inicio aparece «Para revisar», abre cada app de ese grupo y sigue lo que indica.

**Si vienes de la 0.8:** tus ajustes siguen funcionando. Para que las apps de GNOME ya ajustadas tengan también la escala en su servicio D-Bus, elígelas y pulsa «Guardar» otra vez.

## Instalar

Hay dos formatos: **Flatpak** (recomendado, funciona en cualquier distribución con Flatpak) y **AppImage** (sin instalar nada, pero necesita GTK 4 y libadwaita en el sistema).

### Flatpak

Descarga `resizer-v1.0.flatpak` de la [última versión](https://github.com/lordgault/Resizer/releases/latest) e instálalo:

```
flatpak install resizer-v1.0.flatpak
```

Necesita el runtime de GNOME 51, que Flatpak descarga de Flathub si no lo tienes.

### Permisos del Flatpak

- Lee el sistema **solo en modo lectura**, para encontrar los lanzadores y detectar el tipo de cada app.
- Escribe solo en `~/.local/share/applications` (las copias de los lanzadores), en `~/.local/share/resizer-respaldos` (copias de seguridad), en `~/.config/autostart` (inicio automático), en `~/.local/share/dbus-1/services` (servicios D-Bus con escala) y en la papelera.
- Para leer el icono de una AppImage, la ejecuta con la opción `--appimage-extract`, que extrae archivos sin abrir el programa.

### AppImage

Descarga `resizer-v1.0.AppImage` de la [última versión](https://github.com/lordgault/Resizer/releases/latest), dale permiso de ejecución y ábrela:

```
chmod +x resizer-v1.0.AppImage
./resizer-v1.0.AppImage
```

También puedes darle permiso desde el gestor de archivos (Propiedades → «Ejecutable como programa») y abrirla con doble clic.

- Es una AppImage **ligera**: dentro solo va Resizer. Usa el Python 3, GTK 4 y **libadwaita 1.5 o posterior** de tu sistema. Ubuntu 24.04 ya tiene libadwaita 1.5 en sus repositorios. Si te faltan, instala `python3-gi`, `gir1.2-gtk-4.0` y `gir1.2-adw-1` (Ubuntu y Debian) o `python3-gobject`, `gtk4` y `libadwaita` (Fedora). Si tu sistema no tiene libadwaita 1.5, usa el Flatpak.
- No necesita `libfuse2`, pero sí FUSE, que traen casi todas las distribuciones.
- Sin el aislamiento de Flatpak, Resizer tiene los mismos permisos que tu usuario. Igualmente, solo escribe en `~/.local/share/applications`, `~/.local/share/resizer-respaldos`, `~/.config/autostart`, `~/.local/share/dbus-1/services` y la papelera.
- La AppImage no se añade sola al menú de aplicaciones ni se actualiza sola.
- **Si pasas del Flatpak a la AppImage, o al revés:** desde la 0.8 los dos formatos guardan las copias de seguridad de los lanzadores en la misma carpeta, `~/.local/share/resizer-respaldos`. Las que el Flatpak guardaba antes entre sus datos se copian ahí al abrir el Flatpak, sin borrar las antiguas. Ábrelo una vez antes de desinstalarlo.

## Construir

**Flatpak:**

```
flatpak-builder --force-clean --repo=repo builddir flatpak/io.github.lordgault.Resizer.yml
flatpak build-bundle --runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo repo resizer-v1.0.flatpak io.github.lordgault.Resizer
```

**AppImage**, con [appimagetool](https://github.com/AppImage/appimagetool/releases):

```
sh appimage/construir.sh /ruta/a/appimagetool-x86_64.AppImage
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

Versión 1.0, probada en Ubuntu con GNOME. Se publica en GitHub como Flatpak y AppImage; no en Flathub.

## Licencia

Copyright © 2026 Patrick.

GPL-3.0-or-later. Consulta [LICENSE](LICENSE).

---

<a id="english"></a>
## English

Some apps look too small on high-resolution screens, and GNOME's scaling changes the whole desktop at once. **Resizer enlarges only the apps you choose**, one by one, from their launcher.

![Resizer window with the list of apps](capturas/resizer-inicio.png)

> ⚠️ **Made with AI.** Resizer's code, translations, icon and documentation were written by Claude, an AI by Anthropic, following the instructions of Patrick, the project's author, who directed it and tested it on their PC. Review it before use, as with any program.

- Detects what each app is built with (Qt, GTK, Electron…) and picks how to scale it: `QT_SCALE_FACTOR` for Qt, `--force-device-scale-factor` for Electron, `GDK_SCALE` for GTK (whole numbers only; GTK 3 with decimals uses `GDK_DPI_SCALE`, text only; GTK 4 has no per-app decimal scaling; on Wayland GTK ignores `GDK_SCALE`, so at scale 2 Resizer opens the app in X11 mode), `JAVA_TOOL_OPTIONS=-Dsun.java2d.uiScale` for Java (whole numbers only), and a bigger font for XTerm and UXTerm. Steam ignores its launcher's scale, so Resizer points you to Steam's own setting, under Accessibility. It also follows launcher scripts (LibreOffice, Mozilla browsers, Remmina…) and keeps its own list of known apps with tested settings (`src/conocidas.py`); if one of your apps isn't recognised, open an issue with its name and its launcher's `Exec` line. You can also choose the method by hand.
- Saves the change in a **copy** of the launcher in `~/.local/share/applications`; the system's original is never touched. When an app's only launcher is in your home folder, it keeps an **exact backup** first.
- **“Remove Adjustment”** puts everything back as it was, and **“Remove All…”**, on the Home page, does it for every adjusted app at once. Use it before uninstalling Resizer if you don't want to keep the adjustments: uninstalling leaves adjusted launchers as they are.
- **“Needs review”** lists adjusted apps that are no longer on the computer (their launcher would stay in the menu and open nothing) or whose original launcher has been changed by an update.
- If the app **starts automatically at login** (like pCloud, which stays in the tray), the scale is also set in its `~/.config/autostart` entry, with a backup. Some apps, such as pCloud, rewrite that file and remove the scale; for them, **“Open at login with this scale”** creates Resizer's own autostart entry instead (turn off the app's own autostart first).
- The desktop can open some GNOME apps without their launcher, through their D-Bus service. So that they keep the scale, Resizer saves a copy of that service in `~/.local/share/dbus-1/services`; “Remove Adjustment” sends it to the Trash.
- **“Add…”** creates launchers for programs and AppImages that have none, using the AppImage's own icon, without duplicating existing launchers.
- Interface in Spanish, English, French, German and Italian, following the system language. Translations have not been reviewed by native speakers.

If the app was already open, close it completely first. You may need to log out and back in, or restart the computer, for GNOME's applications menu to notice changes. **Coming from 0.6 or earlier:** scale 2 on GTK apps could have no effect on Wayland; Resizer 0.8 and later mark those adjustments in yellow, and saving them again fixes them. **Coming from 0.8:** your adjustments keep working; save your adjusted GNOME apps again to add the scale to their D-Bus service too.

**Install (Flatpak, recommended):** download `resizer-v1.0.flatpak` from the [latest release](https://github.com/lordgault/Resizer/releases/latest) and run `flatpak install resizer-v1.0.flatpak` (needs the GNOME 51 runtime from Flathub). The Flatpak reads the system **read-only** and writes only to `~/.local/share/applications`, `~/.local/share/resizer-respaldos` (backups), `~/.config/autostart`, `~/.local/share/dbus-1/services` (scaled D-Bus services) and the Trash.

**Install (AppImage):** download `resizer-v1.0.AppImage` from the same release, run `chmod +x resizer-v1.0.AppImage` and open it. It is a **lightweight** AppImage that uses your system's Python 3, GTK 4 and **libadwaita 1.5 or newer** (Ubuntu 24.04 has libadwaita 1.5 in its repositories; if missing, install `python3-gi`, `gir1.2-gtk-4.0` and `gir1.2-adw-1` on Ubuntu/Debian, or `python3-gobject`, `gtk4` and `libadwaita` on Fedora). It does not need `libfuse2`. It does not add itself to the menu or update itself. Since 0.8 the Flatpak and the AppImage keep launcher backups in the same folder, `~/.local/share/resizer-respaldos`; the Flatpak copies its older backups there when opened, so open it once before uninstalling it.

**Build:** see the commands above (`sh appimage/construir.sh /path/to/appimagetool-x86_64.AppImage` for the AppImage). **License:** Copyright © 2026 Patrick. GPL-3.0-or-later, see [LICENSE](LICENSE).
