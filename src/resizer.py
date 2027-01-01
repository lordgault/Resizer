"""Ventana de Resizer (v0.1, 11-12-2026; aspecto nuevo en la v0.8, 22-12-2026).

GTK 4 + libadwaita. Usa la parte sin ventana (lanzadores.py y deteccion.py),
que tiene que estar en la misma carpeta.

Uso (para no dejar caché de Python en la carpeta de pCloud):
  python3 -B resizer.py

Solo escribe al pulsar «Guardar» o «Quitar ajuste», y solo en
~/.local/share/applications y, desde la v0.4, en ~/.config/autostart. Las copias
de seguridad van a ~/.local/share/resizer-respaldos. «Quitar ajuste» manda la
copia a la papelera. Los colores están en estilo.css y estilo-variables.css.
"""

import json
import os
import sys
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import anfitrion  # noqa: E402
from traduccion import C_, _  # noqa: E402  (v0.3: traducción de la interfaz)
from deteccion import Deteccion, detectar  # noqa: E402
from lanzadores import (  # noqa: E402
    CARPETA_RESPALDOS, buscar_lanzadores, escala_actual, formato_escala, generar_copia, guardar_copia,
    enviar_a_papelera, icono_de_appimage, lanzador_de_programa, lanzador_desde_archivo,
    lanzador_para_programa, reescribir_sin_escala, restaurar_respaldo,
    generar_inicio, inicio_activo, inicio_de,
    es_inicio_propio, generar_inicio_propio, inicio_propio, lanzadores_de_inicio,
    preparar_quitar_propio, Quitar, reunir_respaldos, sin_modo_x11,
    generar_servicio, servicio_propio, estado_copia, metodo_puesto, planes_quitar, planes_quitar_todo,
)

VERSION = "1.0"
AQUI = os.path.dirname(os.path.abspath(__file__))

# Tamaño de la ventana entre usos (petición del usuario, 11-12-2026).
ARCHIVO_VENTANA = os.path.join(
    os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
    "resizer", "ventana.json",
)


def leer_tamano():
    try:
        with open(ARCHIVO_VENTANA, encoding="utf-8") as f:
            datos = json.load(f)
        return int(datos["ancho"]), int(datos["alto"]), bool(datos.get("maximizada"))
    except (OSError, ValueError, KeyError, TypeError):
        return 1000, 720, False


def guardar_tamano(ancho, alto, maximizada):
    try:
        os.makedirs(os.path.dirname(ARCHIVO_VENTANA), exist_ok=True)
        with open(ARCHIVO_VENTANA, "w", encoding="utf-8") as f:
            json.dump({"ancho": ancho, "alto": alto, "maximizada": maximizada}, f)
    except OSError:
        pass  # si no se puede guardar, la próxima vez abre con el tamaño de siempre


# v0.9: el contenido se adapta al ancho de la ventana, como en AE-5 Control.
ANCHO_PAGINA = 1000    # ancho mínimo que se intenta dar al contenido
MARGEN_LATERAL = 200   # hueco a cada lado cuando la ventana es ancha


def ancho_pagina(disponible):
    """Ancho del contenido para el hueco que hay a la derecha de la lista.

    Si no caben ANCHO_PAGINA puntos, Adw.Clamp lo encoge.
    """
    return max(ANCHO_PAGINA, disponible - 2 * MARGEN_LATERAL)


ESCALA_INICIAL = 1.25

NOMBRE_TIPO = {
    "qt": "Qt", "electron": "Electron", "chromium": "Chromium", "gtk": "GTK",
    "java": "Java", "terminal": _("Terminal"), "desconocido": _("Desconocido"),
    "xterm": "XTerm", "propio": _("Ajuste en la app"),
}
# Origen de un lanzador, tal como se enseña entre corchetes.
NOMBRE_ORIGEN = {
    "usuario": _("usuario"), "sistema": _("sistema"), "flatpak": "flatpak", "snap": "snap",
    "nuevo": _("nuevo"), "externo": _("externo"),
}
ESCALA_MINIMA, ESCALA_MAXIMA, PASO_ESCALA = 1.0, 3.0, 0.05
NOMBRE_METODO = {"qt": "Qt", "electron": "Electron", "gtk": "GTK", "java": "Java", "xterm": "XTerm"}
METODOS_MANUALES = ["qt", "electron", "gtk", "java"]   # posiciones 1 a 4 del desplegable (Java: v0.6)


def coma(texto):
    """1.3 -> 1,3 para enseñar al usuario (v0.3: el separador depende del idioma)."""
    return texto.replace(".", C_("separador decimal", ","))


def nombre_tipo(det):
    texto = NOMBRE_TIPO.get(det.tipo, det.tipo)
    if det.tipo == "gtk" and det.version == "x11":
        texto += " (X11)"
    elif det.tipo == "gtk" and det.version:
        texto += " " + det.version
    return texto


def icono_de(lanzador, tamano=32):
    valor = lanzador.icono
    if valor and os.path.isabs(valor) and os.path.exists(anfitrion.local(valor)):
        imagen = Gtk.Image.new_from_file(anfitrion.local(valor))
    else:
        imagen = Gtk.Image.new_from_icon_name(valor or "application-x-executable")
    imagen.set_pixel_size(tamano)
    return imagen


def ruta_real_del_portal(ruta):
    """Ruta real en el PC de un archivo entregado por el portal de documentos, o ''."""
    for atributo in ("user.document-portal.host-path",):
        try:
            valor = os.getxattr(ruta, atributo).decode("utf-8", "replace").rstrip("\0")
        except (OSError, AttributeError):
            continue
        if valor and os.path.exists(anfitrion.local(valor)):
            return valor
    return ""


def etiqueta_codigo(texto):
    """Etiqueta con letra de ancho fijo, seleccionable y que corta líneas largas."""
    etiqueta = Gtk.Label(label=texto, xalign=0, wrap=True, selectable=True)
    etiqueta.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    etiqueta.add_css_class("monospace")
    etiqueta.set_margin_top(6)
    etiqueta.set_margin_bottom(6)
    return etiqueta


def vaciar(caja):
    hijo = caja.get_first_child()
    while hijo:
        siguiente = hijo.get_next_sibling()
        caja.remove(hijo)
        hijo = siguiente


def cuadro_estado(clase, icono, titulo, texto, boton=None):
    """Cuadro grande con el estado de la app o de Resizer (v0.8)."""
    caja = Gtk.Box(spacing=16, css_classes=["card", "estado"] + ([clase] if clase else []))
    caja.append(Gtk.Image(icon_name=icono, pixel_size=30, css_classes=["icono-estado"],
                          valign=Gtk.Align.CENTER))
    textos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
    textos.append(Gtk.Label(label=titulo, xalign=0, wrap=True, css_classes=["title-3"]))
    textos.append(Gtk.Label(label=texto, xalign=0, wrap=True, css_classes=["dim-label"]))
    caja.append(textos)
    if boton is not None:
        boton.set_valign(Gtk.Align.CENTER)
        caja.append(boton)
    return caja


def fichas(datos):
    """Fila de fichas (título, valor, explicación, clase); en ventanas estrechas, de dos en dos."""
    flujo = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True,
                        min_children_per_line=2, max_children_per_line=4,
                        column_spacing=12, row_spacing=12)
    for titulo, valor, explicacion, clase in datos:
        ficha = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["card", "ficha"])
        # max_width_chars: para que las cuatro quepan en una fila.
        ficha.append(Gtk.Label(label=titulo, xalign=0, wrap=True, max_width_chars=12,
                               css_classes=["dim-label", "caption"]))
        ficha.append(Gtk.Label(label=valor, xalign=0, wrap=True, max_width_chars=12,
                               css_classes=["ficha-valor"] + ([clase] if clase else [])))
        texto = Gtk.Label(label=explicacion, xalign=0, wrap=True, max_width_chars=12, lines=3,
                          ellipsize=Pango.EllipsizeMode.END, tooltip_text=explicacion,
                          css_classes=["dim-label", "caption"])
        texto.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        ficha.append(texto)
        hijo = Gtk.FlowBoxChild(child=ficha, focusable=False)
        flujo.append(hijo)
    return flujo


