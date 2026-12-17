"""Ventana de Resizer (prototipo 0.1, 11-12-2026).

GTK 4 + libadwaita. Usa la parte sin ventana (lanzadores.py y deteccion.py),
que tiene que estar en la misma carpeta.

Uso (para no dejar caché de Python en la carpeta de pCloud):
  python3 -B resizer.py

Solo escribe al pulsar «Guardar» o «Quitar ajuste», y solo en
~/.local/share/applications y, desde la v0.4, en ~/.config/autostart. «Quitar ajuste» manda la copia a la papelera.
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
    lanzador_para_programa, preparar_quitar, reescribir_sin_escala, restaurar_respaldo,
    generar_inicio, inicio_activo, inicio_de,
    es_inicio_propio, generar_inicio_propio, inicio_propio, lanzadores_de_inicio,
    preparar_quitar_propio, Quitar,
)

VERSION = "0.6"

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
ESCALA_INICIAL = 1.25

NOMBRE_TIPO = {
    "qt": "Qt", "electron": "Electron", "chromium": "Chromium", "gtk": "GTK",
    "java": "Java", "terminal": _("Terminal"), "desconocido": _("Desconocido"),
}
# Origen de un lanzador, tal como se enseña entre corchetes.
NOMBRE_ORIGEN = {
    "usuario": _("usuario"), "sistema": _("sistema"), "flatpak": "flatpak", "snap": "snap",
    "nuevo": _("nuevo"), "externo": _("externo"),
}
NOMBRE_METODO = {"qt": "Qt", "electron": "Electron", "gtk": "GTK", "java": "Java"}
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


def icono_de(lanzador):
    valor = lanzador.icono
    if valor and os.path.isabs(valor) and os.path.exists(anfitrion.local(valor)):
        imagen = Gtk.Image.new_from_file(anfitrion.local(valor))
    else:
        imagen = Gtk.Image.new_from_icon_name(valor or "application-x-executable")
    imagen.set_pixel_size(32)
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


class FilaApp(Adw.ActionRow):
    # Es directamente una fila de la lista: libadwaita 1.9 avisa si un AdwActionRow
    # va dentro de otra fila (visto en el PC del usuario, 11-12-2026).
    def __init__(self, lanzador):
        super().__init__(use_markup=False)
        self.lanzador = lanzador
        self.set_activatable(True)
        self.imagen = icono_de(lanzador)
        self.add_prefix(self.imagen)
        self.actualizar(None)

    def cambiar_icono(self):
        self.remove(self.imagen)
        self.imagen = icono_de(self.lanzador)
        self.add_prefix(self.imagen)

    def actualizar(self, det):
        self.set_title(self.lanzador.nombre)
        partes = [nombre_tipo(det) if det else _("detectando…")]
        if self.lanzador.escala_resizer:
            partes.append(_("ajustada a {escala}").format(escala=coma(self.lanzador.escala_resizer)))
        elif escala_actual(self.lanzador.exec):
            partes.append(_("con ajuste hecho fuera de Resizer"))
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
        self._rellenando = False

        # --- Lista de apps (izquierda) ---
        self.buscador = Gtk.SearchEntry(placeholder_text=_("Buscar app"))
        self.buscador.set_margin_start(12)
        self.buscador.set_margin_end(12)
        self.buscador.set_margin_bottom(6)
        self.buscador.connect("search-changed", lambda *_: self.lista.invalidate_filter())

        self.lista = Gtk.ListBox()
        self.lista.add_css_class("navigation-sidebar")
        self.lista.set_filter_func(self._filtro)
        self.lista.connect("row-selected", self._al_elegir)
        desplazable = Gtk.ScrolledWindow(vexpand=True)
        desplazable.set_child(self.lista)

        caja_lista = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        caja_lista.append(self.buscador)
        caja_lista.append(desplazable)
        barra_lista = Adw.ToolbarView()
        barra_lista.add_top_bar(Adw.HeaderBar())
        barra_lista.set_content(caja_lista)
        pagina_lista = Adw.NavigationPage(title="Resizer " + VERSION)
        pagina_lista.set_child(barra_lista)

        # --- Detalle (derecha) ---
        self.avisos_toast = Adw.ToastOverlay()
        self.detalle = Gtk.ScrolledWindow(vexpand=True)
        self.avisos_toast.set_child(self.detalle)
        # Botón «Inicio»: deja de mostrar la app elegida (petición del usuario, 11-12-2026).
        self.boton_inicio = Gtk.Button(tooltip_text=_("Volver al inicio de Resizer"))
        self.boton_inicio.set_child(Adw.ButtonContent(icon_name="go-home-symbolic", label=_("Inicio")))
        self.boton_inicio.connect("clicked", lambda *_: self._ir_al_inicio())
        self.boton_inicio.set_sensitive(False)
        cabecera_detalle = Adw.HeaderBar()
        cabecera_detalle.pack_start(self.boton_inicio)
        barra_detalle = Adw.ToolbarView()
        barra_detalle.add_top_bar(cabecera_detalle)
        barra_detalle.set_content(self.avisos_toast)
        self.pagina_detalle = Adw.NavigationPage(title=_("Elige una app"))
        self.pagina_detalle.set_child(barra_detalle)

        self.division = Adw.NavigationSplitView()
        self.division.set_sidebar(pagina_lista)
        self.division.set_content(self.pagina_detalle)
        self.set_content(self.division)

        # Ventana estrecha: se ve una parte cada vez.
        punto = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 640sp"))
        punto.add_setter(self.division, "collapsed", True)
        self.add_breakpoint(punto)

        self._pantalla_inicio()
        self._cargar_lista()

    # ------------------------------------------------------------------
    # Lista y detección
    # ------------------------------------------------------------------

    def _al_cerrar(self, *_):
        # get_default_size() da el último tamaño sin maximizar.
        ancho, alto = self.get_default_size()
        guardar_tamano(ancho, alto, self.is_maximized())
        return False

    def _cargar_lista(self):
        self.lanzadores = buscar_lanzadores()
        for lanzador in self.lanzadores:
            fila = FilaApp(lanzador)
            self.filas[lanzador.id] = fila
            self.lista.append(fila)
        # La detección puede tardar (lee ejecutables grandes): va en otro hilo.
        pendientes = list(self.lanzadores)
        threading.Thread(target=self._detectar_todas, args=(pendientes,), daemon=True).start()

    def _detectar_todas(self, lanzadores):
        for lanzador in lanzadores:
            if lanzador.id in self.detecciones:
                continue
            GLib.idle_add(self._detectada, lanzador.id, self._detectar_una(lanzador))

    @staticmethod
    def _detectar_una(lanzador):
        try:
            return detectar(lanzador)
        except Exception as error:  # que una app rara no pare la lista
            return Deteccion("desconocido", "", _("Error al detectar: {error}").format(error=error), "")

    def _detectada(self, id_app, det):
        self.detecciones.setdefault(id_app, det)
        fila = self.filas.get(id_app)
        if fila:
            fila.actualizar(self.detecciones[id_app])
        if self.actual and self.actual.id == id_app and self.propuesta is None:
            self._mostrar(self.actual)
        return False

    def _filtro(self, fila):
        texto = self.buscador.get_text().strip().lower()
        if not texto:
            return True
        return texto in fila.lanzador.nombre.lower() or texto in fila.lanzador.id.lower()

    def _al_elegir(self, _lista, fila):
        if fila is None:
            return
        self._mostrar(fila.lanzador)
        self.division.set_show_content(True)

    # ------------------------------------------------------------------
    # Detalle de una app
    # ------------------------------------------------------------------

    def _ir_al_inicio(self):
        self.actual = None
        self.propuesta = None
        self.lista.unselect_all()
        self.pagina_detalle.set_title(_("Elige una app"))
        self.boton_inicio.set_sensitive(False)
        self._pantalla_inicio()
        self.division.set_show_content(False)

    def _pantalla_inicio(self):
        """Pantalla inicial, con el botón «Añadir» (petición del usuario, 11-12-2026)."""
        icono = Gtk.Image.new_from_icon_name("preferences-desktop-display-symbolic")
        icono.set_pixel_size(128)
        icono.add_css_class("dim-label")
        titulo = Gtk.Label(label=_("Elige una app de la lista"), wrap=True,
                           justify=Gtk.Justification.CENTER)
        titulo.add_css_class("title-1")
        texto = Gtk.Label(label=_("Verás qué tipo de app es y cómo quedaría su lanzador."),
                          wrap=True, justify=Gtk.Justification.CENTER)
        anadir = Gtk.Button(label=_("Añadir…"), halign=Gtk.Align.CENTER)
        anadir.set_tooltip_text(_("Buscar un lanzador .desktop, un programa o una AppImage "
                                  "que no esté en la lista"))
        anadir.add_css_class("pill")
        anadir.add_css_class("suggested-action")
        anadir.set_margin_top(12)
        anadir.connect("clicked", lambda *_: self._elegir_archivo())
        explicacion = Gtk.Label(
            label=_("Para un lanzador (.desktop) que no sale en la lista, o para un programa "
                    "o AppImage sin lanzador: Resizer le creará uno nuevo en tu menú."),
            wrap=True, justify=Gtk.Justification.CENTER, max_width_chars=50)
        explicacion.add_css_class("dim-label")
        caja = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                       valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        caja.set_margin_top(24)
        caja.set_margin_bottom(24)
        caja.set_margin_start(24)
        caja.set_margin_end(24)
        for hijo in (icono, titulo, texto, anadir, explicacion):
            caja.append(hijo)
        self.detalle.set_child(caja)

    def _detalle_vacio(self, titulo, texto):
        estado = Adw.StatusPage(title=titulo, description=texto,
                                icon_name="preferences-desktop-display-symbolic")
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
        self.boton_inicio.set_sensitive(True)
        det = self.detecciones.get(lanzador.id)
        if det is None:
            self._detalle_vacio(_("Detectando el tipo de app…"),
                                _("Puede tardar unos segundos en apps grandes."))
            return

        caja = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        caja.set_margin_top(24)
        caja.set_margin_bottom(24)
        caja.set_margin_start(12)
        caja.set_margin_end(12)

        # App
        grupo_app = Adw.PreferencesGroup(title=_("App"))
        grupo_app.add(self._fila_info(_("Tipo detectado"), nombre_tipo(det), det.motivo))
        if lanzador.origen == "nuevo":
            grupo_app.add(self._fila_info(_("Programa"), anfitrion.mostrar(lanzador.ruta),
                                          _("No tiene lanzador: Resizer creará uno nuevo.")))
        elif lanzador.origen == "externo":
            grupo_app.add(self._fila_info(_("Lanzador elegido a mano"),
                                          anfitrion.mostrar(lanzador.ruta),
                                          _("No está en las carpetas de lanzadores: la copia "
                                            "hará que salga en tu menú.")))
        else:
            grupo_app.add(self._fila_info(
                _("Lanzador que manda ahora"),
                f"{anfitrion.mostrar(lanzador.ruta)}  "
                f"[{NOMBRE_ORIGEN.get(lanzador.origen, lanzador.origen)}]"))
        if lanzador.original:
            grupo_app.add(self._fila_info(
                _("Tapa al lanzador"),
                f"{anfitrion.mostrar(lanzador.original.ruta)}  "
                f"[{NOMBRE_ORIGEN.get(lanzador.original.origen, lanzador.original.origen)}]"))
        ajuste = escala_actual(lanzador.exec)
        if lanzador.escala_resizer:
            texto_ajuste = _("Copia hecha por Resizer, escala {escala}").format(
                escala=coma(lanzador.escala_resizer))
        elif ajuste:
            texto_ajuste = _("{ajuste} (no lo puso Resizer)").format(ajuste=ajuste)
        else:
            texto_ajuste = _("Ninguno")
        grupo_app.add(self._fila_info(_("Ajuste de escala actual"), texto_ajuste))
        # v0.4: la app arranca sola al iniciar sesión.
        entradas = lanzadores_de_inicio()
        # v0.5: el arranque propio de Resizer va aparte; nunca se trata como de la app.
        self.propio = inicio_propio(entradas, lanzador)
        self.inicios = [e for e in inicio_de(lanzador, entradas) if not es_inicio_propio(e)]
        if self.propio is not None:
            grupo_app.add(self._fila_info(
                _("Arranque con escala de Resizer"),
                f"{anfitrion.mostrar(self.propio.ruta)}  "
                f"[{coma(self.propio.escala_resizer or '?')}]"))
        for entrada in self.inicios:
            if entrada.escala_resizer:
                estado = _("con escala {escala} (puesta por Resizer)").format(
                    escala=coma(entrada.escala_resizer))
            elif not inicio_activo(entrada):
                estado = _("desactivado: no se toca")
            else:
                estado = _("sin escala")
            grupo_app.add(self._fila_info(
                _("Arranca sola al iniciar sesión"),
                f"{anfitrion.mostrar(entrada.ruta)}  [{estado}]",
                _("Al guardar, la escala se pone también aquí, salvo que actives «Abrir al iniciar "
                  "sesión con esta escala».") if inicio_activo(entrada) else ""))
        if lanzador.origen == "nuevo":
            nombre = Adw.EntryRow(title=_("Nombre en el menú"))
            nombre.set_text(lanzador.nombre)
            nombre.connect("changed", self._cambiar_nombre)
            grupo_app.add(nombre)
        caja.append(grupo_app)

        # Ajuste
        grupo_ajuste = Adw.PreferencesGroup(title=_("Ajuste"))
        self.escala = Adw.SpinRow.new_with_range(1.0, 3.0, 0.05)
        self.escala.set_title(_("Escala"))
        self.escala.set_digits(2)
        inicial = ESCALA_INICIAL
        if lanzador.escala_resizer:
            try:
                inicial = float(lanzador.escala_resizer)
            except ValueError:
                pass
        self.escala.set_value(inicial)
        self.escala.connect("notify::value", lambda *_: self._recalcular())
        grupo_ajuste.add(self.escala)

        automatico = _("Automático ({metodo})").format(metodo=NOMBRE_METODO[det.metodo]) \
            if det.metodo else _("Automático (no disponible)")
        opciones = Gtk.StringList.new([automatico] + [
            _("A mano: {metodo}").format(metodo=NOMBRE_METODO[m]) for m in METODOS_MANUALES])
        self.metodo = Adw.ComboRow(title=_("Método"), model=opciones)
        self.metodo.set_subtitle(_("El automático sale del tipo detectado"))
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
        self.grupo_resultado = Adw.PreferencesGroup(title=_("Cómo quedaría el lanzador"))
        caja.append(self.grupo_resultado)
        self.caja_resultado = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.grupo_resultado.add(self.caja_resultado)

        # Guardar
        self.boton = Gtk.Button(label=_("Guardar"))
        self.boton.add_css_class("suggested-action")
        self.boton.add_css_class("pill")
        self.boton.connect("clicked", self._al_guardar)
        botones = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER)
        botones.append(self.boton)
        # Solo en copias hechas por Resizer (decisión del usuario, 11-12-2026).
        if lanzador.origen == "usuario" and lanzador.escala_resizer:
            quitar = Gtk.Button(label=_("Quitar ajuste"))
            quitar.add_css_class("destructive-action")
            quitar.add_css_class("pill")
            quitar.connect("clicked", self._al_quitar)
            botones.append(quitar)
        caja.append(botones)

        clamp = Adw.Clamp(maximum_size=760)
        clamp.set_child(caja)
        self.detalle.set_child(clamp)
        self._recalcular()

    @staticmethod
    def _fila_info(titulo, valor, explicacion=""):
        fila = Adw.ActionRow(use_markup=False, title=titulo)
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
        metodo, det = self._metodo_elegido()
        self.propuesta = generar_copia(self.actual, escala, metodo, det.version)
        p = self.propuesta
        # v0.5: con el arranque propio no se tocan los archivos de inicio de la app.
        activos = [e for e in self.inicios if inicio_activo(e)]
        propio_activo = self.arranque.get_active()
        self.propuesta_propio = None
        if propio_activo and p.texto:
            self.propuesta_propio = generar_inicio_propio(self.actual, escala, metodo, det.version)
        # v0.4: también las entradas de inicio automático que estén activas.
        self.propuestas_inicio = [] if (not p.texto or propio_activo) else [
            pi for pi in (generar_inicio(e, escala, metodo, det.version) for e in activos)
            if pi.texto]

        hijo = self.caja_resultado.get_first_child()
        while hijo:
            siguiente = hijo.get_next_sibling()
            self.caja_resultado.remove(hijo)
            hijo = siguiente

        self.caja_resultado.append(self._titulo_pequeno(_("Línea Exec= ahora")))
        self.caja_resultado.append(etiqueta_codigo(p.exec_antes or _("(vacía)")))
        self.caja_resultado.append(self._titulo_pequeno(
            _("Línea Exec= con {escala}").format(escala=coma(formato_escala(escala)))))
        self.caja_resultado.append(etiqueta_codigo(p.exec_despues or _("(no se aplicaría)")))
        for aviso in p.avisos:
            etiqueta = Gtk.Label(label="⚠ " + aviso, xalign=0, wrap=True)
            etiqueta.add_css_class("warning")
            self.caja_resultado.append(etiqueta)
        destino = Gtk.Label(label=_("Se guardaría en: {ruta}").format(ruta=anfitrion.mostrar(p.ruta_destino)),
                            xalign=0, wrap=True,
                            selectable=True)
        destino.add_css_class("dim-label")
        destino.add_css_class("caption")
        self.caja_resultado.append(destino)
        if self.propuesta_propio is not None and self.propuesta_propio.texto:
            self.caja_resultado.append(self._titulo_pequeno(
                _("Arranque de Resizer: línea Exec= con {escala}").format(
                    escala=coma(formato_escala(escala)))))
            self.caja_resultado.append(etiqueta_codigo(self.propuesta_propio.exec_despues))
            otro = Gtk.Label(label=_("Se guardaría en: {ruta}").format(
                ruta=anfitrion.mostrar(self.propuesta_propio.ruta_destino)),
                xalign=0, wrap=True, selectable=True)
            otro.add_css_class("dim-label")
            otro.add_css_class("caption")
            self.caja_resultado.append(otro)
        avisos_inicio = []
        if propio_activo and activos:
            avisos_inicio.append(_("La app también tiene su propio arranque ({rutas}). Desactívalo en "
                                   "los ajustes de la app para que no arranque dos veces, una sin "
                                   "escala.").format(
                rutas=", ".join(anfitrion.mostrar(e.ruta) for e in activos)))
        elif not propio_activo and self.propio is not None:
            avisos_inicio.append(_("Al guardar, el arranque con escala de Resizer irá a la papelera."))
        elif activos:
            avisos_inicio.append(_("Algunas apps, como pCloud, reescriben su archivo de inicio al "
                                   "arrancar y quitan la escala. Si te pasa, desactiva su arranque "
                                   "en los ajustes de la app y activa «Abrir al iniciar sesión con "
                                   "esta escala»."))
        for aviso in avisos_inicio:
            etiqueta = Gtk.Label(label="⚠ " + aviso, xalign=0, wrap=True)
            etiqueta.add_css_class("warning")
            self.caja_resultado.append(etiqueta)
        for pi in self.propuestas_inicio:
            self.caja_resultado.append(self._titulo_pequeno(
                _("Inicio automático: línea Exec= con {escala}").format(
                    escala=coma(formato_escala(escala)))))
            self.caja_resultado.append(etiqueta_codigo(pi.exec_despues))
            otro = Gtk.Label(label=_("Se guardaría en: {ruta}").format(
                ruta=anfitrion.mostrar(pi.ruta_destino)), xalign=0, wrap=True, selectable=True)
            otro.add_css_class("dim-label")
            otro.add_css_class("caption")
            self.caja_resultado.append(otro)

        self.boton.set_sensitive(bool(p.texto))

    @staticmethod
    def _titulo_pequeno(texto):
        etiqueta = Gtk.Label(label=texto, xalign=0)
        etiqueta.add_css_class("heading")
        return etiqueta

    # ------------------------------------------------------------------
    # Guardar
    # ------------------------------------------------------------------

    def _al_guardar(self, _boton):
        p = self.propuesta
        if p is None or not p.texto:
            return
        lanzador = self.actual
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
        if fallo_inicio:
            self._toast(fallo_inicio)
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
            plan = preparar_quitar(self.actual)
            # v0.4: también las entradas de inicio automático con la escala de Resizer.
            entradas = lanzadores_de_inicio()
            planes_inicio = [preparar_quitar(e) for e in inicio_de(self.actual, entradas)
                             if e.escala_resizer and not es_inicio_propio(e)]
            # v0.5: el arranque propio de Resizer, a la papelera.
            propio = inicio_propio(entradas, self.actual)
            if propio is not None:
                planes_inicio.append(preparar_quitar_propio(propio))
        except ValueError as error:
            self._toast(str(error))
            return
        texto = plan.explicacion
        for q in planes_inicio:
            texto += "\n\n" + _("Inicio automático: {explicacion}").format(explicacion=q.explicacion)
        dialogo = Adw.AlertDialog(
            heading=_("¿Quitar el ajuste de escala?"),
            body=texto + "\n\n" + _("Puede que tengas que cerrar sesión, o reiniciar el "
                                       "equipo, para que el menú de aplicaciones lo note."))
        dialogo.add_response("cancelar", _("Cancelar"))
        dialogo.add_response("quitar", _("Quitar ajuste"))
        dialogo.set_response_appearance("quitar", Adw.ResponseAppearance.DESTRUCTIVE)
        dialogo.set_default_response("cancelar")
        dialogo.set_close_response("cancelar")
        dialogo.connect("response", lambda _d, r: r == "quitar" and self._quitar(plan, planes_inicio))
        dialogo.present(self)

    def _quitar(self, plan, planes_inicio=()):
        try:
            mensaje = self._ejecutar_quitar(plan)
            for q in planes_inicio:
                self._ejecutar_quitar(q)
        except (GLib.Error, OSError, ValueError) as error:
            # Si la papelera falla, no se borra de otra forma.
            self._toast(_("No se ha podido quitar el ajuste: {error}").format(error=error))
            self._releer(plan.lanzador.id)
            return
        if planes_inicio:
            mensaje += ". " + _("También en el inicio automático")
        self._toast(mensaje + ". " + _("Si el menú no lo nota, cierra sesión y vuelve a entrar, o reinicia el equipo."))
        self._releer(plan.lanzador.id)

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
        self._mostrar(nuevo)

    def _toast(self, texto):
        self.avisos_toast.add_toast(Adw.Toast(title=texto, timeout=6))


class Resizer(Adw.Application):
    def __init__(self):
        # Dentro de Flatpak, el identificador es el de la app (FLATPAK_ID).
        super().__init__(application_id=os.environ.get("FLATPAK_ID"))

    def do_startup(self):
        Adw.Application.do_startup(self)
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

    def do_activate(self):
        ventana = self.props.active_window or Ventana(self)
        ventana.present()


if __name__ == "__main__":
    sys.exit(Resizer().run(sys.argv))
