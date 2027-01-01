"""Lectura de lanzadores .desktop y preparación de la copia con escala.

Parte de Resizer, prototipo 0.1 (11-12-2026). Solo usa la biblioteca estándar
de Python, para poder probarse sin ventana.

Funciones que usará la ventana:
  - buscar_lanzadores(incluir_ocultos=False) -> lista de Lanzador
  - generar_copia(lanzador, escala, metodo) -> Propuesta
  - guardar_copia(propuesta) -> ruta escrita   (no la usa el comando de prueba)
  - preparar_quitar(lanzador) -> Quitar         (v0.1.3: para «Quitar ajuste»)
  - reescribir_sin_escala(quitar) -> ruta escrita
  - enviar_a_papelera(ruta, carpeta_papelera) -> ruta en la papelera  (v0.2.1, Flatpak)
  - lanzador_desde_archivo(ruta) -> Lanzador     (v0.1.4: botón «Añadir», un .desktop)
  - lanzador_para_programa(ruta, nombre, icono="") -> Lanzador  (v0.1.4: «Añadir», programa o AppImage)
  - lanzador_de_programa(ruta, lanzadores) -> Lanzador o None  (v0.2.3: evitar duplicados)
  - icono_de_appimage(ruta, carpeta) -> ruta del icono o ''     (v0.2.3)
  - destinos_de_script(ruta) -> lista de programas a los que pasa el control (v0.2.4)
  - guardar_copia(propuesta, carpeta_respaldos=None): copia de seguridad si sustituye uno ajeno (v0.2.4)
  - restaurar_respaldo(quitar): «Quitar ajuste» deja el lanzador de antes (v0.2.4)
  - lanzadores_de_inicio(), inicio_de(lanzador), generar_inicio(...): la escala también
    en el inicio automático, ~/.config/autostart (v0.4)
  - generar_inicio_propio(...), inicio_propio(entradas, lanzador): arranque propio de
    Resizer con escala, para apps que reescriben su propio archivo de inicio (v0.5)
  - reunir_respaldos(): copia a la carpeta común las copias de seguridad que el Flatpak
    guardaba entre sus datos hasta la v0.6 (v0.8)
  - buscar_respaldo(ruta): dónde está ahora una copia de seguridad (v0.8)
  - generar_servicio(...), servicio_propio(lanzador), preparar_quitar_servicio(ruta, ...):
    la escala también en el servicio D-Bus de la app (v0.9)
  - estado_copia(lanzador) -> '', 'falta' o 'cambiada': si la app de una copia ya no está
    o su lanzador original ha cambiado (v1.0)
  - programa_efectivo(exec) -> programa o script que se abre de verdad (v1.0)
  - planes_quitar(lanzador), planes_quitar_todo(): todo lo que hay que deshacer (v1.0)
"""

import locale
import os
import re
import shlex
from dataclasses import dataclass, field

import anfitrion
from traduccion import C_, _  # v0.3: traducción de la interfaz

CARPETA_USUARIO = os.path.join(
    os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"),
    "applications",
)
# v0.2.4: copias de seguridad de los lanzadores ajenos que Resizer sustituye.
# v0.8: la misma carpeta para el Flatpak y la AppImage. Dentro de Flatpak,
# XDG_DATA_HOME es ~/.var/app/<id>/data, que se borra si se desinstala con sus
# datos; por eso ahí se usa ~/.local/share (permiso xdg-data/resizer-respaldos).
CARPETA_RESPALDOS = os.path.join(
    (None if anfitrion.EN_FLATPAK else os.environ.get("XDG_DATA_HOME"))
    or os.path.expanduser("~/.local/share"),
    "resizer-respaldos",
)
# Donde las guardaba el Flatpak hasta la v0.6.
CARPETA_RESPALDOS_FLATPAK = os.path.expanduser(
    "~/.var/app/io.github.lordgault.Resizer/data/resizer-respaldos")

# v0.4: inicio automático del usuario. Dentro de Flatpak, HOME es la carpeta
# personal de verdad y el manifiesto da permiso a xdg-config/autostart.
CARPETA_INICIO = os.path.join(
    (None if anfitrion.EN_FLATPAK else os.environ.get("XDG_CONFIG_HOME"))
    or os.path.expanduser("~/.config"),
    "autostart",
)

# v0.9: servicios D-Bus del usuario, por los que el escritorio puede abrir una app
# sin pasar por su lanzador. Fuera de los datos del Flatpak, como las de arriba.
CARPETA_SERVICIOS = os.path.join(
    (None if anfitrion.EN_FLATPAK else os.environ.get("XDG_DATA_HOME"))
    or os.path.expanduser("~/.local/share"),
    "dbus-1", "services",
)

# Marca que Resizer añade a sus copias, para reconocerlas después.
CLAVE_RESIZER = "X-Resizer-Escala"
CLAVE_RESPALDO = "X-Resizer-Respaldo"   # v0.2.4: copia de lo que había antes
# Marca de los lanzadores que Resizer crea desde cero para un programa (v0.1.4).
CLAVE_CREADO = "X-Resizer-Creado"
# v0.5: en el arranque propio de Resizer, el lanzador del menú del que sale.
CLAVE_LANZADOR = "X-Resizer-Lanzador"
# v1.0: ruta del lanzador original del que sale la copia. Si desaparece, es que la
# app se ha desinstalado y la copia sobra.
CLAVE_ORIGINAL = "X-Resizer-Original"


# ---------------------------------------------------------------------------
# Carpetas de lanzadores
# ---------------------------------------------------------------------------

def carpetas_de_lanzadores():
    """Carpetas 'applications' en orden de prioridad (la primera gana).

    Según la especificación XDG Base Directory, $XDG_DATA_HOME va antes que
    $XDG_DATA_DIRS. Se añaden las de Flatpak y snap por si la sesión no las
    tiene en $XDG_DATA_DIRS.
    """
    bases = [os.path.dirname(CARPETA_USUARIO)]
    if anfitrion.EN_FLATPAK:
        # Dentro de Flatpak, XDG_DATA_DIRS es el del sandbox: se usan las carpetas
        # del PC a través de /run/host (v0.2).
        bases += [anfitrion.local("/usr/local/share"), anfitrion.local("/usr/share")]
    else:
        datos_sistema = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
        bases += [d for d in datos_sistema.split(":") if d]
    bases += [
        os.path.expanduser("~/.local/share/flatpak/exports/share"),
        "/var/lib/flatpak/exports/share",
        "/var/lib/snapd/desktop",
        anfitrion.local("/usr/local/share"),
        anfitrion.local("/usr/share"),
    ]
    vistas, carpetas = set(), []
    for base in bases:
        carpeta = os.path.realpath(os.path.join(base, "applications"))
        if carpeta not in vistas:
            vistas.add(carpeta)
            carpetas.append(carpeta)
    return carpetas


def origen_de_carpeta(carpeta):
    """Etiqueta legible del sitio de donde viene un lanzador."""
    if carpeta == os.path.realpath(CARPETA_USUARIO):
        return "usuario"
    if "/flatpak/" in carpeta:
        return "flatpak"
    if "/snapd/" in carpeta:
        return "snap"
    return "sistema"


# ---------------------------------------------------------------------------
# Lectura de un .desktop
# ---------------------------------------------------------------------------

@dataclass
class Lanzador:
    id: str                 # nombre del archivo, p. ej. "pinokio.desktop"
    ruta: str               # ruta del archivo que manda (el de más prioridad)
    origen: str             # usuario, sistema, flatpak o snap
    nombre: str
    exec: str               # línea Exec= del grupo [Desktop Entry]
    icono: str = ""
    oculto: bool = False
    dbus: bool = False      # DBusActivatable=true
    terminal: bool = False  # Terminal=true (se abre dentro de una terminal)
    lineas: list = field(default_factory=list, repr=False)
    original: "Lanzador | None" = None   # si hay copia de usuario, el lanzador al que tapa
    escala_resizer: str = ""             # valor de X-Resizer-Escala si la copia es de Resizer


def _idiomas_preferidos():
    idioma = os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") \
        or (locale.getlocale()[0] or "")
    idioma = idioma.split(".")[0].split("@")[0]
    resultado = []
    if idioma:
        resultado.append(idioma)            # es_ES
        resultado.append(idioma.split("_")[0])  # es
    return resultado


def leer_grupos(lineas):
    """Devuelve {grupo: {clave: valor}} sin tocar el texto original."""
    grupos, actual = {}, None
    for linea in lineas:
        limpia = linea.strip()
        if not limpia or limpia.startswith("#"):
            continue
        if limpia.startswith("[") and limpia.endswith("]"):
            actual = limpia[1:-1]
            grupos.setdefault(actual, {})
            continue
        if actual is not None and "=" in limpia:
            clave, valor = limpia.split("=", 1)
            grupos[actual].setdefault(clave.strip(), valor.strip())
    return grupos


