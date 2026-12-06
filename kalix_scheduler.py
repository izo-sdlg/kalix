import time
import threading
from datetime import datetime

from PyQt6.QtCore import QThread, pyqtSignal

import kalix_console  # noqa: F401
from kalix_database import KalixDatabase


class KalixScheduler(QThread):
    """
    El Reloj Biológico de KALIX (FASE 5.3).

    Vigila la línea de tiempo real y dispara eventos a la hora programada.
    Soporta tareas de una sola vez y tareas recurrentes:

        una_vez    - se ejecuta y se archiva
        diaria     - todos los días
        laborables - de lunes a viernes
        semanal    - solo un día concreto de la semana
    """

    # Señal que viaja hasta kalix_neural.py: (comando, descripcion, tarea_id)
    tarea_lista_signal = pyqtSignal(str, str, int)

    INTERVALO_REVISION = 5  # segundos entre revisiones de la agenda

    def __init__(self):
        super().__init__()
        self.db = KalixDatabase()
        self._is_running = True
        self._pendientes = {}
        self._reintentos = {}
        self._lock = threading.RLock()

    # ==========================================================
    # ⏱️ LÓGICA TEMPORAL
    # ==========================================================
    @staticmethod
    def _horas_validas(ahora):
        """
        Las horas se guardan en formatos distintos según cómo se dictaron
        ("14:30", "02:30 PM", "2:30 PM"), así que comparamos contra todas
        las representaciones posibles del momento actual.
        """
        hora_24 = ahora.strftime("%H:%M")
        hora_12 = ahora.strftime("%I:%M %p")
        return {hora_24, hora_12, hora_12.lstrip("0"), hora_12.upper(), hora_12.lstrip("0").upper()}

    @staticmethod
    def _toca_hoy(tarea, ahora):
        """¿Corresponde ejecutar esta tarea en el día de hoy?"""
        repeticion = tarea["repeticion"]
        dia_actual = ahora.weekday()  # 0 = lunes ... 6 = domingo

        if repeticion == "laborables":
            return dia_actual < 5
        if repeticion == "semanal":
            dia_semana = tarea["dia_semana"]
            if dia_semana < 0:
                # Las tareas antiguas pueden conservar el valor sin día.
                # Sin una fecha válida, no se convierten en tareas diarias.
                try:
                    dia_semana = datetime.fromisoformat(
                        tarea.get("fecha_creacion") or "").weekday()
                except (TypeError, ValueError):
                    return False
            return dia_actual == dia_semana
        # 'una_vez' y 'diaria' aplican cualquier día
        return True

    def _debe_dispararse(self, tarea, ahora, horas_validas):
        """Reúne las tres condiciones: hora correcta, día correcto y no repetida hoy."""
        if tarea["id"] in getattr(self, "_pendientes", {}):
            return False
        if time.monotonic() < getattr(self, "_reintentos", {}).get(tarea["id"], 0):
            return False
        if tarea["hora"] not in horas_validas and tarea["hora"].upper() not in horas_validas:
            return False

        # Guarda anti-repetición: revisamos cada 5s, así que sin esto una
        # tarea de las 08:00 se dispararía 12 veces en ese mismo minuto.
        if tarea["ultima_ejecucion"] == ahora.strftime("%Y-%m-%d"):
            return False

        return self._toca_hoy(tarea, ahora)

    # ==========================================================
    # 🔁 BUCLE PRINCIPAL
    # ==========================================================
    def _revisar_agenda(self, ahora):
        horas_validas = self._horas_validas(ahora)
        for tarea in self.db.obtener_tareas_programadas():
            with self._lock:
                if not self._debe_dispararse(tarea, ahora, horas_validas):
                    continue
                self._pendientes[tarea["id"]] = (tarea, ahora.strftime("%Y-%m-%d"))
            self.tarea_lista_signal.emit(tarea["comando"], tarea["descripcion"], tarea["id"])

    def registrar_resultado(self, tarea_id, exito, detalle):
        """Solo una ejecución confirmada consume la tarea y su fecha."""
        with self._lock:
            pendiente = self._pendientes.get(tarea_id)
            if pendiente is None:
                return
            tarea, fecha = pendiente
            if exito:
                self.db.registrar_ejecucion(tarea_id, fecha)
                if tarea["repeticion"] == "una_vez":
                    self.db.marcar_tarea_completada(tarea_id)
            else:
                self._reintentos[tarea_id] = time.monotonic() + 30
            self.db.registrar_evento(
                "TAREA_AUTO" if exito else "TAREA_FALLIDA",
                f"{'Ejecutada' if exito else 'Pendiente tras fallo'}: {tarea['descripcion']} ({detalle})")
            self._pendientes.pop(tarea_id, None)

    def run(self):
        print("[KALIX SCHEDULER] ⏱️ Reloj interno en línea. Vigilando la línea temporal...")

        while self._is_running:
            try:
                ahora = datetime.now()
                self._revisar_agenda(ahora)

            except Exception as e:
                print(f"[KALIX SCHEDULER] ⚠️ Error en el flujo de tiempo: {str(e)}")

            # Dormimos en tramos cortos para que stop() sea inmediato en vez
            # de tener que esperar a que termine el intervalo completo.
            for _ in range(self.INTERVALO_REVISION):
                if not self._is_running:
                    break
                time.sleep(1)

    def stop(self):
        """Detiene el reloj de forma segura al apagar a KALIX."""
        self._is_running = False
        self.wait()


if __name__ == "__main__":
    import sys
    from PyQt6.QtWidgets import QApplication
    app = QApplication(sys.argv)
    scheduler = KalixScheduler()
    print("[KALIX] Módulo Scheduler listo para acoplarse al núcleo.")
