import json
import threading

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
        self.tope_seguridad = max(1, int(tope_seguridad))
        self.activo = False
        self.ciclos_completados = 0
        self.macro_actual = ""
        self._hilo = None
        self._candado = threading.Lock()
        self._cancelacion = threading.Event()

    def iniciar(self, nombre_macro, repeticiones=None, pausa_entre_ciclos=1.0):
        """
        Arranca el bucle. repeticiones=None usa el tope de seguridad
        configurado en vez de repetir para siempre.
        """
        with self._candado:
            return self._iniciar(nombre_macro, repeticiones, pausa_entre_ciclos)

    def _iniciar(self, nombre_macro, repeticiones, pausa_entre_ciclos):
        if self.activo:
            return False, f"El piloto automático ya está en marcha con '{self.macro_actual}'."
        if self._hilo is not None and self._hilo.is_alive():
            return False, "La macro anterior todavía está terminando. Espera antes de reiniciar el piloto."

        resultado = self.motor_macros.db.cargar_macro(nombre_macro)
        if not resultado:
            return False, f"No encontré ninguna macro llamada '{nombre_macro}'."

        try:
            eventos = json.loads(resultado[0])
            if not isinstance(eventos, list):
                return False, f"La macro '{nombre_macro}' contiene datos inválidos."
        except (ValueError, TypeError):
            return False, f"La macro '{nombre_macro}' contiene datos inválidos."

        if repeticiones is not None:
            try:
                limite = int(repeticiones)
            except (TypeError, ValueError):
                return False, "El número de repeticiones debe ser un entero positivo."
            if limite <= 0:
                return False, "El número de repeticiones debe ser mayor que cero."
        else:
            limite = max(1, int(self.tope_seguridad))

        try:
            pausa = max(0.0, float(pausa_entre_ciclos))
        except (TypeError, ValueError):
            pausa = 1.0

        self.activo = True
        self.ciclos_completados = 0
        self.macro_actual = nombre_macro
        self._cancelacion = threading.Event()
        self._hilo = threading.Thread(
            target=self._bucle,
            args=(nombre_macro, limite, pausa, self._cancelacion, eventos),
            daemon=True
        )
        try:
            self._hilo.start()
        except Exception:
            self.activo = False
            self._hilo = None
            raise

        detalle = f"{limite} veces" if repeticiones is not None else f"hasta {limite} veces (tope de seguridad)"
        return True, f"Piloto automático iniciado con la macro '{nombre_macro}', {detalle}."

    def _bucle(self, nombre_macro, limite, pausa_entre_ciclos, cancelacion=None, eventos=None):
        cancelacion = cancelacion if cancelacion is not None else self._cancelacion
        try:
            if eventos is None:
                resultado = self.motor_macros.db.cargar_macro(nombre_macro)
                if not resultado:
                    return
                eventos = json.loads(resultado[0])
                if not isinstance(eventos, list):
                    return

            while not cancelacion.is_set() and self.ciclos_completados < limite:
                if not self.motor_macros._reproducir(eventos, cancelacion=cancelacion):
                    break
                self.ciclos_completados += 1

                if self.ciclos_completados >= limite:
                    break
                if cancelacion.wait(timeout=max(0.0, float(pausa_entre_ciclos))):
                    break
        except Exception as e:
            print(f"[AUTOPILOT] ⚠️ El bucle se detuvo por un error: {e}")
        finally:
            with self._candado:
                self.activo = False
            print(f"[AUTOPILOT] ⏹️ Detenido tras {self.ciclos_completados} ciclos.")

    def detener(self):
        with self._candado:
            estaba_activo = self.activo
            self.activo = False
            cancelacion = self._cancelacion
            terminando = self._hilo is not None and self._hilo.is_alive()
        # No se retiene el candado del piloto mientras se coordina el envío
        # del motor: una entrada puede solicitar la parada desde su callback.
        if estaba_activo or terminando:
            cancelar = getattr(self.motor_macros, "cancelar_reproduccion", None)
            if callable(cancelar):
                cancelar(cancelacion)
            else:
                cancelacion.set()
        if not estaba_activo:
            return "El piloto automático no está activo."
        return f"Piloto automático detenido tras {self.ciclos_completados} ciclos."