def leer_lanzador(ruta, id_escritorio, origen):
    try:
        with open(ruta, encoding="utf-8", errors="replace") as f:
            lineas = f.read().splitlines()
    except OSError:
        return None
    entrada = leer_grupos(lineas).get("Desktop Entry")
    if not entrada or entrada.get("Type", "Application") != "Application":
        return None
    nombre = entrada.get("Name", id_escritorio)
    for idioma in _idiomas_preferidos():
        if f"Name[{idioma}]" in entrada:
            nombre = entrada[f"Name[{idioma}]"]
            break
    verdad = lambda clave: entrada.get(clave, "").lower() == "true"
    return Lanzador(
        id=id_escritorio,
        ruta=ruta,
        origen=origen,
        nombre=nombre,
        exec=entrada.get("Exec", ""),
        icono=entrada.get("Icon", ""),
        oculto=verdad("NoDisplay") or verdad("Hidden"),
        dbus=verdad("DBusActivatable"),
        terminal=verdad("Terminal"),
        lineas=lineas,
        escala_resizer=entrada.get(CLAVE_RESIZER, ""),
    )


def buscar_lanzadores(incluir_ocultos=False):
    """Todos los lanzadores, uno por id, con el de más prioridad delante.

    Si el usuario ya tiene una copia en ~/.local/share/applications, el
    lanzador devuelto es la copia y en .original va el del sistema/Flatpak/snap.
    """
    encontrados = {}  # id -> lista de Lanzador por prioridad
    for carpeta in carpetas_de_lanzadores():
        if not os.path.isdir(carpeta):
            continue
        origen = origen_de_carpeta(carpeta)
        for raiz, _dirs, archivos in os.walk(carpeta):
            for archivo in archivos:
                if not archivo.endswith(".desktop"):
                    continue
                ruta = os.path.join(raiz, archivo)
                # Id según la especificación: subcarpetas unidas con '-'.
                id_escritorio = os.path.relpath(ruta, carpeta).replace(os.sep, "-")
                lanzador = leer_lanzador(ruta, id_escritorio, origen)
                if lanzador:
                    encontrados.setdefault(id_escritorio, []).append(lanzador)
    resultado = []
    for lista in encontrados.values():
        principal = lista[0]
        if len(lista) > 1:
            principal.original = lista[1]
        if principal.oculto and not incluir_ocultos:
            continue
        resultado.append(principal)
    resultado.sort(key=lambda l: l.nombre.lower())
    return resultado


# ---------------------------------------------------------------------------
# Trocear la línea Exec conservando las posiciones
# ---------------------------------------------------------------------------

def trozos_exec(exec_linea):
    """Lista de (texto_sin_comillas, inicio, fin) de cada argumento."""
    trozos, i, n = [], 0, len(exec_linea)
    while i < n:
        while i < n and exec_linea[i] == " ":
            i += 1
        if i >= n:
            break
        inicio, texto = i, []
        while i < n and exec_linea[i] != " ":
            if exec_linea[i] == '"':
                i += 1
                while i < n and exec_linea[i] != '"':
                    if exec_linea[i] == "\\" and i + 1 < n:
                        i += 1
                    texto.append(exec_linea[i])
                    i += 1
                i += 1  # comilla de cierre
            else:
                texto.append(exec_linea[i])
                i += 1
        trozos.append(("".join(texto), inicio, i))
    return trozos


def es_flatpak_run(trozos):
    """Si la orden es 'flatpak run ...', devuelve (índice de 'run', índice del id)."""
    if len(trozos) < 3 or os.path.basename(trozos[0][0]) != "flatpak" or trozos[1][0] != "run":
        return None
    for i in range(2, len(trozos)):
        if not trozos[i][0].startswith("-"):
            return 1, i
    return None


RE_VARIABLE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
# Opciones de env que llevan su valor en el argumento siguiente (manual de GNU env).
ENV_CON_VALOR = ("-u", "--unset", "-C", "--chdir")


def _tras_opciones_env(trozos):
    """Posición detrás de 'env' y sus opciones: ahí van las variables (v1.0)."""
    i = 1
    while i < len(trozos) and trozos[i][0].startswith("-"):
        i += 2 if trozos[i][0] in ENV_CON_VALOR else 1
    return min(i, len(trozos))


def ejecutable_de(exec_linea):
    """Primer argumento que es el programa (salta 'env', sus opciones y VAR=valor)."""
    trozos = trozos_exec(exec_linea)
    i = 0
    if trozos and os.path.basename(trozos[0][0]) == "env":
        i = _tras_opciones_env(trozos)
        while i < len(trozos) and RE_VARIABLE.match(trozos[i][0]):
            i += 1
    return (trozos[i][0], i) if i < len(trozos) else ("", i)


# v1.0: programas que solo abren otro: «python3 app.py», «bash app.sh», «sh -c "app"».
RE_SHELL = re.compile(r"^(sh|bash|dash|zsh)$")
RE_PYTHON = re.compile(r"^python[0-9.]*$")
RE_INTERPRETE = re.compile(r"^(sh|bash|dash|zsh|python[0-9.]*|perl|ruby|gjs|gjs-console)$")
# Órdenes que suelen ir delante de la app en «sh -c "sleep 5; app"».
ORDENES_PREVIAS = ("sleep", "export", "test", "[", "true", "unset", "set")


def _expandir(ruta, carpeta=""):
    """$HOME, ~ y rutas relativas a una carpeta, si se sabe cuál es."""
    casa = os.path.expanduser("~")
    ruta = re.sub(r"^(~|\$HOME|\$\{HOME\})(?=/|$)", lambda _m: casa, ruta)
    if "/" in ruta and not os.path.isabs(ruta) and carpeta:
        ruta = os.path.normpath(os.path.join(carpeta, ruta))
    return ruta


def _programa_de_orden(orden, carpeta=""):
    """(programa, tal como está escrito) de una orden de shell, o ('', '')."""
    for parte in re.split(r"&&|\|\||[;|&\n]", orden):
        try:
            palabras = shlex.split(parte)
        except ValueError:
            return "", ""
        while palabras and (palabras[0] in ("exec", "env", "nohup") or RE_VARIABLE.match(palabras[0])):
            palabras.pop(0)
        if not palabras or palabras[0] in ORDENES_PREVIAS:
            continue
        if palabras[0] == "cd":
            if len(palabras) > 1:
                carpeta = _expandir(palabras[1], carpeta)
            continue
        programa = _expandir(palabras[0], carpeta)
        if "$" in programa or "`" in programa or programa.startswith(("-", "(", "{")):
            return "", ""
        return programa, palabras[0]
    return "", ""


@dataclass
class _Orden:
    programa: str          # lo que se abre de verdad
    interprete: str = ""   # python3, bash, gjs... si programa es un script que abre otro
    posicion: int = -1     # argumento detrás del que van las opciones; -1 si no se sabe
    escrito: str = ""      # con «sh -c», el programa tal como está en el texto


def _analizar(exec_linea, carpeta=""):
    trozos = trozos_exec(exec_linea)
    programa, i = ejecutable_de(exec_linea)
    if not programa:
        return _Orden("")
    base = os.path.basename(programa)
    if not RE_INTERPRETE.match(base):
        return _Orden(programa, posicion=i)
    j = i + 1
    while j < len(trozos) and trozos[j][0].startswith("-"):
        opcion = trozos[j][0]
        if RE_SHELL.match(base) and re.match(r"^-[a-z]*c$", opcion):
            if j + 1 >= len(trozos):
                return _Orden(programa)
            destino, escrito = _programa_de_orden(trozos[j + 1][0], carpeta)
            if not destino:
                return _Orden(programa)
            return _Orden(destino, posicion=j + 1, escrito=escrito)
        if RE_PYTHON.match(base):
            if opcion in ("-m", "-c"):
                return _Orden(programa)
            if opcion in ("-W", "-X"):
                j += 1
        j += 1
    if j >= len(trozos) or trozos[j][0].startswith("%"):
        return _Orden(programa, posicion=i)
    guion = _expandir(trozos[j][0], carpeta)
    if not os.path.isabs(guion):
        if not carpeta:
            return _Orden(programa, posicion=j)
        guion = os.path.normpath(os.path.join(carpeta, guion))
    return _Orden(guion, interprete=base, posicion=j)


def programa_efectivo(exec_linea, carpeta=""):
    """(programa o script que se abre de verdad, intérprete con el que se abre o '') (v1.0).

    carpeta: la clave Path= del lanzador, para los scripts con ruta relativa.
    """
    orden = _analizar(exec_linea, carpeta)
    return orden.programa, orden.interprete


# ---------------------------------------------------------------------------
# Generar la nueva línea Exec
# ---------------------------------------------------------------------------

# Permisos de Flatpak para el modo X11 (v0.8). El orden importa: --nosocket=fallback-x11
# quita también x11, y --socket=x11 lo vuelve a poner.
PERMISO_X11 = ("--nosocket=fallback-x11", "--socket=x11")