def fila_desplegable(**propiedades):
    """Adw.ComboRow que enseña enteros los textos largos (v0.9, de AE-5 Control).

    libadwaita los corta a unos 20 caracteres («Automático (no dispo…»), y para
    evitarlo hay que darle las etiquetas del valor elegido y de la lista.
    """
    fila = Adw.ComboRow(**propiedades)

    def crear_valor(_fabrica, elemento):
        elemento.set_child(Gtk.Label(xalign=1, ellipsize=Pango.EllipsizeMode.END, max_width_chars=40))

    def poner_valor(_fabrica, elemento):
        elemento.get_child().set_label(elemento.get_item().get_string())

    def crear_opcion(_fabrica, elemento):
        caja = Gtk.Box(spacing=6)
        caja.append(Gtk.Label(xalign=0, hexpand=True))
        caja.append(Gtk.Image(icon_name="object-select-symbolic"))
        elemento.set_child(caja)

    def marcar(elemento):
        # Opacidad y no «visible», para que el ancho no cambie al elegir.
        elemento.get_child().get_last_child().set_opacity(
            1 if elemento.get_position() == fila.get_selected() else 0)

    conexiones = {}

    def poner_opcion(_fabrica, elemento):
        elemento.get_child().get_first_child().set_label(elemento.get_item().get_string())
        marcar(elemento)
        conexiones[elemento] = fila.connect("notify::selected", lambda *_a: marcar(elemento))

    def soltar_opcion(_fabrica, elemento):
        fila.disconnect(conexiones.pop(elemento))

    valor = Gtk.SignalListItemFactory()
    valor.connect("setup", crear_valor)
    valor.connect("bind", poner_valor)
    lista = Gtk.SignalListItemFactory()
    lista.connect("setup", crear_opcion)
    lista.connect("bind", poner_opcion)
    lista.connect("unbind", soltar_opcion)
    fila.set_factory(valor)
    fila.set_list_factory(lista)
    return fila


def cabecera_pagina(imagen, titulo, subtitulo):
    caja = Gtk.Box(spacing=14)
    imagen.set_valign(Gtk.Align.CENTER)
    caja.append(imagen)
    textos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    textos.append(Gtk.Label(label=titulo, xalign=0, wrap=True, css_classes=["title-1"]))
    textos.append(Gtk.Label(label=subtitulo, xalign=0, wrap=True, css_classes=["dim-label"]))
    caja.append(textos)
    return caja


class FilaApp(Adw.ActionRow):
    # Es directamente una fila de la lista: libadwaita 1.9 avisa si un AdwActionRow
    # va dentro de otra fila (visto en el PC del usuario, 11-12-2026).
    def __init__(self, lanzador):
        super().__init__(use_markup=False)
        self.lanzador = lanzador
        self.set_activatable(True)
        self.imagen = icono_de(lanzador)
        self.add_prefix(self.imagen)
        self.valor = Gtk.Label(css_classes=["valor"])
        self.add_suffix(self.valor)
        self.actualizar(None)

    def cambiar_icono(self):
        self.remove(self.imagen)
        self.imagen = icono_de(self.lanzador)
        self.add_prefix(self.imagen)

    def actualizar(self, det):
        self.set_title(self.lanzador.nombre)
        partes = [nombre_tipo(det) if det else _("detectando…")]
        self.valor.set_label(coma(self.lanzador.escala_resizer))
        self.valor.set_visible(bool(self.lanzador.escala_resizer))
        if not self.lanzador.escala_resizer and escala_actual(self.lanzador.exec):
            partes.append(_("con ajuste hecho fuera de Resizer"))
        # v1.0: la copia se ha quedado atrás (app desinstalada o actualizada).
        if estado_copia(self.lanzador):
            partes.append(_("revisar"))
        self.set_subtitle(" · ".join(partes))


