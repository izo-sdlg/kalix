import threading
import time

from macro_engine import MacroEngine
from herramientas.probar_apagado_gestos import preparar_macro_aislada


def test_motor_real_cancelable_sin_controladores_del_sistema():
    motor = MacroEngine.__new__(MacroEngine)
    motor._ejecucion_lock = threading.Lock()
    motor._reproduccion_lock = threading.RLock()
    motor._reproducciones = set()
    motor.db = object()
    original = motor.db
    registro = preparar_macro_aislada(motor)
    assert motor.teclado is registro and motor.raton is registro
    assert motor._db_original_sonda is original
    assert motor.ejecutar_macro("__sonda_sin_acciones__")[0]
    try:
        limite = time.monotonic() + 2.
        while not registro.pulsaciones and time.monotonic() < limite:
            time.sleep(.01)
        assert registro.pulsaciones > 0 and motor.reproduciendo
        assert motor.cancelar_reproduccion()
        assert motor.esperar_liberacion(2.)
        assert not motor.reproduciendo and not registro.abiertas
        pulsaciones = registro.pulsaciones
        time.sleep(.25)
        assert registro.pulsaciones == pulsaciones
    finally:
        motor.cancelar_reproduccion()
        motor.esperar_liberacion(2.)