PATRONES_ESCALA = (
    re.compile(r"^(QT_SCALE_FACTOR|GDK_SCALE|GDK_DPI_SCALE)="),
    re.compile(r"^--env=(QT_SCALE_FACTOR|GDK_SCALE|GDK_DPI_SCALE)="),
    re.compile(r"^--force-device-scale-factor="),
    # v0.6: Java (Swing/AWT). Solo admite escalas enteras (probado con Autofirma).
    re.compile(r"^(--env=)?JAVA_TOOL_OPTIONS=-Dsun\.java2d\.uiScale="),
)

# v0.9: XTerm no lee ninguna variable de escala; se le da la letra más grande. Con
# tamaño 7 la ventana mide lo mismo que sin opciones (484×316 puntos, probado con
# XTerm en el contenedor de Claude, 28-12-2026).
LETRA_XTERM = 7
RE_XTERM = re.compile(r" -fa Monospace -fs [0-9.]+(?=[ \"';&|]|$)")
# v1.0: la opción de Electron dentro de un «sh -c "…"».
RE_ELECTRON_DENTRO = re.compile(r" --force-device-scale-factor=[0-9.]+(?=[ \"';&|]|$)")


def quitar_escala(exec_linea):
    """Quita ajustes de escala anteriores (de Resizer o hechos a mano)."""
    exec_linea = RE_ELECTRON_DENTRO.sub("", RE_XTERM.sub("", exec_linea)).strip()
    trozos = trozos_exec(exec_linea)
    con_escala = any(any(p.match(t[0]) for p in PATRONES_ESCALA) for t in trozos)
    con_x11 = con_escala and any(t[0] == "--env=GDK_BACKEND=x11,wayland" for t in trozos)
    for texto, inicio, fin in reversed(trozos):
        # v0.6: GDK_BACKEND=x11 solo se quita si va junto a una escala (lo pone Resizer).
        # v0.8: ahora es GDK_BACKEND=x11,wayland, con PERMISO_X11 en las apps Flatpak.
        if any(p.match(texto) for p in PATRONES_ESCALA) \
                or (con_escala and re.match(r"^(--env=)?GDK_BACKEND=x11(,wayland)?$", texto)) \
                or (con_x11 and texto in PERMISO_X11):
            exec_linea = exec_linea[:inicio] + exec_linea[fin:]
    exec_linea = re.sub(r" {2,}", " ", exec_linea).strip()
    # Un 'env' que se ha quedado sin variables sobra.
    trozos = trozos_exec(exec_linea)
    if len(trozos) >= 2 and os.path.basename(trozos[0][0]) == "env" \
            and not RE_VARIABLE.match(trozos[1][0]) and not trozos[1][0].startswith("-"):
        exec_linea = exec_linea[trozos[1][1]:]
    return exec_linea


def escala_actual(exec_linea):
    """Ajuste de escala que ya tiene la línea, o '' si no tiene."""
    for texto, _i, _f in trozos_exec(exec_linea):
        if any(p.match(texto) for p in PATRONES_ESCALA):
            return texto
    dentro = RE_XTERM.search(exec_linea) or RE_ELECTRON_DENTRO.search(exec_linea)
    return dentro.group(0).strip() if dentro else ""


def metodo_puesto(exec_linea):
    """Método con el que está puesta la escala de la línea, o '' si no tiene (v1.0)."""
    ajuste = escala_actual(exec_linea)
    for marca, metodo in (("QT_SCALE", "qt"), ("GDK_", "gtk"), ("--force-device", "electron"),
                          ("JAVA_TOOL", "java"), ("-fa ", "xterm")):
        if marca in ajuste:
            return metodo
    return ""


def _insertar(exec_linea, posicion, texto):
    return exec_linea[:posicion] + texto + " " + exec_linea[posicion:]


def anadir_variable(exec_linea, variable, valor):
    """Añade VAR=valor: con --env= si es Flatpak, con 'env' si no."""
    trozos = trozos_exec(exec_linea)
    flatpak = es_flatpak_run(trozos)
    if flatpak:
        _run, i_id = flatpak
        return _insertar(exec_linea, trozos[i_id][1], f"--env={variable}={valor}")
    if trozos and os.path.basename(trozos[0][0]) == "env":
        i = _tras_opciones_env(trozos)   # v1.0: «env -u OTRA VAR=valor programa»
        return _insertar(exec_linea, trozos[i][1] if i < len(trozos) else len(exec_linea),
                         f"{variable}={valor}")
    return f"env {variable}={valor} {exec_linea}"


def anadir_opcion(exec_linea, opcion):
    """Añade una opción justo detrás del programa (o del id, si es Flatpak).

    v1.0: si la línea abre un script con su intérprete, detrás del script; con
    «sh -c», dentro de las comillas. Devuelve '' si no se sabe dónde ponerla.
    """
    trozos = trozos_exec(exec_linea)
    flatpak = es_flatpak_run(trozos)
    if flatpak:
        _run, i_id = flatpak
        fin = trozos[i_id][2]
    else:
        orden = _analizar(exec_linea)
        if orden.posicion < 0:
            return ""
        _texto, inicio, fin = trozos[orden.posicion]
        if orden.escrito:
            sitio = re.search(r"(?<![\w./-])" + re.escape(orden.escrito) + r"(?![\w./-])",
                              exec_linea[inicio:fin])
            if not sitio:
                return ""
            fin = inicio + sitio.end()
            # Si el programa va entre comillas dentro del texto, la opción va detrás de ellas.
            fin += len(re.match(r"(\\+\"|')?", exec_linea[fin:]).group(0))
    return exec_linea[:fin] + " " + opcion + exec_linea[fin:]


def anadir_modo_x11(exec_linea):
    """Abre la app GTK en modo X11, el único en el que GTK lee GDK_SCALE (v0.8).

    Si no hay X11, «x11,wayland» deja que se abra en Wayland, sin la escala.
    En Flatpak hace falta además el permiso para usar X11. Muchas apps solo lo
    piden cuando no hay Wayland (fallback-x11), y eso manda sobre --socket=x11:
    hay que quitarlo antes (probado con Extension Manager en el PC del usuario).
    """
    if "GDK_BACKEND=" in exec_linea:
        return exec_linea
    exec_linea = anadir_variable(exec_linea, "GDK_BACKEND", "x11,wayland")
    trozos = trozos_exec(exec_linea)
    flatpak = es_flatpak_run(trozos)
    if flatpak:
        exec_linea = _insertar(exec_linea, trozos[flatpak[1]][1], " ".join(PERMISO_X11))
    return exec_linea


def sin_modo_x11(exec_linea):
    """True si la línea agranda con GDK_SCALE pero sin el modo X11.

    Así las dejaba Resizer hasta la v0.6, y en Wayland la escala no se aplica.
    """
    return bool(re.search(r"\bGDK_SCALE=(?!1(\s|$))", exec_linea)) and "GDK_BACKEND=" not in exec_linea


def formato_escala(escala):
    """1.3 -> '1.3', 2.0 -> '2'."""
    return ("%.2f" % escala).rstrip("0").rstrip(".")


@dataclass
class Propuesta:
    lanzador: Lanzador
    metodo: str            # qt, electron, gtk, java (v0.6) o xterm (v0.9)
    escala: float
    exec_antes: str
    exec_despues: str      # '' si no se puede aplicar
    texto: str             # contenido completo de la copia ('' si no se puede)
    ruta_destino: str
    avisos: list


def poner_escala(exec_linea, escala, metodo):
    """La línea Exec con la escala, sin acumular ajustes anteriores. '' si no hay método."""
    limpia = quitar_escala(exec_linea)
    valor = formato_escala(escala)
    if metodo == "qt":
        return anadir_variable(limpia, "QT_SCALE_FACTOR", valor)
    if metodo == "electron":
        return anadir_opcion(limpia, f"--force-device-scale-factor={valor}")
    if metodo == "gtk":
        if escala == int(escala):
            nueva = anadir_variable(limpia, "GDK_SCALE", valor)
            # GTK no hace caso a GDK_SCALE en Wayland, solo en X11 (probado en el PC
            # del usuario: Proton VPN en la v0.6; Relojes, GTK 4, y Brasero, GTK 3,
            # en la v0.8). A escala 1 no hace falta cambiar de modo.
            return anadir_modo_x11(nueva) if escala > 1 else nueva
        return anadir_variable(limpia, "GDK_DPI_SCALE", valor)
    if metodo == "java":
        return anadir_variable(limpia, "JAVA_TOOL_OPTIONS", f"-Dsun.java2d.uiScale={valor}")
    if metodo == "xterm":
        return anadir_opcion(limpia, f"-fa Monospace -fs {formato_escala(LETRA_XTERM * escala)}")
    return ""


