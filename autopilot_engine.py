import json
import threading
import time

import kalix_console  # noqa: F401  (blinda los print() con emoji en consolas cp1252)


class AutopilotEngine:
    """
    Piloto Automático de KALIX.
    Repite en bucle una macro ya grabada (MacroEngine), para tareas
    repetitivas dentro de juegos/emuladores: farmear, pasar pantallas de
    carga, grinding, etc. No duplica la lógica de reproducción: reutiliza
    el motor_macros que ya existe en KALIX.
    """

    def __init__(self, motor_macros, tope_seguridad=100):
        """
        tope_seguridad: máximo de ciclos cuando el usuario no indica un número.

        Antes, no decir una cantidad significaba bucle verdaderamente infinito.
        Eso es peligroso: una macro que hace clics quedaba martilleando la PC
        indefinidamente si el usuario se iba y no podía llegar al micrófono.
        Ahora hay un techo configurable desde el Panel de Control.
        """
        self.motor_macros = motor_macros
        self.tope_seguridad = int(tope_seguridad)
        self.activo = False
        self.ciclos_completados = 0
        self.macro_actual = ""
        self._hilo = None

    def iniciar(self, nombre_macro, repeticiones=None, pausa_entre_ciclos=1.0):
        """
        Arranca el bucle. repeticiones=None usa el tope de seguridad
        configurado en vez de repetir para siempre.
        """
        if self.activo:
            return False, f"El piloto automático ya está en marcha con '{self.macro_actual}'."

        resultado = self.motor_macros.db.cargar_macro(nombre_macro)
        if not resultado:
            return False, f"No encontré ninguna macro llamada '{nombre_macro}'."

        limite = int(repeticiones) if repeticiones else self.tope_seguridad
        limite = max(1, limite)

        self.activo = True
        self.ciclos_completados = 0
        self.macro_actual = nombre_macro
        self._hilo = threading.Thread(
            target=self._bucle,
            args=(nombre_macro, limite, pausa_entre_ciclos),
            daemon=True
        )
        self._hilo.start()

        detalle = f"{limite} veces" if repeticiones else f"hasta {limite} veces (tope de seguridad)"
        return True, f"Piloto automático iniciado con la macro '{nombre_macro}', {detalle}."

    def _bucle(self, nombre_macro, limite, pausa_entre_ciclos):
        try:
            # La macro se carga UNA vez, no en cada vuelta: antes se consultaba
            # SQLite en cada ciclo, lo que añadía latencia inútil a un bucle
            # que puede correr cientos de veces.
            resultado = self.motor_macros.db.cargar_macro(nombre_macro)
            if not resultado:
                return
            eventos = json.loads(resultado[0])

            while self.activo and self.ciclos_completados < limite:
                self.motor_macros._reproducir(eventos)
                self.ciclos_completados += 1

                if self.ciclos_completados >= limite:
                    break
                if self.activo:
                    time.sleep(pausa_entre_ciclos)
        except Exception as e:
            print(f"[AUTOPILOT] ⚠️ El bucle se detuvo por un error: {e}")
        finally:
            self.activo = False
            print(f"[AUTOPILOT] ⏹️ Detenido tras {self.ciclos_completados} ciclos.")

    def detener(self):
        if not self.activo:
            return "El piloto automático no está activo."
        self.activo = False
        return f"Piloto automático detenido tras {self.ciclos_completados} ciclos."

    def estado(self):
        """Reporte legible del bucle en curso."""
        if not self.activo:
            return "El piloto automático está inactivo."
        return (
            f"Piloto automático ejecutando '{self.macro_actual}'. "
            f"Ciclos completados: {self.ciclos_completados}."
        )
