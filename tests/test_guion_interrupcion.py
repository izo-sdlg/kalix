from types import SimpleNamespace
from herramientas import medir_eco


def test_guion_de_preguntas_no_se_sustituye_por_las_seis_ordenes(monkeypatch):
    llamadas = []
    def ronda(numero, total, tipo, orden, *args, **kwargs):
        llamadas.append((numero, total, tipo, orden))
        return {"orden": orden}
    monkeypatch.setattr(medir_eco, "_una_ronda", ronda)
    args = SimpleNamespace(intentos=2, semilla=None, cancelado=False,
                           guion_interrupcion=[("orden", "quién fue Marie Curie"),
                                               ("orden", "explícame cómo funcionan las plantas")])
    resultado = medir_eco.modo_interrupcion(args, None, None, esperar_inicio=False)
    assert llamadas == [(1, 2, "orden", "quién fue Marie Curie"),
                        (2, 2, "orden", "explícame cómo funcionan las plantas")]
    assert len(resultado) == 2