def generar_copia(lanzador, escala, metodo, version_gtk=""):
    """Prepara la copia del lanzador con la escala. No escribe nada.

    version_gtk ("3", "4" o '') solo cuenta con el método gtk y escala con
    decimales: GTK 3 usa GDK_DPI_SCALE (solo agranda el texto); GTK 4 no tiene
    forma de hacerlo por app.
    """
    avisos = []
    # Se parte del original si existe, para no acumular ajustes.
    base = lanzador.original if (lanzador.origen == "usuario" and lanzador.original) else lanzador
    valor = formato_escala(escala)

    def nueva_exec(linea):
        return poner_escala(linea, escala, metodo)

    if metodo == "gtk" and escala != int(escala) and version_gtk == "4":
        avisos.append(_("GTK 4 no admite escalas con decimales por app: solo 1 o 2 (GDK_SCALE). "
                        "No se puede aplicar {escala}. Para estas apps queda el ajuste de tamaño "
                        "del texto de GNOME, que afecta a todas.").format(
            escala=valor.replace(".", C_("separador decimal", ","))))
        exec_despues = ""
    elif metodo == "gtk" and escala != int(escala) and version_gtk == "x11":
        avisos.append(_("Esta app solo cambia de tamaño en modo X11 y con escalas enteras: 1 o 2. "
                        "No se puede aplicar {escala}.").format(
            escala=valor.replace(".", C_("separador decimal", ","))))
        exec_despues = ""
    elif metodo == "java" and escala != int(escala):
        avisos.append(_("Las apps de Java solo admiten escalas enteras: 1 o 2. "
                        "No se puede aplicar {escala}.").format(
            escala=valor.replace(".", C_("separador decimal", ","))))
        exec_despues = ""
    elif metodo == "gtk" and escala != int(escala) and version_gtk in ("", "2"):
        avisos.append(_("Versión de GTK desconocida. Se usaría GDK_DPI_SCALE, que solo agranda el "
                        "texto y no funciona en GTK 4."))
        exec_despues = nueva_exec(base.exec)
    elif metodo not in ("qt", "electron", "gtk", "java", "xterm"):
        if base.terminal:
            avisos.append(_("Se abre dentro de una terminal: su tamaño depende de la terminal."))
        else:
            avisos.append(_("Sin método automático para este tipo de app: elige el método a mano."))
        exec_despues = ""
    else:
        exec_despues = nueva_exec(base.exec)
        if not exec_despues:
            avisos.append(_("No sé en qué sitio de esta línea Exec poner la opción de escala. "
                            "Prueba con otro método."))

    if metodo == "gtk" and escala != int(escala) and version_gtk == "3":
        avisos.append(_("GTK 3 con decimales: GDK_DPI_SCALE solo agranda el texto, no los iconos "
                        "ni los márgenes."))
    if metodo == "xterm":
        avisos.append(_("En XTerm crecen la letra y la ventana, no los menús."))
    if metodo == "gtk" and escala > 1 and escala == int(escala) and exec_despues:
        avisos.append(_("La app se abrirá en modo X11 (GDK_BACKEND=x11), porque en Wayland no "
                        "hace caso a la escala."))
    if base.dbus and exec_despues:
        avisos.append(_("GNOME puede abrir esta app sin leer la línea Exec (DBusActivatable=true). "
                        "En la copia se desactiva para que la escala se aplique."))
    if base.origen == "snap" and metodo == "gtk":
        avisos.append(_("App snap con GTK: no está comprobado que la variable llegue a la app "
                        "(con Qt sí: probado con VLC)."))

    texto = ""
    if exec_despues:
        nuevas, grupo, marcada = [], None, False
        marcas = [f"{CLAVE_RESIZER}={valor}"]
        if base.origen in ("sistema", "flatpak", "snap"):
            marcas.append(f"{CLAVE_ORIGINAL}={anfitrion.mostrar(base.ruta)}")
        for linea in base.lineas:
            limpia = linea.strip()
            if limpia.startswith("[") and limpia.endswith("]"):
                if grupo == "Desktop Entry" and not marcada:
                    # Se pone tras la última línea con texto del grupo.
                    pos = len(nuevas)
                    while pos > 0 and not nuevas[pos - 1].strip():
                        pos -= 1
                    nuevas[pos:pos] = marcas
                    marcada = True
                grupo = limpia[1:-1]
                nuevas.append(linea)
                continue
            if _valor_linea(limpia, CLAVE_RESIZER) is not None \
                    or _valor_linea(limpia, CLAVE_ORIGINAL) is not None:
                continue
            # v0.8: con DBusActivatable=true el escritorio puede abrir la app por D-Bus,
            # sin la línea Exec, y la escala se perdería.
            if grupo == "Desktop Entry" and re.match(r"DBusActivatable\s*=\s*true$", limpia, re.I):
                nuevas.append("DBusActivatable=false")
                continue
            orden = _valor_linea(limpia, "Exec")
            if orden is not None and grupo is not None:
                nuevas.append("Exec=" + (nueva_exec(orden) or orden))
                continue
            nuevas.append(linea)
        if grupo == "Desktop Entry" and not marcada:
            nuevas += marcas
        texto = "\n".join(nuevas) + "\n"

    return Propuesta(
        lanzador=lanzador,
        metodo=metodo,
        escala=escala,
        exec_antes=lanzador.exec,
        exec_despues=exec_despues,
        texto=texto,
        ruta_destino=os.path.join(CARPETA_USUARIO, lanzador.id),
        avisos=avisos,
    )


def _valor_linea(linea, clave):
    """Valor si la línea es «clave=valor», o None. Admite espacios junto al «=» (v1.0)."""
    nombre, igual, valor = linea.partition("=")
    return valor.strip() if igual and nombre.strip() == clave else None


def _valor_clave(lineas, clave):
    for linea in lineas:
        valor = _valor_linea(linea, clave)
        if valor is not None:
            return valor
    return ""


def _con_respaldo(texto, respaldo):
    """Pone (o cambia) la línea X-Resizer-Respaldo junto a X-Resizer-Escala."""
    lineas = [l for l in texto.split("\n") if not l.strip().startswith(CLAVE_RESPALDO + "=")]
    for i, linea in enumerate(lineas):
        if linea.strip().startswith(CLAVE_RESIZER + "="):
            lineas.insert(i + 1, f"{CLAVE_RESPALDO}={respaldo}")
            break
    return "\n".join(lineas)


def reunir_respaldos(antigua=None, comun=None):
    """Copia a la carpeta común las copias de seguridad de la carpeta antigua del Flatpak (v0.8).

    No borra ni sustituye nada. Devuelve cuántas ha copiado. Las que no se puedan
    copiar se dejan donde están: «Quitar ajuste» también las busca allí.
    """
    import shutil

    antigua = antigua or CARPETA_RESPALDOS_FLATPAK
    comun = comun or CARPETA_RESPALDOS
    copiadas = 0
    try:
        nombres = sorted(os.listdir(antigua))
    except OSError:
        return 0
    for nombre in nombres:
        origen, destino = os.path.join(antigua, nombre), os.path.join(comun, nombre)
        if os.path.lexists(destino) or (os.path.isdir(origen) and not os.path.islink(origen)):
            continue
        temporal = destino + ".resizer-tmp"
        try:
            os.makedirs(comun, exist_ok=True)
            if os.path.lexists(temporal):
                os.remove(temporal)  # resto de una copia a medias, hecha por Resizer
            shutil.copy2(origen, temporal, follow_symlinks=False)
            os.replace(temporal, destino)
            copiadas += 1
        except OSError:
            continue
    return copiadas


def buscar_respaldo(ruta):
    """Ruta donde está ahora una copia de seguridad, o '' si no aparece (v0.8).

    La marca X-Resizer-Respaldo lleva la ruta de cuando se hizo. Si ya no está
    ahí, se busca por su nombre en la carpeta común y en la antigua del Flatpak.
    """
    nombre = os.path.basename(ruta)
    for candidata in (ruta, os.path.join(CARPETA_RESPALDOS, nombre),
                      os.path.join(CARPETA_RESPALDOS_FLATPAK, nombre)):
        if os.path.lexists(candidata):
            return candidata
    return ""


