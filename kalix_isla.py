"""Ventana de escritorio de Kalix. Aloja los controles del núcleo en una sola isla."""
from PyQt6.QtCore import QSettings, QSize, Qt, QTimer, QVariantAnimation
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLineEdit, QMenu, QScrollArea,
    QStackedWidget, QVBoxLayout, QWidget,
)

from disenos.isla.isla import Card, Island, Preferences, button
from disenos.isla.bandeja_ui import PanelBandeja
from disenos.isla.confirmaciones_ui import PanelConfirmaciones
from disenos.isla.portapapeles_ui import PanelPortapapeles
from kalix_isla_vistas import MenuSecciones, flecha_despliegue
from kalix_paths import data_path
from kalix_settings import SettingsWindow


class IslaPrincipal(Island):
    ESPACIO = ("Conversación", "Contexto", "Encargos", "Momentos", "Rutinas")
    AJUSTES = ("Ajustes de la isla", "Ajustes de Kalix")

    def __init__(self, nucleo):
        self.nucleo = nucleo
        self.seccion = ""
        self.en_menu = False
        self.terminando = False
        self.edicion = None
        self._cambiando_desde_edicion = False
        self._preparando_vista = False
        self._extension_previa = None
        self._dialogo_materiales_pendiente = False
        settings = QSettings(data_path(".kalix-preview/preferencias-isla.ini"), QSettings.Format.IniFormat)
        super().__init__(settings, connected=True, media_enabled=True)
        self.setWindowTitle("Kalix")
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.close_button.hide()
        self.setAcceptDrops(True)
        self.navigation.insertWidget(2, self._boton_nav("Espacio", lambda: self.abrir_espacio(), "espacio"))
        self.navigation.insertWidget(3, self._boton_nav("Voz y gestos", lambda: self.abrir("Voz y gestos"), "voz"))
        escritorio = QWidget()
        escritorio.setObjectName("islaEscritorio")
        tarjetas = QHBoxLayout(escritorio)
        tarjetas.setContentsMargins(0, 0, 0, 0)
        tarjetas.setSpacing(9)
        for nombre, accion, titulo, detalle, color, fondo in (
                ("Archivos", self.elegir_archivos, "Añadir", "Materiales del encargo", "#5ec4a8", "#243e35"),
                ("Portapapeles", lambda: self.abrir("Portapapeles"), "Textos copiados", "Historial de sesión", "#9d94bb", "#353044"),
                ("Bandeja", lambda: self.abrir("Bandeja"), "Consultar", "Correo de Gmail", "#68a4df", "#243745")):
            tarjeta = Card(nombre, accion)
            tarjeta.content(titulo, detalle, color, fondo)
            tarjetas.addWidget(tarjeta, 1)
        self.page_map["Escritorio"] = self.pages.addWidget(escritorio)
        acceso = button("Escritorio", lambda: self.section("Escritorio"), icon_name="escritorio")
        acceso.setProperty("nav", True)
        acceso.setCheckable(True)
        self.nav["Escritorio"] = acceso
        self.navigation.insertWidget(1, acceso)
        self.entrada = QLineEdit()
        self.entrada.setPlaceholderText("Escribe a Kalix…")
        self.entrada.setAccessibleName("Comando para Kalix")
        self.entrada.setStyleSheet(
            "QLineEdit { background:#141419; border:1px solid rgba(255,255,255,0.09); border-radius:11px; padding:7px 12px; color:#f5f5f7; }"
            "QLineEdit:focus { border-color:rgba(255,255,255,0.28); background:#18181f; }"
        )
        self.entrada.returnPressed.connect(self.enviar)
        btn_enviar = button("Enviar", self.enviar)
        btn_enviar.setProperty("primario", True)
        composer = QHBoxLayout()
        composer.setSpacing(7)
        composer.addWidget(self.entrada, 1)
        composer.addWidget(btn_enviar)
        self.body.layout().insertLayout(self.body.layout().count() - 1, composer)

        self.trabajo = QFrame(self)
        self.trabajo.setObjectName("TrabajoIsla")
        layout = QVBoxLayout(self.trabajo)
        layout.setContentsMargins(12, 8, 12, 10)
        layout.setSpacing(8)
        cabecera = QHBoxLayout()
        cabecera.setSpacing(6)
        self.atras = button("‹  Isla", self.volver)
        self.atras.setProperty("nav", True)
        cabecera.addWidget(self.atras)
        self.selector = button("Herramientas", self.alternar_menu)
        self.selector.setToolTip("Cambiar de sección")
        self.selector.setStyleSheet("""
            QPushButton {background:#1a1a22; color:#f5f5f7; font-size:13px; font-weight:600;
                border:1px solid rgba(255,255,255,0.12); border-radius:12px; padding:4px 13px;}
            QPushButton:hover, QPushButton:focus {background:#25252f; border-color:rgba(255,255,255,0.28);}
        """)
        cabecera.addWidget(self.selector)
        self.accesos_confirmacion = []
        for fila in (self.body.layout().itemAt(0).layout(), cabecera):
            acceso = button("Revisar", lambda: self.abrir("Confirmaciones"), icon_name="confirmaciones", icon_color="#e69f45")
            acceso.setToolTip("Revisar órdenes pendientes")
            acceso.setStyleSheet(
                "QPushButton {background:rgba(230,159,69,0.16); border:1px solid rgba(230,159,69,0.42); "
                "border-radius:10px; padding:4px 10px; color:#f8cc8b; font-weight:600; font-size:12px;}"
                "QPushButton:hover {background:rgba(230,159,69,0.26);}"
            )
            acceso.hide()
            fila.insertWidget(2, acceso)
            self.accesos_confirmacion.append(acceso)
        cabecera.addWidget(self._zona_arrastre(), 1)
        btn_desc = button("Descargas", nucleo._abrir_carpeta_descargas, icon_name="descargas")
        btn_desc.setProperty("nav", True)
        cabecera.addWidget(btn_desc)
        btn_plegar = button("Plegar", lambda: self.expand(False), icon_name="plegar")
        cabecera.addWidget(btn_plegar)
        layout.addLayout(cabecera)
        self.area = QStackedWidget()
        self.area.setObjectName("AreaTrabajo")
        self.area.setStyleSheet(
            "QStackedWidget#AreaTrabajo, QStackedWidget#AreaTrabajo > QWidget "
            "{ background: transparent; border: none; }"
        )
        layout.addWidget(self.area, 1)
        self.menu_secciones = MenuSecciones(self.abrir, self.alternar_menu)
        layout.addWidget(self.menu_secciones, 1)
        self.menu_secciones.hide()
        self.trabajo.hide()
        self.paginas_trabajo = {}
        neural = nucleo.neural
        if hasattr(neural, "manos") and hasattr(self, "spotify_connect"):
            neural.manos.spotify_connect = self.spotify_connect
        self.leer_confirmaciones = getattr(neural, "confirmaciones_para_isla", None)
        self.panel_confirmaciones = PanelConfirmaciones(getattr(neural, "decidir_desde_isla", None))
        self.paginas_trabajo["Confirmaciones"] = self.panel_confirmaciones
        self.area.addWidget(self.panel_confirmaciones)
        if self.leer_confirmaciones is not None:
            neural.comando_signal.connect(self._estado_confirmacion)
        self.panel_bandeja = PanelBandeja(getattr(nucleo.neural, "google", None))
        self.paginas_trabajo["Bandeja"] = self.panel_bandeja
        self.area.addWidget(self.panel_bandeja)
        self.panel_portapapeles = PanelPortapapeles(nucleo._abrir_contexto_desde_mascota)
        self.panel_portapapeles.texto_elegido.connect(self._usar_texto_copiado)
        self.paginas_trabajo["Portapapeles"] = self.panel_portapapeles
        self.area.addWidget(self.panel_portapapeles)
        # Transferir la superficie conserva los borradores, señales y lectores existentes.
        central = nucleo.takeCentralWidget()
        self.espacio = self._alojar(central)
        self.margen_cuerpo = nucleo.cuerpo.contentsMargins()
        self.margen_espacio = nucleo.espacio.layout().contentsMargins()
        nucleo.espacio.paginas.currentChanged.connect(self._seguir_espacio)
        nucleo.espacio.extension_por_cambiar.connect(self._preparar_extension)
        nucleo.espacio.extension_cambiada.connect(self._ajustar_extension)
        self.paginas_trabajo["Bitácora"] = self._alojar(nucleo.cajon)
        hud = nucleo.overlay
        self.paginas_trabajo["Voz y gestos"] = self._alojar(hud)
        hud.set_estado(nucleo._estado_visual)
        hud.extension_por_cambiar.connect(lambda: self._preparar_extension("Voz y gestos"))
        hud.extension_cambiada.connect(lambda: self._ajustar_extension("Voz y gestos"))
        manos = hud.menu_gestos
        self.paginas_trabajo["Control de manos"] = self._alojar(manos)
        manos.extension_por_cambiar.connect(lambda: self._preparar_extension("Control de manos"))
        manos.extension_cambiada.connect(lambda: self._ajustar_extension("Control de manos"))
        manos.apertura_solicitada.connect(lambda: self.abrir("Control de manos"))
        manos.ocultar.clicked.connect(lambda: self.abrir("Voz y gestos"))
        mascota = nucleo.mascota
        self.paginas_trabajo["Mimo"] = self._alojar(mascota.barra)
        self.opacidad_hud = float(nucleo.config.get("Overlay", "opacity") or .95)
        self.mantener_encima(nucleo.config.get("Overlay", "always_on_top"))
        self.position()
        self.actualizar_opacidad()

    @staticmethod
    def _boton_nav(texto, accion, icono):
        b = button(texto, accion, icon_name=icono)
        b.setProperty("nav", True)
        return b

    def _decidir_rapido(self, revision, aceptar):
        decidir = getattr(self.nucleo.neural, "decidir_desde_isla", None)
        if decidir is not None and revision is not None:
            comando = decidir(revision, aceptar)
            if comando is not None:
                self.panel_confirmaciones.en_cola[comando.identificador] = revision.clave
            self._confirmacion_rapida = None
            self.notify("Confirmado" if aceptar else "Descartado")
            self._actualizar_confirmaciones()

    def _actualizar_confirmaciones(self):
        if self.leer_confirmaciones is None:
            return
        revisiones = self.leer_confirmaciones()
        anteriores = self.panel_confirmaciones.revisiones
        self.panel_confirmaciones.actualizar(revisiones)
        self._confirmacion_rapida = revisiones[0] if revisiones else None
        self._confirmar_rapido_cb = self._decidir_rapido if revisiones else None
        if revisiones != anteriores:
            for boton in self.accesos_confirmacion:
                boton.setText(f"Revisar ({len(revisiones)})")
            if {r.clave for r in revisiones} - {r.clave for r in anteriores} and not self.opened:
                self.notify("Confirmación pendiente")
        principal, herramientas = self.accesos_confirmacion
        principal.setVisible(bool(revisiones))
        herramientas.setVisible(bool(revisiones) and self.width() >= 480 and self.seccion != "Confirmaciones")
        self._sincronizar_muesca_plegada()

    def _estado_confirmacion(self, identificador, texto, estado):
        if identificador in self.panel_confirmaciones.en_cola:
            self._actualizar_confirmaciones()
            self.panel_confirmaciones.estado_comando(identificador, texto, estado)

    def tick_clock(self):
        super().tick_clock()
        if hasattr(self, "panel_confirmaciones"):
            self._actualizar_confirmaciones()

    def actualizar_opacidad(self):
        opacity = 1.0 if self.opened and self.seccion == "Voz y gestos" else self.nucleo.windowOpacity()
        if abs(self.windowOpacity() - opacity) >= 1 / 255:
            self.setWindowOpacity(opacity)

    def mantener_encima(self, encima):
        visible = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, bool(encima))
        if visible:
            self.show()

    def _alojar(self, widget):
        scroll = QScrollArea()
        scroll.setObjectName("ContenedorIsla")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet(
            "QScrollArea#ContenedorIsla, QScrollArea#ContenedorIsla > QWidget, "
            "QScrollArea#ContenedorIsla > QWidget > QWidget { background: transparent; border: none; }"
        )
        scroll.viewport().setAutoFillBackground(False)
        widget.setParent(scroll, Qt.WindowType.Widget)
        scroll.setWidget(widget)
        self.area.addWidget(scroll)
        widget.show()
        return scroll

    def reflejar_mimo(self, visible):
        self.nucleo.mascota.barra.reflejar_visible(visible)
        if self.seccion == "Mimo":
            self._ajustar_extension()

    def target(self):
        rect = super().target()
        if self.opened:
            area = self.anchor_screen.availableGeometry()
            size = {"Voz y gestos": (484, 548 if self.nucleo.overlay._herramientas_abiertas else 396),
                    "Ajustes de la isla": (708, 520), "Ajustes de Kalix": (804, 576),
                    "Bitácora": (628, 420), "Bandeja": (560, 320), "Portapapeles": (560, 330),
                    "Confirmaciones": (560, 330), "Demostración": (495, 200)}
            ancho, alto = size.get(self.seccion, (860, 605) if self.seccion else (595, 270))
            if self.en_menu:
                ancho, alto = 620, 420
            elif self.seccion == "Mimo":
                mascota = self.nucleo.mascota
                ancho, alto = ((406 + mascota.width(), 168 + mascota.height())
                               if self.nucleo.mimo_visible else (386, 164))
            elif self.seccion == "Control de manos":
                manos = self.nucleo.overlay.menu_gestos
                ancho = 492 if manos.diseno.currentData() == "lateral" else 576
                if manos.vistas.currentIndex() == 1:
                    alto = 478
                else:
                    alto = 568 if manos._estado != "apagado" else 318
            elif self.seccion == "Conversación":
                ancho, alto = self._tamano_conversacion(area)
            elif self.seccion == "Contexto":
                hay_respuesta = not self.nucleo.espacio.contexto_resultado.document().isEmpty()
                ancho, alto = 650, 560 if hay_respuesta else 436
            elif self.seccion == "Encargos":
                espacio = self.nucleo.espacio
                largo = espacio.ver_plan.isChecked() or espacio.ver_guardados.isChecked()
                ancho, alto = 670, 586 if largo else 472
            elif self.seccion == "Momentos":
                espacio = self.nucleo.espacio
                alto = 410 if not espacio.lectura_momento.isHidden() else 190
                alto += espacio.momentos_lista.height()
                if espacio.momentos_lista.isHidden():
                    alto = 208
                ancho = 610
            elif self.seccion == "Rutinas":
                espacio = self.nucleo.espacio
                editando = espacio.vistas_rutina.currentIndex() == 0 and espacio.eventos_lista.count() > 0
                ancho, alto = 610, 478 if editando else 360
            rect.setSize(area.size().boundedTo(QSize(ancho, alto)))
            rect.moveLeft(area.left() + (area.width() - rect.width()) // 2)
        return rect

    def _tamano_conversacion(self, area):
        espacio = self.nucleo.espacio
        detalles = espacio.ver_equipo.isChecked()
        ancho = 660 if detalles else 576
        ancho_contenido = ancho - 48
        cabecera_h = max(34, self.selector.sizeHint().height())
        barra_h = (max(36, self.nucleo.barra_titulo.sizeHint().height())
                   if detalles else 0)
        ver_equipo_h = max(32, espacio.ver_equipo.sizeHint().height())
        detalles_h = 0
        if detalles:
            detalles_h = 8 + max(
                108,
                self.nucleo.mini_maquina.sizeHint().height(),
                self.nucleo.mini_red.sizeHint().height(),
                self.nucleo.mini_atajos.sizeHint().height(),
            )
        fijo_arriba_abajo = 2 + 18 + cabecera_h + 8 + barra_h + 6 + 8 + ver_equipo_h + detalles_h + 6
        max_alto_isla = max(360, min(int(area.height() * 0.84), area.height() - 32))
        alto_disponible_escena = max(210, max_alto_isla - fijo_arriba_abajo)
        escena_h = self.nucleo.altura_conversacion_isla(
            ancho_contenido, alto_disponible=alto_disponible_escena
        )
        alto = max(296, min(max_alto_isla, fijo_arriba_abajo + escena_h))
        return ancho, alto

    def _vista_abierta(self):
        return self.trabajo if self.seccion else self.body

    def expand(self, opened, previo=None, *, direccion=0):
        if not opened:
            self._dialogo_materiales_pendiente = False
        # La captura precede a los cambios de sección. Oculta también el
        # contenedor saliente cuando el destino usa otra superficie.
        if previo is not None and not self.seccion:
            self.trabajo.hide()
        super().expand(opened, previo, direccion=direccion)
        self.actualizar_opacidad()

    def _fotograma_destino(self, vista, tamano):
        self._preparando_vista = True
        try:
            return super()._fotograma_destino(vista, tamano)
        finally:
            self._preparando_vista = False

    def settle(self):
        super().settle()
        if self._dialogo_materiales_pendiente:
            QTimer.singleShot(0, self._abrir_dialogo_materiales)

    def _enfocar_vista(self):
        if not self.seccion:
            super()._enfocar_vista()
        elif self.en_menu:
            self.menu_secciones.destinos[self.seccion].setFocus()
        else:
            self.selector.setFocus()

    def alternar_menu(self):
        previo = self._fotograma()
        self._ver_menu(not self.en_menu)
        self.expand(True, previo, direccion=-1 if self.en_menu else 1)

    def keyPressEvent(self, event):
        if self.en_menu and self.opened and event.key() == Qt.Key.Key_Escape:
            self.alternar_menu()
            event.accept()
        else:
            super().keyPressEvent(event)

    def _ver_menu(self, visible):
        if visible or self.seccion != "Encargos":
            self._dialogo_materiales_pendiente = False
        self.en_menu = visible
        self.area.setVisible(not visible)
        self.menu_secciones.setVisible(visible)
        self.menu_secciones.marcar(self.seccion)
        self.selector.setText("Herramientas" if visible else self.seccion)
        self.selector.setAccessibleName(f"Cambiar de sección · {self.selector.text()}")
        flecha_despliegue(self.selector, visible)

    def _extension_visible(self, seccion):
        return ((seccion is None or seccion == self.seccion)
                and self.opened and not self._preparando_vista and not self._arrastrando
                and not self._aterrizando and not self.en_menu
                and self.seccion in (*self.ESPACIO, "Voz y gestos", "Control de manos", "Mimo"))

    def _preparar_extension(self, seccion):
        if self.motion and self._extension_visible(seccion) and self.trabajo.isVisible():
            self._extension_previa = self._fotograma()

    def _ajustar_extension(self, seccion=None):
        if not self._extension_visible(seccion):
            return
        previo, self._extension_previa = self._extension_previa, None
        if self.seccion == "Conversación":
            self.nucleo.barra_titulo.setVisible(self.nucleo.espacio.ver_equipo.isChecked())
        destino = self.target()
        if previo is not None and not previo.isNull() and self.motion:
            self._fundir_extension(destino, previo)
        elif self.animation.state() == QVariantAnimation.State.Running and self._destino_animacion == destino:
            return
        elif self.cambio.isVisible() and not self.cambio.sobre_contenido:
            self.expand(True, self._fotograma(), direccion=self.cambio.direccion)
        elif self.motion and self.isVisible() and self.geometria_visual() != destino:
            if self.cambio.isVisible():
                self._fundir_extension(destino, self._fotograma())
            else:
                self._animar_geometria(destino, 240)
        elif self.geometria_visual() != destino or self.animation.state() == QVariantAnimation.State.Running:
            self.position()

    def _fundir_extension(self, destino, anterior):
        # Mantiene el foco y permite seguir usando los controles durante el ajuste.
        self._animar_geometria(destino, 225, fundido=(anterior, QPixmap()), sobre_contenido=True)

    def _ocultar_contenido_arrastre(self):
        super()._ocultar_contenido_arrastre()
        self.trabajo.hide()

    def enviar(self):
        texto = self.entrada.text().strip()
        if texto:
            self.entrada.clear()
            self.abrir("Conversación")
            self.nucleo.enviar_texto(texto)

    def elegir_archivos(self):
        self.abrir("Encargos")
        self._dialogo_materiales_pendiente = True
        self._abrir_dialogo_materiales()

    def _abrir_dialogo_materiales(self):
        if (not self._dialogo_materiales_pendiente
                or self.animation.state() == QVariantAnimation.State.Running):
            return
        self._dialogo_materiales_pendiente = False
        if (self.isVisible() and self.opened and self.seccion == "Encargos"
                and not self.en_menu and self.nucleo.espacio.btn_material.isEnabled()):
            self.nucleo.espacio.anadir_materiales()

    def _usar_texto_copiado(self, contenido):
        self.nucleo.espacio.incorporar_texto_copiado(contenido)
        self.abrir("Contexto")

    def dragEnterEvent(self, event):
        if not self.edicion and self.seccion != "Demostración":
            super().dragEnterEvent(event)

    def dropEvent(self, event):
        rutas = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if rutas and not self.edicion and self.seccion != "Demostración":
            self.abrir("Encargos")
            if self.nucleo.espacio.incorporar_materiales(rutas):
                event.acceptProposedAction()

    def abrir_espacio(self):
        self.abrir(self.ESPACIO[self.nucleo.espacio.paginas.currentIndex()])

    def _seguir_espacio(self, indice):
        if self.seccion in self.ESPACIO and self.seccion != self.ESPACIO[indice]:
            self._seleccionar(self.ESPACIO[indice])
            self._ajustar_extension()

    def _seleccionar(self, nombre):
        self.seccion = nombre
        self._ver_menu(False)
        compacta = nombre in self.ESPACIO
        self.nucleo.barra_titulo.setVisible(not compacta or
                                            (nombre == "Conversación" and self.nucleo.espacio.ver_equipo.isChecked()))
        if nombre == "Conversación":
            self.espacio.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.espacio.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        elif compacta:
            self.espacio.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.espacio.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        else:
            self.espacio.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            self.espacio.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        for layout, margen in ((self.nucleo.cuerpo, self.margen_cuerpo),
                               (self.nucleo.espacio.layout(), self.margen_espacio)):
            if compacta:
                layout.setContentsMargins(0, 0, 0, 0)
            else:
                layout.setContentsMargins(margen)

    def abrir(self, nombre):
        if self.seccion == "Demostración":
            return
        previo = self._fotograma()
        cambio_de_seccion = nombre != self.seccion or self.en_menu
        if self.edicion and nombre != self.seccion:
            self._cambiando_desde_edicion = True
            try:
                self.edicion.reject()
            finally:
                self._cambiando_desde_edicion = False
        self.trabajo.hide()
        self._seleccionar(nombre)
        if nombre in self.ESPACIO:
            self.nucleo.espacio.ir(self.ESPACIO.index(nombre))
            pagina = self.espacio
        elif nombre in self.AJUSTES:
            if self.edicion is None:
                dialog = Preferences(self) if nombre == self.AJUSTES[0] else SettingsWindow(self.nucleo)
                pagina = self._alojar(dialog)
                self.edicion = dialog
                dialog.finished.connect(lambda resultado: self._cerrar_edicion(dialog, pagina, resultado))
            else:
                pagina = self.area.currentWidget()
        else:
            pagina = self.paginas_trabajo[nombre]
            if nombre == "Bandeja":
                self.panel_bandeja.consultar()
            elif nombre == "Confirmaciones":
                self._actualizar_confirmaciones()
        self.area.setCurrentWidget(pagina)
        self.show()
        self.expand(True, None if previo.isNull() else previo, direccion=int(cambio_de_seccion))

    def _cerrar_edicion(self, dialog, pagina, resultado):
        previo = self._fotograma()
        self.edicion = None
        if isinstance(dialog, Preferences):
            self.finish_preferences(dialog, resultado)
        self.area.removeWidget(pagina)
        pagina.deleteLater()
        if not self.terminando and not self._cambiando_desde_edicion:
            self._seleccionar("")
            self.expand(True, previo, direccion=-1)

    def preferences(self, *, spotify=False):
        self.abrir("Ajustes de la isla")
        if spotify and isinstance(self.edicion, Preferences):
            self.edicion.nav.setCurrentRow(3)

    def volver(self):
        if self.edicion:
            self.edicion.reject()
            return
        if self.seccion == "Demostración":
            return
        previo = self._fotograma()
        self._seleccionar("")
        self.expand(True, previo, direccion=-1)

    def mostrar_grabacion(self, control):
        previo = self._fotograma()
        self._seleccionar("Demostración")
        pagina = self._alojar(control)
        self.area.setCurrentWidget(pagina)
        self.selector.setEnabled(False)
        self.atras.setEnabled(False)
        def recoger(_):
            self.seccion = ""
            self.area.removeWidget(pagina)
            pagina.deleteLater()
            self.selector.setEnabled(True)
            self.atras.setEnabled(True)
        control.finished.connect(recoger)
        self.expand(True, previo)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.addAction("Conversación", lambda: self.abrir("Conversación"))
        menu.addAction("Ajustes", self.preferences)
        menu.addAction("Apagar Kalix", self.nucleo.close_application)
        menu.exec(event.globalPos())

    def closeEvent(self, event):
        if self.terminando:
            super().closeEvent(event)
        else:
            event.ignore()
            self.expand(False)

    def finalizar(self):
        if not self.terminando:
            self.terminando = True
            self.cancelar_animacion_aplausos()
            self.panel_portapapeles.activar.setChecked(False)
            if self.edicion:
                self.edicion.reject()
            self.close()
