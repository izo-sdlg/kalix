"""Controles de Spotify Connect en las preferencias de la isla."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from .isla import Choice, button, label
from .spotify_connect import RETORNO


class PanelDispositivos(QWidget):
    def __init__(self, conexion, ajustes):
        super().__init__()
        self.setStyleSheet("background: transparent;")
        self.conexion = conexion
        self.ajustes = ajustes
        caja = QVBoxLayout(self)
        caja.setContentsMargins(0, 4, 0, 0)
        caja.setSpacing(8)
        self.guia = label(f"Registra esta dirección de retorno en tu app de Spotify for Developers:\n{RETORNO}", "muted")
        self.guia.setWordWrap(True)
        self.guia.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        caja.addWidget(self.guia)
        self.client_id = QLineEdit()
        self.client_id.setAccessibleName("Client ID de Spotify")
        self.client_id.setPlaceholderText("Client ID de tu aplicación de Spotify")
        if ajustes is not None:
            self.client_id.setText(ajustes.value("spotify/client_id", "", type=str))
        caja.addWidget(self.client_id)
        self.conectar = button("Conectar Spotify", self._conectar)
        self.conectar.setProperty("primario", True)
        caja.addWidget(self.conectar)
        self.lista = Choice()
        self.lista.setAccessibleName("Dispositivos de Spotify Connect")
        self.lista.setMinimumContentsLength(15)
        self.lista.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        caja.addWidget(self.lista)
        fila = QHBoxLayout()
        fila.setSpacing(6)
        self.actualizar = button("Actualizar", lambda: conexion.consultar())
        self.transferir = button("Transferir ahora", lambda: conexion.consultar(destino=self.lista.currentData()))
        self.transferir.setProperty("primario", True)
        self.desconectar = button("Desconectar", conexion.desconectar)
        self.desconectar.setProperty("peligro", True)
        fila.addWidget(self.actualizar)
        fila.addWidget(self.transferir)
        fila.addWidget(self.desconectar)
        caja.addLayout(fila)
        self.estado = label("", "muted")
        self.estado.setWordWrap(True)
        caja.addWidget(self.estado)
        self.lista.currentIndexChanged.connect(self._seleccion)
        conexion.cambiado.connect(self.reflejar)
        self.reflejar()

    def _conectar(self):
        if self.conexion.ocupado:
            self.conexion.cancelar.set()
            return
        identificador = self.client_id.text().strip()
        if not identificador:
            self.estado.setText("Introduce el Client ID que aparece en el panel de Spotify for Developers.")
            self.client_id.setFocus()
            return
        if self.ajustes is not None:
            self.ajustes.setValue("spotify/client_id", identificador)
        self.conexion.consultar(client_id=identificador)

    def reflejar(self):
        conexion = self.conexion
        conectado = conexion.oauth is not None
        for control in (self.guia, self.client_id, self.conectar):
            control.setVisible(not conectado)
        self.client_id.setEnabled(not conexion.ocupado)
        self.conectar.setText("Cancelar conexión" if conexion.ocupado else "Conectar Spotify")
        for control in (self.lista, self.actualizar, self.transferir, self.desconectar):
            control.setVisible(conectado)
        self.actualizar.setEnabled(not conexion.ocupado)
        self.desconectar.setEnabled(not conexion.ocupado)
        self.lista.setEnabled(not conexion.ocupado and bool(conexion.dispositivos))
        activo = ""
        if not conexion.ocupado:
            self.lista.clear()
            for dispositivo in conexion.dispositivos:
                nombre = dispositivo.get("name") or "Dispositivo sin nombre"
                identificador = dispositivo.get("id")
                disponible = bool(identificador) and not dispositivo.get("is_restricted")
                if dispositivo.get("is_active"):
                    activo = nombre
                    nombre += " · Activo"
                if not disponible:
                    nombre += " · No disponible"
                self.lista.addItem(nombre, identificador)
                indice = self.lista.count() - 1
                self.lista.model().item(indice).setEnabled(disponible)
                if dispositivo.get("is_active"):
                    self.lista.setCurrentIndex(indice)
        self._seleccion()
        self.estado.setText(conexion.aviso or (f"Dispositivo activo: {activo}" if activo else
                            "Elige un dispositivo para transferir la reproducción." if conectado else
                            "Conecta Spotify una vez. Kalix guardará el acceso protegido en Windows."))

    def _seleccion(self):
        seleccionado = self.lista.currentData()
        permitido = any(d.get("id") == seleccionado and not d.get("is_restricted") and not d.get("is_active")
                        for d in self.conexion.dispositivos)
        self.transferir.setEnabled(bool(seleccionado) and permitido and not self.conexion.ocupado)

    def cerrar(self):
        if self.conexion.ocupado and self.conexion.oauth is None:
            self.conexion.cancelar.set()