def guardar_copia(propuesta, carpeta_respaldos=None, prefijo_respaldo=""):
    """Escribe la copia en ~/.local/share/applications. Solo la usará la ventana.

    v0.2.4: si en el destino hay un lanzador que no hizo Resizer, antes se guarda
    una copia exacta en carpeta_respaldos, y la copia nueva lleva su ruta en
    X-Resizer-Respaldo para que «Quitar ajuste» pueda dejarlo como estaba. Si el
    destino ya es una copia de Resizer con respaldo, la marca se conserva.
    Cambia propuesta.texto si añade la marca.

    v0.4: prefijo_respaldo distingue las copias de seguridad del inicio
    automático ("inicio-") de las de los lanzadores del menú.
    """
    import shutil
    import time

    if not propuesta.texto:
        raise ValueError(_("No hay nada que guardar para este lanzador."))
    carpeta_respaldos = carpeta_respaldos or CARPETA_RESPALDOS
    destino = propuesta.ruta_destino
    respaldo = ""
    if os.path.lexists(destino):
        with open(destino, encoding="utf-8", errors="replace") as f:
            actuales = f.read().splitlines()
        if _valor_clave(actuales, CLAVE_RESIZER):
            respaldo = _valor_clave(actuales, CLAVE_RESPALDO)
        else:
            os.makedirs(carpeta_respaldos, exist_ok=True)
            nombre = f"{prefijo_respaldo}{os.path.basename(destino)}.respaldo-{time.strftime('%Y%m%d-%H%M%S')}"
            respaldo = os.path.join(carpeta_respaldos, nombre)
            n = 2
            while os.path.lexists(respaldo):
                respaldo = os.path.join(carpeta_respaldos, f"{nombre}-{n}")
                n += 1
            if os.path.islink(destino):
                # v0.5: si es un enlace, se guarda el enlace, no el archivo al que apunta.
                os.symlink(os.readlink(destino), respaldo)
                igual = os.readlink(respaldo) == os.readlink(destino)
            else:
                shutil.copy2(destino, respaldo)
                with open(destino, "rb") as a, open(respaldo, "rb") as b:
                    igual = a.read() == b.read()
            if not igual:
                raise OSError(_("la copia de seguridad no coincide con el original; no se guarda nada"))
    if respaldo:
        propuesta.texto = _con_respaldo(propuesta.texto, respaldo)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    temporal = propuesta.ruta_destino + ".resizer-tmp"
    with open(temporal, "w", encoding="utf-8") as f:
        f.write(propuesta.texto)
    os.replace(temporal, propuesta.ruta_destino)
    return propuesta.ruta_destino


# ---------------------------------------------------------------------------
# Copias que se han quedado atrás (v1.0, 01-01-2027)
# ---------------------------------------------------------------------------
# La copia de Resizer tapa al lanzador original. Si la app se desinstala, la copia
# sigue en el menú y no abre nada; si una actualización cambia el original, la
# copia sigue con la orden antigua.

def _se_ve_desde_aqui(ruta):
    """False si dentro de Flatpak esa ruta no se ve: que no aparezca no dice nada."""
    if not anfitrion.EN_FLATPAK:
        return True
    visibles = (os.path.expanduser("~"), "/var/home", "/var/lib/flatpak", "/var/lib/snapd/desktop",
                "/run/media")
    if any(ruta == v or ruta.startswith(v + "/") for v in visibles):
        return True
    return ruta.split("/")[1] not in ("app", "boot", "dev", "efi", "proc", "root", "run", "sys",
                                      "tmp", "var")


def _falta_ruta(ruta):
    return _se_ve_desde_aqui(ruta) and not os.path.lexists(anfitrion.local(ruta))


def _falta_programa(lanzador):
    """True si el programa del lanzador no está en el equipo. En caso de duda, False."""
    trozos = trozos_exec(lanzador.exec)
    flatpak = es_flatpak_run(trozos)
    if flatpak:
        return not any(os.path.lexists(os.path.join(base, trozos[flatpak[1]][0])) for base in (
            os.path.expanduser("~/.local/share/flatpak/app"), "/var/lib/flatpak/app"))
    programa, _interprete = programa_efectivo(lanzador.exec, _valor_clave(lanzador.lineas, "Path"))
    if not programa:
        return False
    if os.path.isabs(programa):
        return _falta_ruta(programa)
    return "/" not in programa and not anfitrion.which(programa)


def _orden_base(exec_linea):
    """La orden sin nada de lo que pone Resizer, para comparar la copia con el original."""
    textos = [t[0] for t in trozos_exec(quitar_escala(exec_linea))]
    textos = [t for t in textos if t not in PERMISO_X11
              and not re.match(r"^(--env=)?GDK_BACKEND=x11(,wayland)?$", t)]
    if len(textos) > 1 and os.path.basename(textos[0]) == "env" \
            and not RE_VARIABLE.match(textos[1]) and not textos[1].startswith("-"):
        textos.pop(0)
    return textos


def _ordenes(lineas):
    return [_orden_base(v) for v in (_valor_linea(l, "Exec") for l in lineas) if v is not None]


def estado_copia(lanzador):
    """Si una copia de Resizer se ha quedado atrás: 'falta', 'cambiada' o ''.

    'falta': la app ya no está (desinstalada, movida o en un disco sin conectar).
    'cambiada': la orden o el icono ya no coinciden con los del original.
    """
    if lanzador.origen != "usuario" or not lanzador.escala_resizer:
        return ""
    original = lanzador.original
    if original is None:
        if _valor_clave(lanzador.lineas, CLAVE_RESPALDO):
            return ""   # el lanzador era del usuario: «Quitar ajuste» se lo devuelve
        ruta = _valor_clave(lanzador.lineas, CLAVE_ORIGINAL)
        return "falta" if (ruta and _falta_ruta(ruta)) or _falta_programa(lanzador) else ""
    if _ordenes(lanzador.lineas) != _ordenes(original.lineas) or lanzador.icono != original.icono:
        return "cambiada"
    propio = servicio_propio(lanzador)
    servicio = _servicio_original(lanzador) if propio else None
    if servicio and _ordenes(_leer_servicio(propio) or []) != _ordenes(servicio):
        return "cambiada"
    return ""


# ---------------------------------------------------------------------------
# Quitar el ajuste (v0.1.3, 11-12-2026)
# ---------------------------------------------------------------------------

@dataclass
class Quitar:
    lanzador: Lanzador
    accion: str        # "papelera": mandar la copia a la papelera (lo hace la ventana)
                       # "reescribir": no hay lanzador detrás; se reescribe sin escala
    ruta: str          # la copia de usuario
    texto: str         # contenido nuevo si accion == "reescribir"; si no, ''
    explicacion: str   # frase en español para el diálogo de confirmación
    respaldo: str = "" # v0.2.4: accion "restaurar": copia de seguridad que vuelve a su sitio


def preparar_quitar(lanzador):
    """Dice cómo quitar el ajuste de una copia hecha por Resizer. No escribe nada.

    Solo vale para copias de usuario con la marca X-Resizer-Escala; con
    cualquier otro lanzador lanza ValueError.
    """
    if lanzador.origen != "usuario" or not lanzador.escala_resizer:
        raise ValueError(_("Solo se puede quitar el ajuste de copias hechas por Resizer."))
    respaldo = _valor_clave(lanzador.lineas, CLAVE_RESPALDO)
    if respaldo:
        encontrado = buscar_respaldo(respaldo)
        if not encontrado:
            raise ValueError(_("No encuentro la copia de seguridad {ruta}: no se quita nada para no "
                               "perder el lanzador.").format(ruta=anfitrion.mostrar(respaldo)))
        respaldo = encontrado
        return Quitar(
            lanzador=lanzador, accion="restaurar", ruta=lanzador.ruta, texto="",
            respaldo=respaldo,
            explicacion=_("La copia de Resizer {ruta} irá a la papelera y en su sitio volverá el "
                          "lanzador que había antes, tal como estaba (desde la copia de seguridad "
                          "{respaldo}, que se conserva).").format(
                ruta=anfitrion.mostrar(lanzador.ruta), respaldo=anfitrion.mostrar(respaldo)),
        )
    creado = any(linea.strip() == f"{CLAVE_CREADO}=true" for linea in lanzador.lineas)
    if creado and not lanzador.original:
        return Quitar(
            lanzador=lanzador, accion="papelera", ruta=lanzador.ruta, texto="",
            explicacion=_("Este lanzador lo creó Resizer: {ruta} irá a la papelera y la app dejará "
                          "de salir en el menú. El programa no se toca.").format(
                ruta=anfitrion.mostrar(lanzador.ruta)),
        )
    if lanzador.original:
        return Quitar(
            lanzador=lanzador, accion="papelera", ruta=lanzador.ruta, texto="",
            explicacion=_("La copia {ruta} irá a la papelera. Volverá a mandar el lanzador "
                          "original ({original}), tal como esté.").format(
                ruta=anfitrion.mostrar(lanzador.ruta),
                original=anfitrion.mostrar(lanzador.original.ruta)),
        )
    if estado_copia(lanzador) == "falta":
        return Quitar(
            lanzador=lanzador, accion="papelera", ruta=lanzador.ruta, texto="",
            explicacion=_("No encuentro la app, así que su lanzador ya no abre nada: la copia {ruta} "
                          "irá a la papelera y dejará de salir en el menú.").format(
                ruta=anfitrion.mostrar(lanzador.ruta)),
        )
    nuevas = []
    for linea in lanzador.lineas:
        limpia = linea.strip()
        if any(_valor_linea(limpia, c) is not None
               for c in (CLAVE_RESIZER, CLAVE_RESPALDO, CLAVE_ORIGINAL)):
            continue
        orden = _valor_linea(limpia, "Exec")
        if orden is not None:
            nuevas.append("Exec=" + quitar_escala(orden))
            continue
        nuevas.append(linea)
    return Quitar(
        lanzador=lanzador, accion="reescribir", ruta=lanzador.ruta,
        texto="\n".join(nuevas) + "\n",
        explicacion=_("{ruta} es el único lanzador de esta app: si se quitara, la app "
                      "desaparecería del menú. Se reescribe sin la escala y sin la marca de "
                      "Resizer.").format(ruta=anfitrion.mostrar(lanzador.ruta)),
    )


