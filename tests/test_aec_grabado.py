import numpy as np
from herramientas.evaluar_aec_grabado import referencia_del_tramo, TASA


def test_la_referencia_no_incluye_la_cola_generada_tras_un_corte():
    muestras = np.full(TASA * 2, 1000, dtype=np.int16)
    reproducciones = [({"desde": 10., "segundos": .5}, muestras)]
    far = referencia_del_tramo(10., TASA, reproducciones)
    assert np.all(far[:TASA//2] == 1000)
    assert not np.any(far[TASA//2:])


def test_captura_que_empieza_antes_y_abarca_dos_respuestas():
    reproducciones = [({"desde": 10.5, "segundos": .25}, np.full(TASA, 1000, dtype=np.int16)),
                      ({"desde": 11., "segundos": .25}, np.full(TASA, 2000, dtype=np.int16))]
    far = referencia_del_tramo(10., 2*TASA, reproducciones)
    assert not np.any(far[:TASA//2])
    assert np.all(far[TASA//2:3*TASA//4] == 1000)
    assert not np.any(far[3*TASA//4:TASA])
    assert np.all(far[TASA:5*TASA//4] == 2000)
    assert not np.any(far[5*TASA//4:])


def test_captura_que_empieza_dentro_del_audio():
    muestras = np.arange(TASA, dtype=np.int16)
    far = referencia_del_tramo(10.5, TASA//4, [({"desde": 10., "segundos": 1.}, muestras)])
    assert np.array_equal(far, muestras[TASA//2:3*TASA//4])