class Ventana(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Resizer")
        ancho, alto, maximizada = leer_tamano()
        self.set_default_size(max(ancho, 360), max(alto, 400))
        if maximizada:
            self.maximize()
        self.connect("close-request", self._al_cerrar)
        self.set_size_request(360, 400)
        self.detecciones = {}       # id -> Deteccion
        self.filas = {}             # id -> FilaApp
        self.actual = None          # Lanzador elegido
        self.propuesta = None
        self.inicios = []            # v0.4: entradas de inicio automático de la app
        self.propuestas_inicio = []
        self.propio = None           # v0.5: arranque propio de Resizer para la app
        self.propuesta_propio = None
        self.propuesta_servicio = None   # v0.9: copia del servicio D-Bus de la app
        self.pagina = None           # v0.9: Adw.Clamp de la página, para cambiarle el ancho
        self._ajuste_ancho = 0
        self._rellenando = False

        # --- Barra lateral: buscador, Inicio y apps (v0.8: ajustadas y sin ajustar) ---
        self.buscador = Gtk.SearchEntry(placeholder_text=_("Buscar app"))
        self.buscador.set_margin_start(12)
        self.buscador.set_margin_end(12)
        self.buscador.set_margin_top(10)
        self.buscador.set_margin_bottom(4)
        self.buscador.connect("search-changed", lambda *_: self.lista.invalidate_filter())

        self.lista_inicio = Gtk.ListBox(css_classes=["navigation-sidebar"])
        caja_inicio = Gtk.Box(spacing=12, margin_top=8, margin_bottom=8, margin_start=6)
        caja_inicio.append(Gtk.Image.new_from_icon_name("go-home-symbolic"))
        caja_inicio.append(Gtk.Label(label=_("Inicio"), xalign=0))
        self.fila_inicio = Gtk.ListBoxRow(child=caja_inicio,
                                          tooltip_text=_("Volver al inicio de Resizer"))
        self.lista_inicio.append(self.fila_inicio)
        self.lista_inicio.connect("row-activated", lambda *_: self._ir_al_inicio(True))

        self.lista = Gtk.ListBox()
        self.lista.add_css_class("navigation-sidebar")
        self.lista.set_filter_func(self._filtro)
        self.lista.set_sort_func(self._orden)
        self.lista.set_header_func(self._encabezado)
        self.lista.connect("row-selected", self._al_elegir)
        # row-activated: en la ventana estrecha, volver a pulsar la app ya elegida.
        self.lista.connect("row-activated", lambda *_: self.division.set_show_content(True))
        desplazable = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        desplazable.set_child(self.lista)

        caja_lista = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        caja_lista.append(self.buscador)
        caja_lista.append(self.lista_inicio)
        caja_lista.append(desplazable)
        barra_lista = Adw.ToolbarView(css_classes=["lateral"])
        # La barra de título de la lista solo hace falta en la ventana estrecha.
        barra_lista.add_top_bar(Adw.HeaderBar())
        barra_lista.set_reveal_top_bars(False)
        barra_lista.set_content(caja_lista)
        pagina_lista = Adw.NavigationPage(title="Resizer")
        # WindowHandle: la ventana se puede arrastrar desde la barra lateral.
        pagina_lista.set_child(Gtk.WindowHandle(child=barra_lista))

        # --- Detalle (derecha) ---
        self.avisos_toast = Adw.ToastOverlay()
        self.detalle = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.avisos_toast.set_child(self.detalle)
        cabecera = Adw.HeaderBar()
        cabecera.set_title_widget(Adw.WindowTitle(title="Resizer",
                                                  subtitle=_("Agranda las apps una a una")))
        anadir = Gtk.Button(css_classes=["boton-etiqueta"], valign=Gtk.Align.CENTER)
        anadir.set_child(Adw.ButtonContent(icon_name="list-add-symbolic", label=_("Añadir…")))
        anadir.set_tooltip_text(_("Buscar un lanzador .desktop, un programa o una AppImage "
                                  "que no esté en la lista"))
        anadir.connect("clicked", lambda *_: self._elegir_archivo())
        cabecera.pack_start(anadir)
        menu = Gio.Menu()
        menu.append(_("Acerca de Resizer"), "app.acerca")
        cabecera.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu,
                                         tooltip_text=_("Menú")))
        self.etiqueta_estado = Gtk.Label(css_classes=["etiqueta"], valign=Gtk.Align.CENTER)
        self.etiqueta_tipo = Gtk.Label(css_classes=["etiqueta", "etiqueta-roja"],
                                       valign=Gtk.Align.CENTER)
        etiquetas = Gtk.Box(spacing=8)
        etiquetas.append(self.etiqueta_tipo)
        etiquetas.append(self.etiqueta_estado)
        cabecera.pack_end(etiquetas)
        self.barra_estado = Gtk.Label(xalign=0, css_classes=["barra-estado"],
                                      ellipsize=Pango.EllipsizeMode.END)
        barra_detalle = Adw.ToolbarView()
        barra_detalle.add_top_bar(cabecera)
        barra_detalle.set_content(self.avisos_toast)
        barra_detalle.add_bottom_bar(self.barra_estado)
        self.pagina_detalle = Adw.NavigationPage(title=_("Inicio"))
        self.pagina_detalle.set_child(barra_detalle)

        self.division = Adw.NavigationSplitView(min_sidebar_width=260, max_sidebar_width=300)
        self.division.set_sidebar(pagina_lista)
        self.division.set_content(self.pagina_detalle)
        self.set_content(self.division)

        # Ventana mediana: sin las etiquetas de la barra de título, que no caben.
        mediana = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 900sp"))
        mediana.add_setter(etiquetas, "visible", False)
        self.add_breakpoint(mediana)
        # Ventana estrecha: se ve una parte cada vez.
        punto = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 640sp"))
        punto.add_setter(self.division, "collapsed", True)
        punto.add_setter(barra_lista, "reveal-top-bars", True)
        punto.add_setter(etiquetas, "visible", False)
        self.add_breakpoint(punto)

        self.connect("realize", lambda *_: self.get_surface().connect("layout", self._al_recolocar))

        reunir_respaldos()   # v0.8: las del Flatpak de antes, a la carpeta común
        self._cargar_lista()
        self._ir_al_inicio()

    # ------------------------------------------------------------------
    # Lista y detección
    # ------------------------------------------------------------------

    def _al_cerrar(self, *_):
        # get_default_size() da el último tamaño sin maximizar.
        ancho, alto = self.get_default_size()
        guardar_tamano(ancho, alto, self.is_maximized())
        return False

    def _al_recolocar(self, *_a):
        # La medida nueva se sabe al terminar de recolocar la ventana, no durante el aviso.
        if not self._ajuste_ancho:
            self._ajuste_ancho = GLib.idle_add(self._adaptar_ancho)

    def _adaptar_ancho(self):
        self._ajuste_ancho = 0
        if self.pagina is not None:
            ancho = ancho_pagina(self.detalle.get_width())
            self.pagina.set_maximum_size(ancho)
            self.pagina.set_tightening_threshold(ancho)
        return False

    def _cargar_lista(self):
        self.vuelta = getattr(self, "vuelta", 0) + 1   # para descartar detecciones viejas
        self.lanzadores = buscar_lanzadores()
        for lanzador in self.lanzadores:
            fila = FilaApp(lanzador)
            self.filas[lanzador.id] = fila
            self.lista.append(fila)
        # La detección puede tardar (lee ejecutables grandes): va en otro hilo.
        pendientes = list(self.lanzadores)
        threading.Thread(target=self._detectar_todas, args=(pendientes,), daemon=True).start()

    def _volver_a_buscar(self, boton=None):
        """Lee otra vez los lanzadores del equipo (botón de Inicio, v0.8)."""
        self.lista.remove_all()
        self.filas.clear()
        self.detecciones.clear()
        self._cargar_lista()
        self._ir_al_inicio()
        if boton is not None:
            self._toast(_("{n} apps encontradas").format(n=len(self.filas)))

    def _detectar_todas(self, lanzadores):
        vuelta = self.vuelta
        for lanzador in lanzadores:
            if vuelta != self.vuelta:
                return
            if lanzador.id in self.detecciones:
                continue
            GLib.idle_add(self._detectada, lanzador.id, self._detectar_una(lanzador), vuelta)

    @staticmethod
    def _detectar_una(lanzador):
        try:
            return detectar(lanzador)
        except Exception as error:  # que una app rara no pare la lista
            return Deteccion("desconocido", "", _("Error al detectar: {error}").format(error=error), "")

    def _detectada(self, id_app, det, vuelta):
        if vuelta != self.vuelta:
            return False
        self.detecciones.setdefault(id_app, det)
        fila = self.filas.get(id_app)
        if fila:
            fila.actualizar(self.detecciones[id_app])
        if self.actual and self.actual.id == id_app and self.propuesta is None:
            self._mostrar(self.actual)
        if self.actual is None and len(self.detecciones) >= len(self.filas):
            self._pantalla_inicio()   # ya se saben todos los tipos: se completa el resumen
        return False

    @staticmethod
    def _orden(a, b):
        """Primero las ajustadas por Resizer; dentro de cada grupo, por nombre."""
        clave = lambda f: (not f.lanzador.escala_resizer, f.lanzador.nombre.lower())
        return (clave(a) > clave(b)) - (clave(a) < clave(b))

    @staticmethod
    def _encabezado(fila, anterior):
        ajustada = bool(fila.lanzador.escala_resizer)
        if anterior is not None and bool(anterior.lanzador.escala_resizer) == ajustada:
            fila.set_header(None)
            return
        fila.set_header(Gtk.Label(label=_("AJUSTADAS") if ajustada else _("SIN AJUSTAR"),
                                  xalign=0, css_classes=["grupo-lateral"]))

    def _reordenar(self):
        self.lista.invalidate_sort()
        self.lista.invalidate_headers()

    def _filtro(self, fila):
        texto = self.buscador.get_text().strip().lower()
        if not texto:
            return True
        return texto in fila.lanzador.nombre.lower() or texto in fila.lanzador.id.lower()

    def _al_elegir(self, _lista, fila):
        if fila is None:
            return
        self.lista_inicio.unselect_all()
        self._mostrar(fila.lanzador)
        self.division.set_show_content(True)

    # ------------------------------------------------------------------
    # Detalle de una app
    # ------------------------------------------------------------------

    def _ir_al_inicio(self, mostrar=False):
        self.actual = None
        self.propuesta = None
        self.lista.unselect_all()
        self.lista_inicio.select_row(self.fila_inicio)
        self.pagina_detalle.set_title(_("Inicio"))
        self._pantalla_inicio()
        self.division.set_show_content(mostrar)

    def _ajustadas(self):
        return sorted((f.lanzador for f in self.filas.values() if f.lanzador.escala_resizer),
                      key=lambda l: l.nombre.lower())

    def _poner_etiquetas(self, tipo, estado, bien):
        self.etiqueta_tipo.set_label(tipo)
        self.etiqueta_estado.set_label(estado)
        if bien:
            self.etiqueta_estado.add_css_class("etiqueta-bien")
        else:
            self.etiqueta_estado.remove_css_class("etiqueta-bien")

    def _poner_barra_estado(self, extra=""):
        formato = "Flatpak" if anfitrion.EN_FLATPAK else (
            "AppImage" if "/.mount_" in AQUI else "Python")
        texto = _("Resizer {version} · {formato} · {n} apps · ajustadas: {ajustadas}").format(
            version=VERSION, formato=formato, n=len(self.filas), ajustadas=len(self._ajustadas()))
        self.barra_estado.set_label(texto + (" · " + extra if extra else ""))

    def _pagina(self):
        """Caja vertical centrada donde va el contenido de cada página."""
        caja = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=22)
        caja.set_margin_top(20)
        caja.set_margin_bottom(24)
        caja.set_margin_start(14)
        caja.set_margin_end(14)
        self.pagina = Adw.Clamp(child=caja)
        self._adaptar_ancho()
        self.detalle.set_child(self.pagina)
        self.detalle.get_vadjustment().set_value(0)
        return caja

    def _pantalla_inicio(self):
        """Resumen, apps ajustadas y botón «Añadir» (rehecha en la v0.8)."""
        ajustadas = self._ajustadas()
        n = len(ajustadas)
        self._poner_etiquetas(_("{n} apps").format(n=len(self.filas)),
                              _("✓ Ajustadas: {n}").format(n=n) if n else _("Ninguna ajustada"), n > 0)
        self._poner_barra_estado()
        caja = self._pagina()
        icono = Gtk.Image(icon_name="go-home-symbolic", pixel_size=22, css_classes=["icono-pagina"])
        caja.append(cabecera_pagina(icono, _("Inicio"),
                                    _("Tus apps ajustadas y lo que Resizer ha encontrado en el equipo.")))

        buscar = Gtk.Button(label=_("Volver a buscar"))
        buscar.set_tooltip_text(_("Leer otra vez los lanzadores del equipo"))
        buscar.connect("clicked", self._volver_a_buscar)
        if n == 0:
            titulo = _("Todavía no has ajustado ninguna app")
        elif n == 1:
            titulo = _("1 app con la escala cambiada")
        else:
            titulo = _("{n} apps con la escala cambiada").format(n=n)
        caja.append(cuadro_estado("estado-bien" if n else "", "video-display-symbolic", titulo,
                                  _("Elige una app en la lista para cambiar su tamaño."), buscar))

        listo = len(self.detecciones) >= len(self.filas)
        con_metodo = sum(1 for i in self.filas if i in self.detecciones and self.detecciones[i].metodo)
        sin_metodo = len(self.filas) - con_metodo
        # v1.0: copias que se han quedado atrás.
        revisar = [(l, estado_copia(l)) for l in ajustadas]
        revisar = [(l, estado) for l, estado in revisar if estado]
        if revisar:
            grupo = Adw.PreferencesGroup(title=_("Para revisar"), description=_(
                "Estas apps han cambiado desde que las ajustaste."))
            for lanzador, estado in revisar:
                fila = Adw.ActionRow(use_markup=False)
                fila.set_title(lanzador.nombre)
                fila.set_subtitle(_("No encuentro la app: su lanzador no abre nada")
                                  if estado == "falta" else
                                  _("El lanzador original ha cambiado: hay que guardarla otra vez"))
                fila.add_prefix(icono_de(lanzador))
                abrir = Gtk.Button(label=_("Revisar"), valign=Gtk.Align.CENTER)
                abrir.connect("clicked", self._abrir_ajuste, lanzador.id)
                fila.add_suffix(abrir)
                grupo.add(fila)
            caja.append(grupo)

        caja.append(fichas([
            (_("Apps encontradas"), str(len(self.filas)), _("Con lanzador en el menú"), ""),
            (_("Con método automático"), str(con_metodo) if listo else "…",
             "Qt, GTK, Electron, Java", "bien" if listo else ""),
            (_("Ajustadas"), str(n), _("Con copia de Resizer"), "bien" if n else ""),
            (_("Sin método"), str(sin_metodo) if listo else "…", _("Solo a mano"),
             "mal" if listo and sin_metodo else ""),
        ]))

        if ajustadas:
            grupo = Adw.PreferencesGroup(title=_("Apps ajustadas"), description=_(
                "Ábrelas para cambiar la escala o quitar el ajuste."))
            todos = Gtk.Button(label=_("Quitar todos…"), valign=Gtk.Align.CENTER,
                               tooltip_text=_("Dejar todas las apps como estaban antes de usar Resizer"))
            todos.connect("clicked", self._al_quitar_todo)
            grupo.set_header_suffix(todos)
            for lanzador in ajustadas:
                fila = Adw.ActionRow(use_markup=False)
                fila.set_title(lanzador.nombre)
                det = self.detecciones.get(lanzador.id)
                fila.set_subtitle(nombre_tipo(det) if det else _("detectando…"))
                fila.add_prefix(icono_de(lanzador))
                fila.add_suffix(Gtk.Label(label=coma(lanzador.escala_resizer), css_classes=["valor"]))
                abrir = Gtk.Button(label=_("Abrir ajuste"), valign=Gtk.Align.CENTER)
                abrir.connect("clicked", self._abrir_ajuste, lanzador.id)
                fila.add_suffix(abrir)
                grupo.add(fila)
            caja.append(grupo)

        grupo = Adw.PreferencesGroup(title=_("¿Falta una app?"))
        fila = Adw.ActionRow(use_markup=False, title=_("Añadir un lanzador, un programa o una AppImage"))
        fila.set_subtitle(_("Si no tiene lanzador, Resizer le crea uno en tu menú"))
        anadir = Gtk.Button(label=_("Añadir…"), valign=Gtk.Align.CENTER,
                            css_classes=["suggested-action"])
        anadir.connect("clicked", lambda *_: self._elegir_archivo())
        fila.add_suffix(anadir)
        grupo.add(fila)
        caja.append(grupo)

    def _abrir_ajuste(self, _boton, id_app):
        fila = self.filas.get(id_app)
        if fila:
            self.buscador.set_text("")
            self.lista.select_row(fila)

    def _detalle_vacio(self, titulo, texto):
        estado = Adw.StatusPage(title=titulo, description=texto,
                                icon_name="preferences-desktop-display-symbolic")
        self.pagina = None
        self.detalle.set_child(estado)
        return estado

    # ------------------------------------------------------------------
    # Añadir a mano
    # ------------------------------------------------------------------

    def _elegir_archivo(self):
        dialogo = Gtk.FileDialog(title=_("Añadir un lanzador, programa o AppImage"))
        dialogo.set_initial_folder(Gio.File.new_for_path(os.path.expanduser("~")))
        dialogo.open(self, None, self._archivo_elegido)

    def _archivo_elegido(self, dialogo, resultado):
        try:
            archivo = dialogo.open_finish(resultado)
        except GLib.Error:
            return  # el usuario canceló
        ruta = archivo.get_path() if archivo else None
        if not ruta:
            self._toast(_("No se puede usar ese archivo (no tiene ruta local)."))
            return
        if ruta.startswith("/run/user/") and "/doc/" in ruta:
            # Ruta del portal de documentos de Flatpak: no es la ruta real del PC.
            # v0.2.2: se intenta leer la ruta real del atributo que pone el portal
            # (nombre del atributo no verificado en la documentación).
            real = ruta_real_del_portal(ruta)
            if not real:
                self._toast(_("Flatpak no me deja ver la ruta real de ese archivo; no se puede añadir."))
                return
            ruta = real
        try:
            if ruta.endswith(".desktop"):
                lanzador = lanzador_desde_archivo(ruta)
            else:
                # v0.2.3: si el programa ya tiene lanzador, se usa ese (sin duplicados).
                existente = lanzador_de_programa(
                    ruta, [f.lanzador for f in self.filas.values()])
                if existente and existente.id in self.filas:
                    self.buscador.set_text("")
                    self.lista.select_row(self.filas[existente.id])
                    self._toast(_("«{nombre}» ya tiene lanzador: ajústalo desde aquí.").format(
                        nombre=existente.nombre))
                    return
                nombre = os.path.basename(ruta)
                if nombre.lower().endswith(".appimage"):
                    nombre = nombre[:-9]
                lanzador = lanzador_para_programa(ruta, nombre)
        except (OSError, ValueError) as error:
            self._toast(str(error))
            return
        fila = self.filas.get(lanzador.id)
        if fila and os.path.realpath(fila.lanzador.ruta) == os.path.realpath(lanzador.ruta):
            # Ya estaba en la lista: se elige esa fila.
            self.lista.select_row(fila)
            return
        if fila:
            fila.lanzador = lanzador
            fila.actualizar(None)
            self._reordenar()
        else:
            fila = FilaApp(lanzador)
            self.filas[lanzador.id] = fila
            self.lista.prepend(fila)
        self.detecciones.pop(lanzador.id, None)
        threading.Thread(target=self._detectar_todas, args=([lanzador],), daemon=True).start()
        if lanzador.origen == "nuevo":
            threading.Thread(target=self._buscar_icono, args=(lanzador,), daemon=True).start()
        self.lista.select_row(fila)

    def _buscar_icono(self, lanzador):
        """Saca el icono de la AppImage por detrás (v0.2.3)."""
        carpeta = os.path.join(GLib.get_user_data_dir(), "resizer-iconos")
        icono = icono_de_appimage(lanzador.ruta, carpeta, lanzador.id[:-len(".desktop")])
        if icono:
            GLib.idle_add(self._icono_listo, lanzador.id, icono)

    def _icono_listo(self, id_app, icono):
        fila = self.filas.get(id_app)
        if fila is None or fila.lanzador.origen != "nuevo":
            return False
        try:
            nuevo = lanzador_para_programa(fila.lanzador.ruta, fila.lanzador.nombre, icono)
        except ValueError:
            return False
        fila.lanzador = nuevo
        fila.cambiar_icono()
        if self.actual is not None and self.actual.id == id_app:
            self.actual = nuevo
            self._recalcular()
        return False

    def _cambiar_nombre(self, fila_nombre):
        """Solo en lanzadores nuevos: el nombre que saldrá en el menú."""
        if self.actual is None or self.actual.origen != "nuevo":
            return
        try:
            nuevo = lanzador_para_programa(self.actual.ruta, fila_nombre.get_text(),
                                           self.actual.icono)
        except ValueError:
            return
        self.actual = nuevo
        fila = self.filas.get(nuevo.id)
        if fila:
            fila.lanzador = nuevo
            fila.actualizar(self.detecciones.get(nuevo.id))
        self._recalcular()

    def _mostrar(self, lanzador):
        self.actual = lanzador
        self.propuesta = None
        self.pagina_detalle.set_title(lanzador.nombre)
        det = self.detecciones.get(lanzador.id)
        if det is None:
            self._poner_etiquetas(_("detectando…"), "…", False)
            self._detalle_vacio(_("Detectando el tipo de app…"),
                                _("Puede tardar unos segundos en apps grandes."))
            return
        escala_puesta = coma(lanzador.escala_resizer)
        ajuste = escala_actual(lanzador.exec)
        self._poner_etiquetas(nombre_tipo(det), _("✓ Ajustada") if escala_puesta else _("Sin ajustar"),
                              bool(escala_puesta))
        self._poner_barra_estado(anfitrion.mostrar(lanzador.ruta))

        # Inicio automático (v0.4) y arranque propio de Resizer (v0.5), que va aparte:
        # nunca se trata como de la app.
        entradas = lanzadores_de_inicio()
        self.propio = inicio_propio(entradas, lanzador)
        self.inicios = [e for e in inicio_de(lanzador, entradas) if not es_inicio_propio(e)]

        caja = self._pagina()
        origen = NOMBRE_ORIGEN.get(lanzador.origen, lanzador.origen)
        propio_de = lanzador.original or lanzador   # de dónde viene la app, no la copia
        caja.append(cabecera_pagina(
            icono_de(lanzador, 48), lanzador.nombre,
            f"{nombre_tipo(det)} · {NOMBRE_ORIGEN.get(propio_de.origen, propio_de.origen)}"))

        # Estado, con «Quitar ajuste» al lado: solo en copias hechas por Resizer
        # (decisión del usuario, 11-12-2026).
        pantalla = "video-display-symbolic"
        if escala_puesta:
            quitar = Gtk.Button(label=_("Quitar ajuste"))
            quitar.connect("clicked", self._al_quitar)
            estado = estado_copia(lanzador)   # v1.0
            if estado == "falta":
                caja.append(cuadro_estado(
                    "estado-aviso", "dialog-warning-symbolic", _("No encuentro esta app"),
                    _("Puede estar desinstalada, movida o en un disco sin conectar. Si ya no la "
                      "tienes, pulsa «Quitar ajuste» y su lanzador dejará de salir en el menú."), quitar))
            elif estado == "cambiada":
                caja.append(cuadro_estado(
                    "estado-aviso", "dialog-warning-symbolic",
                    _("Ajustada a {escala}, pero la app ha cambiado").format(escala=escala_puesta),
                    _("Esta copia ya no coincide con el lanzador original, casi siempre porque la app "
                      "se ha actualizado. Pulsa «Guardar» para ponerla al día."), quitar))
            elif lanzador.dbus or sin_modo_x11(lanzador.exec):
                caja.append(cuadro_estado(
                    "estado-aviso", "dialog-warning-symbolic",
                    _("Ajustada a {escala}, pero puede no aplicarse").format(escala=escala_puesta),
                    _("Esta copia es de una versión anterior de Resizer. Pulsa «Guardar» para "
                      "rehacerla y que la escala se aplique."), quitar))
            else:
                caja.append(cuadro_estado(
                    "estado-bien", pantalla, _("Ajustada a {escala}").format(escala=escala_puesta),
                    _("Si ya estaba abierta, ciérrala del todo. Si al abrirla desde el menú no "
                      "cambia, cierra sesión y vuelve a entrar."), quitar))
        elif ajuste:
            caja.append(cuadro_estado("estado-aviso", pantalla, _("Ajuste hecho fuera de Resizer"), ajuste))
        elif det.consejo:
            caja.append(cuadro_estado("estado-aviso", pantalla, _("El tamaño se cambia dentro de la app"),
                                      det.consejo))
        elif not det.metodo:
            caja.append(cuadro_estado(
                "estado-aviso", "dialog-warning-symbolic", _("Sin método automático"),
                _("Se abre dentro de una terminal: su tamaño depende de la terminal.")
                if det.tipo == "terminal" else
                _("Resizer no reconoce con qué está hecha. Puedes elegir el método a mano y probar.")))
        else:
            caja.append(cuadro_estado("", pantalla, _("Sin ajustar"),
                                      _("Se abre con su tamaño normal.")))

        # Fichas
        solo_enteras = det.tipo == "java" or (det.tipo == "gtk" and det.version in ("4", "x11"))
        if det.consejo:
            admite = _("En los ajustes de la app")
        elif not det.metodo:
            admite = _("Elige uno a mano")
        elif solo_enteras:
            admite = _("Solo 1 o 2")
        elif det.tipo in ("gtk", "xterm"):
            admite = _("Con decimales, solo el texto")
        else:
            admite = _("Admite decimales")
        activos = [e for e in self.inicios if inicio_activo(e)]
        if self.propio is not None:
            inicio = (_("Con escala {escala}").format(escala=coma(self.propio.escala_resizer or "?")),
                      _("Arranque de Resizer"), "bien")
        elif activos and all(e.escala_resizer for e in activos):
            inicio = (_("Con escala {escala}").format(escala=coma(activos[0].escala_resizer)),
                      _("Arranque de la app"), "bien")
        elif activos:
            inicio = (_("Sin escala"), _("Arranca sola"), "mal")
        else:
            inicio = (_("No arranca sola"), _("Sin arranque automático"), "")
        if lanzador.origen == "nuevo":
            copia = (_("Nuevo"), _("Resizer lo creará al guardar"), "")
        elif escala_puesta:
            copia = (_("Copia de Resizer"),
                     _("El original no se toca") if lanzador.original else _("El único de esta app"), "bien")
        else:
            copia = (origen.capitalize(), _("Se guardará una copia") if lanzador.origen != "usuario"
                     else _("Con copia de seguridad al guardar"), "")
        caja.append(fichas([
            (_("Tipo detectado"), nombre_tipo(det), det.motivo, ""),
            (_("Método"), _("Automático") if det.metodo else _("Ninguno"), admite, ""),
            (_("Lanzador"),) + copia,
            (_("Inicio de sesión"),) + inicio,
        ]))

        # Ajuste
        grupo_ajuste = Adw.PreferencesGroup(title=_("Ajuste"),
                                            description="" if det.consejo
                                            else _("Elige el tamaño y pulsa «Guardar»."))
        if lanzador.origen == "nuevo":
            nombre = Adw.EntryRow(title=_("Nombre en el menú"))
            nombre.set_text(lanzador.nombre)
            nombre.connect("changed", self._cambiar_nombre)
            grupo_ajuste.add(nombre)
        inicial = ESCALA_INICIAL
        if lanzador.escala_resizer:
            try:
                inicial = float(lanzador.escala_resizer)
            except ValueError:
                pass
        elif solo_enteras or (det.tipo == "gtk" and not det.version):
            # Con 1,25, el botón «Guardar» saldría desactivado o, si no se sabe la versión
            # de GTK, la escala podría no hacer nada (v1.0).
            inicial = 2.0
        self.escala = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,
                                               ESCALA_MINIMA, ESCALA_MAXIMA, PASO_ESCALA)
        self.escala.set_draw_value(False)
        self.escala.set_hexpand(True)
        self.escala.set_size_request(120, -1)
        self.escala.set_valign(Gtk.Align.CENTER)
        self.escala.update_property([Gtk.AccessibleProperty.LABEL], [_("Escala")])
        # La rueda del ratón mueve la página, no la escala.
        for control in list(self.escala.observe_controllers()):
            if isinstance(control, Gtk.EventControllerScroll):
                control.set_propagation_phase(Gtk.PropagationPhase.NONE)
        self.valor_escala = Gtk.Label(css_classes=["valor"], width_chars=5, xalign=1)
        self.escala.set_value(inicial)
        self.escala.connect("change-value", self._al_mover_escala)
        self.escala.connect("value-changed", lambda *_: self._recalcular())
        fila_escala = Adw.ActionRow(title=_("Escala"), subtitle=_("De 1 a 3"))
        fila_escala.add_suffix(self.escala)
        fila_escala.add_suffix(self.valor_escala)
        grupo_ajuste.add(fila_escala)

        automatico = _("Automático ({metodo})").format(metodo=NOMBRE_METODO[det.metodo]) \
            if det.metodo else _("Automático (no disponible)")
        opciones = Gtk.StringList.new([automatico] + [
            _("A mano: {metodo}").format(metodo=NOMBRE_METODO[m]) for m in METODOS_MANUALES])
        self.metodo = fila_desplegable(title=_("Método"), model=opciones)
        self.metodo.set_subtitle(_("El automático sale del tipo detectado"))
        # v1.0: si la copia se hizo con un método elegido a mano, se conserva.
        puesto = metodo_puesto(lanzador.exec) if lanzador.escala_resizer else ""
        if puesto != det.metodo and puesto in METODOS_MANUALES:
            self.metodo.set_selected(METODOS_MANUALES.index(puesto) + 1)
        self.metodo.connect("notify::selected", lambda *_: self._recalcular())
        # v0.5: arranque propio de Resizer.
        self.arranque = Adw.SwitchRow(title=_("Abrir al iniciar sesión con esta escala"))
        self.arranque.set_subtitle(_("Resizer crea su propio archivo de inicio automático. Úsalo si la "
                                     "app quita la escala de su propio arranque (pasa con pCloud): "
                                     "desactiva antes el arranque en los ajustes de la app."))
        self.arranque.set_active(self.propio is not None)
        self.arranque.connect("notify::active", lambda *_: self._recalcular())
        grupo_ajuste.add(self.metodo)
        grupo_ajuste.add(self.arranque)
        caja.append(grupo_ajuste)

        # Resultado
        self.caja_avisos = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        caja.append(self.caja_avisos)
        grupo_resultado = Adw.PreferencesGroup(title=_("Cómo quedaría el lanzador"))
        self.caja_resultado = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["card"])
        grupo_resultado.add(self.caja_resultado)
        caja.append(grupo_resultado)
        caja.append(self._grupo_detalles(lanzador, det, ajuste))

        # Guardar
        self.boton = Gtk.Button(label=_("Guardar"), halign=Gtk.Align.CENTER,
                                css_classes=["suggested-action", "pill"])
        self.boton.connect("clicked", self._al_guardar)
        caja.append(self.boton)
        self._recalcular()

    def _grupo_detalles(self, lanzador, det, ajuste):
        """Archivos que intervienen, en un desplegable (v0.8; antes, el grupo «App»)."""
        detalles = Adw.ExpanderRow(title=_("Detalles"), subtitle=_("Archivos y motivo de la detección"))
        detalles.add_row(self._fila_info(_("Tipo detectado"), nombre_tipo(det), det.motivo))
        if lanzador.origen == "nuevo":
            detalles.add_row(self._fila_info(_("Programa"), anfitrion.mostrar(lanzador.ruta),
                                             _("No tiene lanzador: Resizer creará uno nuevo.")))
        elif lanzador.origen == "externo":
            detalles.add_row(self._fila_info(_("Lanzador elegido a mano"),
                                             anfitrion.mostrar(lanzador.ruta),
                                             _("No está en las carpetas de lanzadores: la copia "
                                               "hará que salga en tu menú.")))
        else:
            detalles.add_row(self._fila_info(
                _("Lanzador que manda ahora"),
                f"{anfitrion.mostrar(lanzador.ruta)}  "
                f"[{NOMBRE_ORIGEN.get(lanzador.origen, lanzador.origen)}]"))
        if lanzador.original:
            detalles.add_row(self._fila_info(
                _("Tapa al lanzador"),
                f"{anfitrion.mostrar(lanzador.original.ruta)}  "
                f"[{NOMBRE_ORIGEN.get(lanzador.original.origen, lanzador.original.origen)}]"))
        if lanzador.escala_resizer:
            texto_ajuste = _("Copia hecha por Resizer, escala {escala}").format(
                escala=coma(lanzador.escala_resizer))
        elif ajuste:
            texto_ajuste = _("{ajuste} (no lo puso Resizer)").format(ajuste=ajuste)
        else:
            texto_ajuste = _("Ninguno")
        detalles.add_row(self._fila_info(_("Ajuste de escala actual"), texto_ajuste))
        if self.propio is not None:
            detalles.add_row(self._fila_info(
                _("Arranque con escala de Resizer"),
                f"{anfitrion.mostrar(self.propio.ruta)}  "
                f"[{coma(self.propio.escala_resizer or '?')}]"))
        servicio = servicio_propio(lanzador)
        if servicio:
            detalles.add_row(self._fila_info(_("Servicio de la app con escala"),
                                             anfitrion.mostrar(servicio)))
        for entrada in self.inicios:
            if entrada.escala_resizer:
                estado = _("con escala {escala} (puesta por Resizer)").format(
                    escala=coma(entrada.escala_resizer))
            elif not inicio_activo(entrada):
                estado = _("desactivado: no se toca")
            else:
                estado = _("sin escala")
            detalles.add_row(self._fila_info(
                _("Arranca sola al iniciar sesión"),
                f"{anfitrion.mostrar(entrada.ruta)}  [{estado}]",
                _("Al guardar, la escala se pone también aquí, salvo que actives «Abrir al iniciar "
                  "sesión con esta escala».") if inicio_activo(entrada) else ""))
        grupo = Adw.PreferencesGroup()
        grupo.add(detalles)
        return grupo

    def _al_mover_escala(self, escala, _tipo, valor):
        """La barra salta de 0,05 en 0,05."""
        escala.set_value(round(min(ESCALA_MAXIMA, max(ESCALA_MINIMA, valor)) / PASO_ESCALA) * PASO_ESCALA)
        return True

    @staticmethod
    def _fila_info(titulo, valor, explicacion=""):
        fila = Adw.ActionRow(use_markup=False)
        fila.set_title(titulo)
        fila.set_subtitle(valor + (("\n" + explicacion) if explicacion else ""))
        fila.set_subtitle_selectable(True)
        fila.add_css_class("property")
        return fila

    def _metodo_elegido(self):
        det = self.detecciones[self.actual.id]
        posicion = self.metodo.get_selected()
        if posicion == 0 or posicion == Gtk.INVALID_LIST_POSITION:
            return det.metodo, det
        return METODOS_MANUALES[posicion - 1], det

    def _recalcular(self):
        if self.actual is None:
            return
        escala = round(self.escala.get_value(), 2)
        self.valor_escala.set_label(coma(formato_escala(escala)))
        metodo, det = self._metodo_elegido()
        self.propuesta = generar_copia(self.actual, escala, metodo, det.version)
        p = self.propuesta
        # v0.5: con el arranque propio no se tocan los archivos de inicio de la app.
        activos = [e for e in self.inicios if inicio_activo(e)]
        propio_activo = self.arranque.get_active()
        self.propuesta_propio = None
        if propio_activo and p.texto:
            self.propuesta_propio = generar_inicio_propio(self.actual, escala, metodo, det.version)
        # v0.9: el servicio D-Bus de la app, por si algo la abre sin su lanzador.
        self.propuesta_servicio = generar_servicio(self.actual, escala, metodo) if p.texto else None
        # v0.4: también las entradas de inicio automático que estén activas.
        self.propuestas_inicio = [] if (not p.texto or propio_activo) else [
            pi for pi in (generar_inicio(e, escala, metodo, det.version) for e in activos)
            if pi.texto]

        vaciar(self.caja_resultado)
        vaciar(self.caja_avisos)
        self._bloque_codigo(_("Línea Exec= ahora"), p.exec_antes or _("(vacía)"))
        self._bloque_codigo(_("Línea Exec= con {escala}").format(escala=coma(formato_escala(escala))),
                            p.exec_despues or _("(no se aplicaría)"),
                            p.ruta_destino if p.texto else "")
        if self.propuesta_propio is not None and self.propuesta_propio.texto:
            self._bloque_codigo(
                _("Arranque de Resizer: línea Exec= con {escala}").format(
                    escala=coma(formato_escala(escala))),
                self.propuesta_propio.exec_despues, self.propuesta_propio.ruta_destino)
        for pi in self.propuestas_inicio:
            self._bloque_codigo(
                _("Inicio automático: línea Exec= con {escala}").format(
                    escala=coma(formato_escala(escala))),
                pi.exec_despues, pi.ruta_destino)

        if self.propuesta_servicio is not None:
            self._bloque_codigo(
                _("Servicio de la app: línea Exec= con {escala}").format(
                    escala=coma(formato_escala(escala))),
                self.propuesta_servicio.exec_despues, self.propuesta_servicio.ruta_destino)

        avisos = list(p.avisos) if metodo else []   # sin método, ya lo dice el cuadro de estado
        if propio_activo and activos:
            avisos.append(_("La app también tiene su propio arranque ({rutas}). Desactívalo en "
                            "los ajustes de la app para que no arranque dos veces, una sin "
                            "escala.").format(
                rutas=", ".join(anfitrion.mostrar(e.ruta) for e in activos)))
        elif not propio_activo and self.propio is not None:
            avisos.append(_("Al guardar, el arranque con escala de Resizer irá a la papelera."))
        elif activos:
            avisos.append(_("Algunas apps, como pCloud, reescriben su archivo de inicio al "
                            "arrancar y quitan la escala. Si te pasa, desactiva su arranque "
                            "en los ajustes de la app y activa «Abrir al iniciar sesión con "
                            "esta escala»."))
        for aviso in avisos:
            self.caja_avisos.append(Gtk.Label(label=aviso, xalign=0, wrap=True, css_classes=["aviso"]))
        self.caja_avisos.set_visible(bool(avisos))
        # v1.0: si la app ya no está, no hay nada que guardar.
        self.boton.set_sensitive(bool(p.texto) and estado_copia(self.actual) != "falta")

    def _bloque_codigo(self, titulo, linea, destino=""):
        """Una línea Exec= con su título y, si se va a guardar, dónde."""
        if self.caja_resultado.get_first_child() is not None:
            self.caja_resultado.append(Gtk.Separator())
        caja = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["codigo"])
        caja.append(Gtk.Label(label=titulo, xalign=0, wrap=True, css_classes=["dim-label", "caption"]))
        caja.append(etiqueta_codigo(linea))
        if destino:
            etiqueta = Gtk.Label(label=_("Se guardaría en: {ruta}").format(ruta=anfitrion.mostrar(destino)),
                                 xalign=0, wrap=True, selectable=True, css_classes=["dim-label", "caption"])
            etiqueta.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
            caja.append(etiqueta)
        self.caja_resultado.append(caja)

    # ------------------------------------------------------------------
    # Guardar
    # ------------------------------------------------------------------

    def _al_guardar(self, _boton):
        p = self.propuesta
        if p is None or not p.texto:
            return
        lanzador = self.actual
        self.servicio_a_guardar = self.propuesta_servicio
        sobrescribe_ajena = os.path.exists(p.ruta_destino) and not (
            lanzador.origen == "usuario" and lanzador.escala_resizer)
        inicios = list(self.propuestas_inicio)
        inicio_ajeno = [pi for pi in inicios if not pi.lanzador.escala_resizer]
        # v0.5: el arranque propio se guarda con los demás; si se ha desactivado, a la papelera.
        if self.propuesta_propio is not None and self.propuesta_propio.texto:
            inicios.append(self.propuesta_propio)
        elif self.propio is not None and not self.arranque.get_active():
            inicios.append(preparar_quitar_propio(self.propio))
        if not sobrescribe_ajena and not inicio_ajeno:
            self._guardar(p, inicios)
            return
        # v0.2.4: antes de sustituir, Resizer guarda una copia de seguridad exacta.
        respaldo = _("Antes, Resizer guardará una copia de seguridad exacta en\n{carpeta}\n"
                     "y «Quitar ajuste» lo dejará como estaba.").format(
            carpeta=anfitrion.mostrar(CARPETA_RESPALDOS))
        destino = anfitrion.mostrar(p.ruta_destino)
        # v0.4: aviso del inicio automático.
        texto_inicio = ""
        if inicio_ajeno:
            texto_inicio = "\n\n" + _("Esta app arranca sola al iniciar sesión. La escala se pondrá "
                                       "también en\n{rutas}\ndespués de guardar su copia de seguridad, y "
                                       "«Quitar ajuste» también lo dejará como estaba.").format(
                rutas="\n".join(anfitrion.mostrar(pi.ruta_destino) for pi in inicio_ajeno))
        if not sobrescribe_ajena:
            dialogo = Adw.AlertDialog(
                heading=_("La app arranca sola al iniciar sesión"),
                body=_("La copia del menú se guarda en\n{ruta}").format(ruta=destino) + texto_inicio,
            )
        elif lanzador.origen in ("nuevo", "externo"):
            dialogo = Adw.AlertDialog(
                heading=_("Ya hay un lanzador con ese nombre"),
                body=_("Ya existe\n{ruta}\nSi sigues, se sustituye por el nuevo.").format(ruta=destino)
                + " " + respaldo,
            )
        elif lanzador.original:
            dialogo = Adw.AlertDialog(
                heading=_("Esta copia no la hizo Resizer"),
                body=_("Ya hay un lanzador en\n{ruta}\nque no lleva la marca de Resizer. Si sigues, "
                       "se sustituye por la copia nueva. El lanzador del sistema ({sistema}) "
                       "no se toca.").format(ruta=destino,
                                             sistema=anfitrion.mostrar(lanzador.original.ruta))
                + " " + respaldo,
            )
        else:
            dialogo = Adw.AlertDialog(
                heading=_("Este es el lanzador original"),
                body=_("{ruta}\nes el único lanzador de esta app: no hay otro del sistema detrás. "
                       "Si sigues, Resizer lo sustituye por la versión con escala.").format(ruta=destino)
                + " " + respaldo,
            )
        if sobrescribe_ajena and texto_inicio:
            dialogo.set_body(dialogo.get_body() + texto_inicio)
        dialogo.add_response("cancelar", _("Cancelar"))
        dialogo.add_response("sustituir", _("Guardar copia y sustituir"))
        dialogo.set_response_appearance("sustituir", Adw.ResponseAppearance.DESTRUCTIVE)
        dialogo.set_default_response("cancelar")
        dialogo.set_close_response("cancelar")
        dialogo.connect("response", lambda _d, r: r == "sustituir" and self._guardar(p, inicios))
        dialogo.present(self)

    def _guardar(self, p, inicios=()):
        try:
            ruta = guardar_copia(p)
            with open(ruta, encoding="utf-8") as f:
                comprobado = f.read() == p.texto
        except (OSError, ValueError) as error:
            self._toast(_("No se ha podido guardar: {error}").format(error=error))
            return
        # v0.4: después, las entradas de inicio automático.
        fallo_inicio = ""
        for pi in inicios:
            try:
                if isinstance(pi, Quitar):
                    self._ejecutar_quitar(pi)   # v0.5: arranque propio desactivado
                    continue
                ruta_inicio = guardar_copia(pi, prefijo_respaldo="inicio-")
                with open(ruta_inicio, encoding="utf-8") as f:
                    if f.read() != pi.texto:
                        comprobado = False
            except (GLib.Error, OSError, ValueError) as error:
                fallo_inicio = _("No se ha podido poner la escala en el inicio automático: "
                                 "{error}").format(error=error)
        # v0.9: por último, la copia del servicio D-Bus.
        fallo_servicio = ""
        if self.servicio_a_guardar is not None:
            try:
                guardar_copia(self.servicio_a_guardar)
            except (OSError, ValueError) as error:
                fallo_servicio = _("Guardado, pero no se ha podido poner la escala en el servicio de "
                                   "la app: {error}").format(error=error)
        if fallo_inicio or fallo_servicio:
            self._toast(fallo_inicio or fallo_servicio)
        elif not comprobado:
            self._toast(_("Guardado, pero al leerlo no coincide con lo previsto."))
        elif any(not isinstance(pi, Quitar) for pi in inicios):
            self._toast(_("Guardado, también en el inicio automático. Si la app ya está abierta "
                          "(por ejemplo, en la bandeja), ciérrala del todo y vuelve a abrirla."))
        else:
            self._toast(_("Guardado en {ruta}").format(ruta=anfitrion.mostrar(ruta)))
        self._releer(p.lanzador.id)

    def _al_quitar(self, _boton):
        try:
            plan, planes_inicio, plan_servicio = planes_quitar(self.actual)
        except ValueError as error:
            self._toast(str(error))
            return
        texto = plan.explicacion
        for q in planes_inicio:
            texto += "\n\n" + _("Inicio automático: {explicacion}").format(explicacion=q.explicacion)
        if plan_servicio is not None:
            texto += "\n\n" + plan_servicio.explicacion
        dialogo = Adw.AlertDialog(
            heading=_("¿Quitar el ajuste de escala?"),
            body=texto + "\n\n" + _("Puede que tengas que cerrar sesión, o reiniciar el "
                                       "equipo, para que el menú de aplicaciones lo note."))
        dialogo.add_response("cancelar", _("Cancelar"))
        dialogo.add_response("quitar", _("Quitar ajuste"))
        dialogo.set_response_appearance("quitar", Adw.ResponseAppearance.DESTRUCTIVE)
        dialogo.set_default_response("cancelar")
        dialogo.set_close_response("cancelar")
        dialogo.connect("response", lambda _d, r: r == "quitar" and self._quitar(
            plan, planes_inicio, plan_servicio))
        dialogo.present(self)

    def _quitar(self, plan, planes_inicio=(), plan_servicio=None):
        try:
            mensaje = self._ejecutar_quitar(plan)
            for q in planes_inicio:
                self._ejecutar_quitar(q)
            if plan_servicio is not None:
                self._ejecutar_quitar(plan_servicio)
        except (GLib.Error, OSError, ValueError) as error:
            # Si la papelera falla, no se borra de otra forma.
            self._toast(_("No se ha podido quitar el ajuste: {error}").format(error=error))
            self._releer(plan.lanzador.id)
            return
        if planes_inicio:
            mensaje += ". " + _("También en el inicio automático")
        self._toast(mensaje + ". " + _("Si el menú no lo nota, cierra sesión y vuelve a entrar, o reinicia el equipo."))
        self._releer(plan.lanzador.id)

    # ------------------------------------------------------------------
    # Quitar todos los ajustes (v1.0)
    # ------------------------------------------------------------------

    def _al_quitar_todo(self, _boton):
        grupos, errores = planes_quitar_todo()
        creados = [nombre for nombre, planes in grupos if any(
            l.strip() == "X-Resizer-Creado=true" for l in planes[0].lanzador.lineas)
            and not es_inicio_propio(planes[0].lanzador) and planes[0].accion == "papelera"]
        texto = _("Estas apps volverán a abrirse como antes de usar Resizer:\n{apps}").format(
            apps=", ".join(nombre for nombre, _p in grupos)) if grupos else ""
        partes = [texto] if texto else []
        if grupos:
            partes.append(_("Las copias de Resizer irán a la papelera y volverán los lanzadores que tenían "
                            "copia de seguridad."))
        if creados:
            partes.append(_("Dejarán de salir en el menú, porque su lanzador lo creó Resizer: {apps}. Los "
                            "programas no se tocan.").format(apps=", ".join(creados)))
        if errores:
            partes.append(_("No se pueden quitar: {apps}").format(
                apps="; ".join(f"{nombre} ({error})" for nombre, error in errores)))
        dialogo = Adw.AlertDialog(heading=_("¿Quitar todos los ajustes?"), body="\n\n".join(partes))
        dialogo.add_response("cancelar", _("Cancelar"))
        dialogo.set_default_response("cancelar")
        dialogo.set_close_response("cancelar")
        if grupos:
            dialogo.add_response("quitar", _("Quitar todos"))
            dialogo.set_response_appearance("quitar", Adw.ResponseAppearance.DESTRUCTIVE)
        dialogo.connect("response", lambda _d, r: r == "quitar" and self._quitar_todo(grupos))
        dialogo.present(self)

    def _quitar_todo(self, grupos):
        hechas, fallos = 0, []
        for nombre, planes in grupos:
            try:
                for plan in planes:
                    self._ejecutar_quitar(plan)
                hechas += 1
            except (GLib.Error, OSError, ValueError) as error:
                fallos.append(f"{nombre} ({error})")   # se sigue con las demás
        self._volver_a_buscar()
        if fallos:
            self._toast(_("Ajustes quitados: {n}. No se ha podido con: {apps}").format(
                n=hechas, apps="; ".join(fallos)))
        else:
            self._toast(_("Ajustes quitados: {n}. Si el menú no lo nota, cierra sesión y vuelve a "
                          "entrar, o reinicia el equipo.").format(n=hechas))

    @staticmethod
    def _ejecutar_quitar(plan):
        """Hace lo que dice el plan de preparar_quitar y devuelve el mensaje (v0.4)."""
        if plan.accion == "papelera":
            if anfitrion.EN_FLATPAK:
                # Dentro de Flatpak, la papelera de GIO falló (v0.2.1).
                enviar_a_papelera(plan.ruta, os.path.join(GLib.get_user_data_dir(), "Trash"))
            else:
                Gio.File.new_for_path(plan.ruta).trash(None)
            mensaje = _("Copia enviada a la papelera")
        elif plan.accion == "restaurar":
            # v0.2.4: la copia de Resizer a la papelera y vuelve el lanzador de antes.
            if anfitrion.EN_FLATPAK:
                enviar_a_papelera(plan.ruta, os.path.join(GLib.get_user_data_dir(), "Trash"))
            else:
                Gio.File.new_for_path(plan.ruta).trash(None)
            restaurar_respaldo(plan)
            mensaje = _("Lanzador de antes restaurado; la copia de Resizer está en la papelera")
        else:
            reescribir_sin_escala(plan)
            mensaje = _("Lanzador reescrito sin escala")
        return mensaje

    def _releer(self, id_app):
        """Vuelve a leer los lanzadores para que la lista refleje la copia nueva."""
        nuevo = next((l for l in buscar_lanzadores() if l.id == id_app), None)
        fila = self.filas.get(id_app)
        if fila is None:
            return
        if nuevo is None:
            # v0.2.4: el lanzador ya no existe (p. ej., uno creado por Resizer que se
            # ha mandado a la papelera): se quita su fila para no volver a guardarlo.
            self.lista.remove(fila)
            del self.filas[id_app]
            self.detecciones.pop(id_app, None)
            self._ir_al_inicio()
            return
        fila.lanzador = nuevo
        fila.actualizar(self.detecciones.get(id_app))
        self._reordenar()
        self._mostrar(nuevo)

    def _toast(self, texto):
        self.avisos_toast.add_toast(Adw.Toast(title=texto, timeout=6, use_markup=False))