def restaurar_respaldo(quitar):
    """Pone la copia de seguridad en su sitio (accion == 'restaurar'). La copia se conserva.

    La ventana manda antes la copia de Resizer a la papelera.
    """
    import shutil
    if quitar.accion != "restaurar" or not quitar.respaldo:
        raise ValueError(_("Este lanzador no tiene copia de seguridad."))
    temporal = quitar.ruta + ".resizer-tmp"
    shutil.copy2(quitar.respaldo, temporal, follow_symlinks=False)  # v0.5: enlaces tal cual
    os.replace(temporal, quitar.ruta)
    return quitar.ruta


def reescribir_sin_escala(quitar):
    """Escribe el lanzador sin la escala (solo para accion == 'reescribir')."""
    if quitar.accion != "reescribir" or not quitar.texto:
        raise ValueError(_("Este lanzador no se reescribe: su copia va a la papelera."))
    temporal = quitar.ruta + ".resizer-tmp"
    with open(temporal, "w", encoding="utf-8") as f:
        f.write(quitar.texto)
    os.replace(temporal, quitar.ruta)
    return quitar.ruta


# ---------------------------------------------------------------------------
# Añadir a mano (v0.1.4, 11-12-2026)
# ---------------------------------------------------------------------------

def lanzador_desde_archivo(ruta):
    """Lee un .desktop elegido a mano (puede estar fuera de las carpetas de lanzadores).

    El origen queda como "externo"; la copia irá a ~/.local/share/applications con
    el mismo nombre de archivo. Lanza ValueError si no es un lanzador de aplicación.
    """
    ruta = os.path.realpath(ruta)
    lanzador = leer_lanzador(ruta, os.path.basename(ruta), "externo")
    if lanzador is None or not lanzador.exec:
        raise ValueError(_("Ese archivo no es un lanzador de aplicación (.desktop con Exec=)."))
    if os.path.dirname(ruta) == os.path.realpath(CARPETA_USUARIO):
        lanzador.origen = "usuario"
    return lanzador


def _comillas_exec(texto):
    """Pone un argumento entre comillas según la especificación de los .desktop."""
    texto = texto.replace("%", "%%")
    if not re.search(r'[\s"\'\\><~|&;$*?#()`]', texto):
        return texto
    for caracter in ("\\", '"', "`", "$"):
        texto = texto.replace(caracter, "\\" + caracter)
    return f'"{texto}"'


def id_para_programa(ruta):
    """Nombre del lanzador nuevo: resizer-<nombre del archivo>.desktop."""
    base = os.path.basename(ruta)
    if base.lower().endswith(".appimage"):
        base = base[:-9]
    limpio = re.sub(r"[^A-Za-z0-9._-]+", "-", base).strip("-.") or "programa"
    return f"resizer-{limpio}.desktop"


def lanzador_para_programa(ruta, nombre, icono=""):
    """Crea en memoria un lanzador nuevo para un programa o AppImage. No escribe nada.

    icono: ruta de un icono (v0.2.3, sacado de la AppImage); si no, uno genérico.

    Lanza ValueError si el archivo no se puede ejecutar.
    """
    ruta = os.path.realpath(ruta)
    if not os.path.isfile(ruta):
        raise ValueError(_("No encuentro ese archivo."))
    if not os.access(ruta, os.X_OK):
        raise ValueError(_("Ese archivo no tiene permiso de ejecución. Si es una AppImage, "
                           "dale permiso en sus Propiedades («Ejecutar como un programa») "
                           "y vuelve a añadirla."))
    nombre = (nombre or "").strip() or os.path.basename(ruta)
    exec_linea = _comillas_exec(ruta)
    icono = icono or "application-x-executable"
    lineas = [
        "[Desktop Entry]",
        "Type=Application",
        f"Name={nombre}",
        f"Exec={exec_linea}",
        f"Icon={icono}",
        "Terminal=false",
        "Comment=" + _("Lanzador creado por Resizer"),
        f"{CLAVE_CREADO}=true",
    ]
    id_escritorio = id_para_programa(ruta)
    return Lanzador(
        id=id_escritorio, ruta=ruta, origen="nuevo", nombre=nombre, exec=exec_linea,
        icono=icono, lineas=lineas,
    )


# ---------------------------------------------------------------------------
# Papelera propia para Flatpak (v0.2.1, 11-12-2026)
# ---------------------------------------------------------------------------

