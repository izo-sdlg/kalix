"""Revisión de una solicitud concreta sin ejecutar acciones en el hilo de Qt."""
import math
import time

from PyQt6.QtCore import QSize
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QPlainTextEdit, QVBoxLayout

from .isla import Choice, button, label
from .tema import icono_vector


class PanelConfirmaciones(QFrame):
    def __init__(self, decidir):
        super().__init__()
        self.setObjectName("PanelConfirmaciones")
        self.setStyleSheet("QFrame#PanelConfirmaciones { background: transparent; border: none; }")
        self.decidir = decidir
        self.revisiones = ()
        self.en_cola = {}
        self.resultado = ""

        caja = QVBoxLayout(self)
        caja.setContentsMargins(6, 2, 6, 4)
        caja.setSpacing(10)

        encabezado = QHBoxLayout()
        encabezado.setSpacing(8)
        ico = label()
        ico.setPixmap(icono_vector("confirmaciones", "#e69f45", tam=18).pixmap(QSize(18, 18)))
        encabezado.addWidget(ico)
        self.lista = Choice()
        self.lista.setAccessibleName("Solicitud pendiente")
        self.lista.setPlaceholderText("Elige una solicitud")
        encabezado.addWidget(self.lista, 1)
        self.plazo = label("", "micro")
        self.plazo.setStyleSheet(
            "font: 600 11px 'Consolas', monospace; color: #f0c078; "
            "background: #16161e; border: 1px solid rgba(255, 255, 255, 0.09); "
            "border-radius: 9px; padding: 4px 10px;"
        )
        self.plazo.hide()
        encabezado.addWidget(self.plazo)
        caja.addLayout(encabezado)

        self.detalle = QPlainTextEdit()
        self.detalle.setReadOnly(True)
        self.detalle.setAccessibleName("Detalle de la orden")
        self.detalle.setPlaceholderText("Aquí aparecerá la orden que elijas revisar.")
        self.detalle.setStyleSheet(
            "QPlainTextEdit { background:#111116; color:#ececf2; "
            "font: 12px 'Consolas', 'Cascadia Mono', monospace; "
            "border:1px solid rgba(255,255,255,0.08); border-radius:12px; padding:11px 12px; }"
        )
        caja.addWidget(self.detalle, 1)

        pie = QHBoxLayout()
        pie.setSpacing(8)
        self.estado = label("", "muted")
        self.estado.setWordWrap(True)
        pie.addWidget(self.estado, 1)
        self.descartar = button("Descartar", lambda: self._decidir(False))
        self.descartar.setProperty("peligro", True)
        self.confirmar = button("Confirmar", lambda: self._decidir(True))
        self.confirmar.setProperty("primario", True)
        pie.addWidget(self.descartar)
        pie.addWidget(self.confirmar)
        caja.addLayout(pie)

        self.lista.currentIndexChanged.connect(self._seleccionar)
        self._seleccionar()

    def actualizar(self, revisiones):
        if revisiones != self.revisiones:
            anterior = self.seleccion()
            primera = not self.revisiones
            if anterior and anterior not in revisiones:
                if anterior.vence < time.time():
                    self.resultado = "La solicitud caducó."
                elif anterior.clave in self.en_cola.values():
                    self.resultado = "Procesando tu decisión…"
                elif not self.resultado:
                    self.resultado = "La solicitud anterior ya no está pendiente."
            self.revisiones = revisiones
            self.lista.blockSignals(True)
            self.lista.clear()
            self.lista.addItems([r.titulo for r in revisiones])
            indice = revisiones.index(anterior) if anterior in revisiones else -1
            if primera and revisiones:
                indice = 0
                self.resultado = ""
            self.lista.setCurrentIndex(indice)
            self.lista.blockSignals(False)
            self._seleccionar()
        self._estado()

    def seleccion(self):
        indice = self.lista.currentIndex()
        return self.revisiones[indice] if 0 <= indice < len(self.revisiones) else None

    def _seleccionar(self):
        revision = self.seleccion()
        if revision:
            self.resultado = ""
        contenido = revision.detalle if revision else ""
        if self.detalle.toPlainText() != contenido:
            self.detalle.setPlainText(contenido)
        self._estado()

    def _estado(self):
        revision = self.seleccion()
        segundos = max(0, math.ceil(revision.vence - time.time())) if revision else 0
        habilitado = bool(segundos and revision.clave not in self.en_cola.values())
        self.confirmar.setEnabled(habilitado)
        self.descartar.setEnabled(habilitado)
        self.lista.setEnabled(bool(self.revisiones))
        self.plazo.setText(f"Caduca en {segundos} s" if revision else "")
        self.plazo.setVisible(bool(revision))
        if revision and revision.clave in self.en_cola.values():
            texto = "Decisión en cola."
        elif revision:
            texto = "Revisa el detalle antes de confirmar."
        else:
            texto = self.resultado or ("Elige una solicitud." if self.revisiones else "Sin órdenes pendientes.")
        self.estado.setText(texto)
        self.update()

    def _decidir(self, aceptar):
        revision = self.seleccion()
        if revision and revision.clave not in self.en_cola.values() and revision.vence >= time.time():
            comando = self.decidir(revision, aceptar)
            if comando is not None:
                self.en_cola[comando.identificador] = revision.clave
        self._estado()

    def estado_comando(self, identificador, _texto, estado):
        if identificador in self.en_cola and estado in ("terminado", "fallido", "cancelado"):
            del self.en_cola[identificador]
            self.resultado = {"terminado": "Decisión atendida. Puedes ver la respuesta en Bitácora.",
                              "fallido": "La solicitud cambió, caducó o no pudo atenderse.",
                              "cancelado": "Decisión retirada de la cola."}[estado]
            self._estado()