class Resizer(Adw.Application):
    def __init__(self):
        # Dentro de Flatpak, el identificador es el de la app (FLATPAK_ID).
        super().__init__(application_id=os.environ.get("FLATPAK_ID"))

    def do_startup(self):
        Adw.Application.do_startup(self)
        # v0.8: siempre oscura, con el estilo de AE-5 Control (decisión del usuario).
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        hojas = ["estilo.css"]
        if (Adw.get_major_version(), Adw.get_minor_version()) >= (1, 6):
            hojas.append("estilo-variables.css")
        for hoja in hojas:
            estilo = Gtk.CssProvider()
            estilo.load_from_path(os.path.join(AQUI, hoja))
            Gtk.StyleContext.add_provider_for_display(
                Gdk.Display.get_default(), estilo, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        acerca = Gio.SimpleAction.new("acerca", None)
        acerca.connect("activate", self._acerca)
        self.add_action(acerca)
        if anfitrion.EN_FLATPAK:
            # Iconos de las apps del PC, que el sandbox no ve por sí solo (v0.2).
            tema = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
            for carpeta in (anfitrion.local("/usr/share/icons"),
                            anfitrion.local("/usr/share/pixmaps"),
                            os.path.expanduser("~/.local/share/icons"),
                            os.path.expanduser("~/.local/share/flatpak/exports/share/icons"),
                            "/var/lib/flatpak/exports/share/icons",
                            "/var/lib/snapd/desktop/icons"):
                if os.path.isdir(carpeta):
                    tema.add_search_path(carpeta)

    def _acerca(self, *_a):
        Adw.AboutDialog(
            application_name="Resizer", application_icon="io.github.lordgault.Resizer",
            version=VERSION, developer_name="Patrick",
            comments=_("Agranda las apps una a una, desde su lanzador.\nEl código, las traducciones, "
                       "el icono y la documentación los ha escrito Claude, una IA de Anthropic, "
                       "siguiendo las indicaciones de Patrick."),
            license_type=Gtk.License.GPL_3_0, website="https://github.com/lordgault/Resizer",
            issue_url="https://github.com/lordgault/Resizer/issues",
        ).present(self.props.active_window)

    def do_activate(self):
        ventana = self.props.active_window or Ventana(self)
        ventana.present()


if __name__ == "__main__":
    sys.exit(Resizer().run(sys.argv))