def enviar_a_papelera(ruta, carpeta_papelera):
    """Mueve un archivo a la papelera del usuario sin usar GIO.

    Dentro de Flatpak, la papelera de GIO pasa por un portal que no encontró la
    copia (probado en el PC del usuario, 11-12-2026). Aquí se sigue el formato de
    papelera de freedesktop.org (de memoria, no verificado en la especificación):
    el archivo va a Trash/files/ y su ficha a Trash/info/<nombre>.trashinfo con la
    ruta original y la fecha, para que Archivos (Nautilus) pueda restaurarlo.
    """
    import datetime
    import shutil
    from urllib.parse import quote

    archivos = os.path.join(carpeta_papelera, "files")
    fichas = os.path.join(carpeta_papelera, "info")
    os.makedirs(archivos, exist_ok=True)
    os.makedirs(fichas, exist_ok=True)
    base = os.path.basename(ruta)
    nombre, extension = os.path.splitext(base)
    for n in range(1, 1000):
        candidato = base if n == 1 else f"{nombre}.{n}{extension}"
        ficha = os.path.join(fichas, candidato + ".trashinfo")
        try:
            # O_EXCL: si ya existe la ficha, se prueba otro nombre.
            descriptor = os.open(ficha, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            continue
        if os.path.exists(os.path.join(archivos, candidato)):
            os.close(descriptor)
            os.remove(ficha)
            continue
        with os.fdopen(descriptor, "w", encoding="utf-8") as f:
            fecha = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
            f.write("[Trash Info]\n"
                    f"Path={quote(anfitrion.mostrar(ruta))}\n"
                    f"DeletionDate={fecha}\n")
        destino = os.path.join(archivos, candidato)
        try:
            shutil.move(ruta, destino)  # copia y borra si son montajes distintos
        except OSError:
            os.remove(ficha)
            raise
        return destino
    raise OSError(_("No hay un nombre libre en la papelera."))


# ---------------------------------------------------------------------------
# «Añadir» sin duplicados y con el icono de la AppImage (v0.2.3, 11-12-2026)
# ---------------------------------------------------------------------------

def _creado_por_resizer(lanzador):
    return any(linea.strip() == f"{CLAVE_CREADO}=true" for linea in lanzador.lineas)


def lanzador_de_programa(ruta, lanzadores):
    """Lanzador que ya abre ese programa, o None.

    Compara el programa de la línea Exec (y el del original, si hay copia) con la
    ruta elegida, siguiendo enlaces. Prefiere uno que no haya creado Resizer.
    """
    objetivo = anfitrion.real(ruta)
    encontrados = []
    for lanzador in lanzadores:
        for candidato in (lanzador, lanzador.original):
            if candidato is None:
                continue
            programa, _int = programa_efectivo(candidato.exec, _valor_clave(candidato.lineas, "Path"))
            if not programa:
                continue
            if not os.path.isabs(programa):
                programa = anfitrion.which(programa)
                if not programa:
                    continue
            reales = {anfitrion.real(programa)}
            reales.update(anfitrion.real(d) for d in destinos_de_script(programa))
            if objetivo in reales:
                encontrados.append(lanzador)
                break
    encontrados.sort(key=_creado_por_resizer)
    return encontrados[0] if encontrados else None


RE_ASIGNACION = re.compile(r"""^\s*(?:export\s+)?([A-Za-z_]\w*)=(?:'([^']*)'|"([^"$`]*)"|([^\s'"$`;]+))\s*$""",
                           re.MULTILINE)
RE_ORDEN_VARIABLE = re.compile(r"""^\s*"?\$\{?([A-Za-z_]\w*)\}?"?(?=[\s;]|$)""", re.MULTILINE)
RE_EXEC_SCRIPT = re.compile(r"""^\s*exec\s+(?:-\S+\s+)*(?:"([^"]+)"|'([^']+)'|([^\s"';]+))""", re.MULTILINE)


def destinos_de_script(ruta):
    """Programas a los que un script corto pasa el control con 'exec' (v0.2.4).

    Sustituye variables que el script fija con una ruta fija, como
    APP='/home/…/pCloud.AppImage' … exec "$APP" "$@". Si no es un script,
    devuelve []. Solo lee los primeros 64 kB.
    """
    try:
        with open(anfitrion.local(ruta), "rb") as f:
            inicio = f.read(65536)
    except OSError:
        return []
    if not inicio.startswith(b"#!"):
        return []
    texto = inicio.decode("utf-8", "replace")
    variables = {}
    for m in RE_ASIGNACION.finditer(texto):
        variables.setdefault(m.group(1), next(g for g in m.group(2, 3, 4) if g is not None))

    def sustituir(m):
        return variables.get(m.group(1) or m.group(2), m.group(0))

    destinos = []
    # v0.6: también «"$VAR" …» como orden, sin exec (remmina-file-wrapper).
    candidatos = [next(g for g in m.groups() if g is not None) for m in RE_EXEC_SCRIPT.finditer(texto)]
    candidatos += ["$" + m.group(1) for m in RE_ORDEN_VARIABLE.finditer(texto)
                   if m.group(1) in variables]
    for destino in candidatos:
        destino = re.sub(r"\$\{(\w+)\}|\$(\w+)", sustituir, destino)
        if "$" in destino or not os.path.isabs(destino):
            continue
        if os.path.isfile(anfitrion.local(destino)) and destino not in destinos:
            destinos.append(destino)
    return destinos


def es_appimage(ruta):
    """AppImage de tipo 2: ELF con la marca «AI» 2 en el byte 8."""
    try:
        with open(ruta, "rb") as f:
            cabecera = f.read(11)
    except OSError:
        return False
    return cabecera[:4] == b"\x7fELF" and cabecera[8:11] == b"AI\x02"


def icono_de_appimage(ruta, carpeta, nombre_base):
    """Saca el icono de una AppImage y lo copia a carpeta/<nombre_base>.png|svg.

    Usa la opción --appimage-extract de la propia AppImage, que extrae archivos sin
    abrir el programa. Devuelve la ruta del icono, o '' si no se pudo.
    """
    import shutil
    import subprocess
    import tempfile

    ruta = anfitrion.local(ruta)  # dentro de Flatpak, la ruta que se ve desde dentro
    if not es_appimage(ruta):
        return ""
    temporal = tempfile.mkdtemp(prefix="resizer-icono-")
    try:
        def extraer(patron):
            subprocess.run([ruta, "--appimage-extract", patron], cwd=temporal, timeout=30,
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, check=False)
            return os.path.join(temporal, "squashfs-root", patron)

        icono = extraer(".DirIcon")
        for _ in range(3):  # .DirIcon suele ser un enlace al icono de verdad
            if not os.path.islink(icono):
                break
            destino = os.readlink(icono)
            if os.path.isabs(destino):
                return ""
            relativo = os.path.normpath(os.path.join(os.path.dirname(
                os.path.relpath(icono, os.path.join(temporal, "squashfs-root"))), destino))
            icono = extraer(relativo)
        if not os.path.isfile(icono) or os.path.islink(icono):
            return ""
        with open(icono, "rb") as f:
            inicio = f.read(512)
        if inicio.startswith(b"\x89PNG"):
            extension = ".png"
        elif b"<svg" in inicio or inicio.lstrip().startswith(b"<?xml"):
            extension = ".svg"
        else:
            return ""
        os.makedirs(carpeta, exist_ok=True)
        final = os.path.join(carpeta, nombre_base + extension)
        shutil.copyfile(icono, final)
        return final
    except (OSError, subprocess.SubprocessError):
        return ""
    finally:
        shutil.rmtree(temporal, ignore_errors=True)


# ---------------------------------------------------------------------------
# Inicio automático (v0.4, 12-12-2026)
# ---------------------------------------------------------------------------
# Apps como pCloud arrancan solas al iniciar sesión desde ~/.config/autostart y
# se quedan en la bandeja. Si esa entrada no lleva la escala, la app arranca sin
# ella, y el lanzador del menú solo trae al frente la que ya está abierta
# (visto en el PC del usuario, 12-12-2026). Por eso la escala se pone también ahí.
# Solo la carpeta del usuario: /etc/xdg/autostart no se ve desde Flatpak sin un
# permiso mucho más amplio, y casi siempre son servicios del sistema.

# Programas que abren muchas apps distintas: comparar por ellos daría falsos
# parecidos (dos scripts de Python no son la misma app).
GENERICOS = re.compile(r"^(sh|bash|dash|zsh|env|python[0-9.]*|perl|ruby|node|nodejs|java|gjs|"
                       r"mono|wine|snap|flatpak|xdg-open|gtk-launch|gio)$")


def programas_de(exec_linea):
    """Conjunto de programas que abre una línea Exec, para comparar apps (v0.4).

    Con 'flatpak run' cuenta el id de la app; si no, el programa con y sin seguir
    enlaces y los programas a los que pasa el control si es un script. Los
    programas genéricos (intérpretes, snap...) no cuentan.
    """
    trozos = trozos_exec(exec_linea)
    flatpak = es_flatpak_run(trozos)
    if flatpak:
        return {"flatpak:" + trozos[flatpak[1]][0]}
    programa, _interprete = programa_efectivo(exec_linea)
    if not programa:
        return set()
    if not os.path.isabs(programa):
        # v1.0: si ya no está en el equipo, se compara por su nombre.
        encontrado = anfitrion.which(programa)
        if not encontrado:
            return set() if GENERICOS.match(os.path.basename(programa)) else {programa}
        programa = encontrado
    candidatos = {programa, anfitrion.real(programa)}
    candidatos.update(destinos_de_script(programa))
    candidatos.update(anfitrion.real(d) for d in list(candidatos))
    return {c for c in candidatos if not GENERICOS.match(os.path.basename(c))}


def inicio_activo(lanzador):
    """False si la entrada de inicio está desactivada (Hidden o X-GNOME-Autostart-enabled)."""
    entrada = leer_grupos(lanzador.lineas).get("Desktop Entry", {})
    return (entrada.get("Hidden", "").lower() != "true"
            and entrada.get("X-GNOME-Autostart-enabled", "true").lower() != "false")


def lanzadores_de_inicio(carpeta=None):
    """Entradas .desktop de ~/.config/autostart, como Lanzador con origen "usuario"."""
    carpeta = carpeta or CARPETA_INICIO
    resultado = []
    try:
        archivos = sorted(os.listdir(carpeta))
    except OSError:
        return resultado
    for archivo in archivos:
        if archivo.endswith(".desktop"):
            lanzador = leer_lanzador(os.path.join(carpeta, archivo), archivo, "usuario")
            if lanzador and lanzador.exec:
                resultado.append(lanzador)
    return resultado


def inicio_de(lanzador, entradas=None):
    """Entradas de inicio automático que abren el mismo programa que el lanzador."""
    entradas = lanzadores_de_inicio() if entradas is None else entradas
    propios = set()
    for candidato in (lanzador, lanzador.original):
        if candidato is not None:
            propios |= programas_de(candidato.exec)
    if not propios:
        return []
    return [e for e in entradas if propios & programas_de(e.exec)]


def generar_inicio(entrada, escala, metodo, version_gtk=""):
    """Como generar_copia, pero para una entrada de inicio: se guarda en su sitio."""
    propuesta = generar_copia(entrada, escala, metodo, version_gtk)
    propuesta.ruta_destino = entrada.ruta
    return propuesta


# ---------------------------------------------------------------------------
# Arranque propio de Resizer (v0.5, 12-12-2026)
# ---------------------------------------------------------------------------
# pCloud reescribe ~/.config/autostart/pcloud.desktop unos segundos después de
# arrancar y le quita la escala; si se desactiva su arranque en sus ajustes,
# borra ese archivo (visto en el PC del usuario, 12-12-2026). Por eso Resizer
# puede crear su propio archivo de inicio, con otro nombre, que la app no toca
# (lo más probable; comprobado solo con pCloud).

def es_inicio_propio(lanzador):
    return any(l.strip() == f"{CLAVE_CREADO}=true" for l in lanzador.lineas) and \
        bool(_valor_clave(lanzador.lineas, CLAVE_LANZADOR))


def id_inicio_propio(lanzador):
    """Nombre del archivo de inicio propio: resizer-<id del lanzador>."""
    return lanzador.id if lanzador.id.startswith("resizer-") else "resizer-" + lanzador.id


def inicio_propio(entradas, lanzador):
    """El arranque propio de Resizer para este lanzador, o None."""
    for entrada in entradas:
        if es_inicio_propio(entrada) and _valor_clave(entrada.lineas, CLAVE_LANZADOR) == lanzador.id:
            return entrada
    return None


def generar_inicio_propio(lanzador, escala, metodo, version_gtk=""):
    """Propuesta del arranque propio con escala. No escribe nada.

    La línea Exec es la misma que tendría la copia del menú con esa escala.
    """
    base = generar_copia(lanzador, escala, metodo, version_gtk)
    propuesta = Propuesta(
        lanzador=lanzador, metodo=metodo, escala=escala, exec_antes="",
        exec_despues=base.exec_despues, texto="",
        ruta_destino=os.path.join(CARPETA_INICIO, id_inicio_propio(lanzador)),
        avisos=[],
    )
    if not base.exec_despues:
        return propuesta
    # Sin códigos de campo (%U, %f...): al iniciar sesión no se abre ningún archivo.
    exec_inicio = re.sub(r"\s+%[fFuUdDnNickvm]\b", "", base.exec_despues).strip()
    propuesta.exec_despues = exec_inicio
    lineas = [
        "[Desktop Entry]",
        "Type=Application",
        f"Name={lanzador.nombre}",
        f"Exec={exec_inicio}",
    ]
    if lanzador.icono:
        lineas.append(f"Icon={lanzador.icono}")
    lineas += [
        "Terminal=false",
        "X-GNOME-Autostart-enabled=true",
        "Comment=" + _("Arranque con escala creado por Resizer"),
        f"{CLAVE_CREADO}=true",
        f"{CLAVE_LANZADOR}={lanzador.id}",
        f"{CLAVE_RESIZER}={formato_escala(escala)}",
    ]
    propuesta.texto = "\n".join(lineas) + "\n"
    return propuesta


def preparar_quitar_propio(entrada):
    """Plan para mandar a la papelera el arranque propio de Resizer (v0.5)."""
    if not es_inicio_propio(entrada):
        raise ValueError(_("Ese archivo de inicio no lo creó Resizer."))
    return Quitar(
        lanzador=entrada, accion="papelera", ruta=entrada.ruta, texto="",
        explicacion=_("El arranque con escala que creó Resizer ({ruta}) irá a la papelera: "
                      "la app ya no se abrirá sola al iniciar sesión desde Resizer.").format(
            ruta=anfitrion.mostrar(entrada.ruta)),
    )


# ---------------------------------------------------------------------------
# Servicio D-Bus de la app (v0.9, 28-12-2026)
# ---------------------------------------------------------------------------
# Muchas apps de GNOME tienen un servicio D-Bus con su mismo nombre. Si algo la
# arranca por ahí (el buscador, un aviso), no se usa el lanzador y la app sale sin
# la escala. D-Bus mira antes ~/.local/share/dbus-1/services que las carpetas del
# sistema y gana la primera (manual de dbus-daemon 1.14.10, «standard_session_
# servicedirs»): basta con dejar ahí una copia con la escala. El original no se toca.

def _carpetas_de_servicios():
    """Carpetas de servicios del sistema, Flatpak y snap, sin la del usuario."""
    carpetas = []
    for carpeta in carpetas_de_lanzadores():
        servicios = os.path.join(os.path.dirname(carpeta), "dbus-1", "services")
        if servicios not in carpetas and os.path.realpath(servicios) != os.path.realpath(CARPETA_SERVICIOS):
            carpetas.append(servicios)
    return carpetas


def _leer_servicio(ruta):
    try:
        with open(ruta, encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()
    except OSError:
        return None


def _nombre_servicio(lanzador):
    return lanzador.id[:-len(".desktop")] if lanzador.id.endswith(".desktop") else lanzador.id


def servicio_propio(lanzador):
    """Ruta de la copia del servicio que hizo Resizer para esta app, o ''."""
    ruta = os.path.join(CARPETA_SERVICIOS, _nombre_servicio(lanzador) + ".service")
    lineas = _leer_servicio(ruta)
    return ruta if lineas and _valor_clave(lineas, CLAVE_RESIZER) else ""


def _servicio_original(lanzador):
    """Líneas del servicio D-Bus de la app, o None si no hay uno que se pueda copiar."""
    nombre = _nombre_servicio(lanzador)
    for carpeta in _carpetas_de_servicios():
        lineas = _leer_servicio(os.path.join(carpeta, nombre + ".service"))
        if lineas is None:
            continue
        if _valor_clave(lineas, "Name") != nombre or not _valor_clave(lineas, "Exec") \
                or _valor_clave(lineas, "SystemdService"):
            return None
        return lineas
    return None


def generar_servicio(lanzador, escala, metodo):
    """Propuesta con la copia del servicio D-Bus de la app, o None. No escribe nada.

    None si la app no tiene servicio con su nombre, si el usuario ya tiene uno que no
    hizo Resizer (no se toca) o si lo arranca systemd (SystemdService: no se usaría
    la línea Exec).
    """
    destino = os.path.join(CARPETA_SERVICIOS, _nombre_servicio(lanzador) + ".service")
    if os.path.lexists(destino) and not servicio_propio(lanzador):
        return None
    lineas = _servicio_original(lanzador)
    if lineas is None:
        return None
    orden = _valor_clave(lineas, "Exec")
    nueva = poner_escala(orden, escala, metodo)
    if not nueva:
        return None
    # D-Bus no busca el programa en el PATH: hace falta la ruta completa.
    nueva = re.sub(r"^env ", "/usr/bin/env ", nueva)
    texto = []
    for linea in lineas:
        if _valor_linea(linea, CLAVE_RESIZER) is not None:
            continue
        if _valor_linea(linea, "Exec") is not None:
            texto += ["Exec=" + nueva, f"{CLAVE_RESIZER}={formato_escala(escala)}"]
            continue
        texto.append(linea)
    return Propuesta(
        lanzador=lanzador, metodo=metodo, escala=escala, exec_antes=orden, exec_despues=nueva,
        texto="\n".join(texto) + "\n", ruta_destino=destino, avisos=[])


def _plan_servicio(lanzador, ruta):
    return Quitar(
        lanzador=lanzador, accion="papelera", ruta=ruta, texto="",
        explicacion=_("Servicio de la app: la copia con escala {ruta} irá a la papelera y volverá a "
                      "usarse el original.").format(ruta=anfitrion.mostrar(ruta)),
    )


def preparar_quitar_servicio(lanzador):
    """Plan para mandar a la papelera la copia del servicio, o None si no la hay."""
    ruta = servicio_propio(lanzador)
    return _plan_servicio(lanzador, ruta) if ruta else None


# ---------------------------------------------------------------------------
# Quitar todos los ajustes (v1.0, 01-01-2027)
# ---------------------------------------------------------------------------

def planes_quitar(lanzador, entradas=None):
    """Todo lo que hay que deshacer en una app: (copia, [inicio automático], servicio o None).

    No escribe nada. Lanza ValueError si falta una copia de seguridad.
    """
    entradas = lanzadores_de_inicio() if entradas is None else entradas
    principal = preparar_quitar(lanzador)
    # v0.4: las entradas de inicio automático con la escala de Resizer.
    inicios = [preparar_quitar(e) for e in inicio_de(lanzador, entradas)
               if e.escala_resizer and not es_inicio_propio(e)]
    # v0.5: el arranque propio de Resizer.
    propio = inicio_propio(entradas, lanzador)
    if propio is not None:
        inicios.append(preparar_quitar_propio(propio))
    return principal, inicios, preparar_quitar_servicio(lanzador)


def planes_quitar_todo():
    """Planes de todas las apps ajustadas y de lo suelto que quede de Resizer.

    Devuelve (lista de (nombre, [Quitar]), lista de (nombre, error)). Incluye las apps
    ocultas del menú y los archivos de inicio y servicios cuya app ya no está.
    """
    entradas = lanzadores_de_inicio()
    grupos, errores, vistas = [], [], set()

    def anadir(nombre, planes):
        planes = [q for q in planes if q is not None and q.ruta not in vistas]
        vistas.update(q.ruta for q in planes)
        if planes:
            grupos.append((nombre, planes))

    def intentar(nombre, preparar):
        try:
            anadir(nombre, preparar())
        except ValueError as error:
            errores.append((nombre, str(error)))

    def de_app(lanzador):
        principal, inicios, servicio = planes_quitar(lanzador, entradas)
        return [principal] + inicios + [servicio]

    fallidas = set()
    for lanzador in buscar_lanzadores(incluir_ocultos=True):
        if lanzador.origen == "usuario" and lanzador.escala_resizer:
            antes = len(errores)
            intentar(lanzador.nombre, lambda l=lanzador: de_app(l))
            if len(errores) > antes:
                fallidas.add(lanzador.nombre)
    for entrada in entradas:
        if entrada.escala_resizer and entrada.ruta not in vistas and entrada.nombre not in fallidas:
            intentar(entrada.nombre, lambda e=entrada: [
                preparar_quitar_propio(e) if es_inicio_propio(e) else preparar_quitar(e)])
    try:
        servicios = sorted(os.listdir(CARPETA_SERVICIOS))
    except OSError:
        servicios = []
    for archivo in servicios:
        ruta = os.path.join(CARPETA_SERVICIOS, archivo)
        nombre = archivo[:-len(".service")]
        if archivo.endswith(".service") and _valor_clave(_leer_servicio(ruta) or [], CLAVE_RESIZER):
            suelto = Lanzador(id=nombre + ".desktop", ruta=ruta, origen="usuario", nombre=nombre, exec="")
            anadir(nombre, [_plan_servicio(suelto, ruta)])
    return grupos, errores
