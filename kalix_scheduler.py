import time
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
            # Si nunca se fijó el día, se toma el de creación como cualquiera.
            return tarea["dia_semana"] < 0 or dia_actual == tarea["dia_semana"]
        # 'una_vez' y 'diaria' aplican cualquier día
        return True

    def _debe_dispararse(self, tarea, ahora, horas_validas):
        """Reúne las tres condiciones: hora correcta, día correcto y no repetida hoy."""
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
    def run(self):
        print("[KALIX SCHEDULER] ⏱️ Reloj interno en línea. Vigilando la línea temporal...")

        while self._is_running:
            try:
                ahora = datetime.now()
                hoy = ahora.strftime("%Y-%m-%d")
                horas_validas = self._horas_validas(ahora)

                for tarea in self.db.obtener_tareas_programadas():
                    if not self._debe_dispararse(tarea, ahora, horas_validas):
                        continue

                    print(
                        f"[KALIX SCHEDULER] ⚡ ¡Convergencia Temporal! "
                        f"Son las {ahora.strftime('%H:%M')}. Ejecutando: {tarea['descripcion']}"
                    )

                    # 1. Disparamos hacia el Córtex (kalix_neural.py)
                    self.tarea_lista_signal.emit(tarea["comando"], tarea["descripcion"], tarea["id"])

                    # 2. Marcamos que ya corrió hoy (vale para todas las recurrencias)
                    self.db.registrar_ejecucion(tarea["id"], hoy)

                    # 3. Solo las de una vez se archivan; las recurrentes siguen vivas
                    if tarea["repeticion"] == "una_vez":
                        self.db.marcar_tarea_completada(tarea["id"])

                    self.db.registrar_evento(
                        "TAREA_AUTO",
                        f"Ejecutada a las {ahora.strftime('%H:%M')} ({tarea['repeticion']}): {tarea['descripcion']}"
                    )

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
