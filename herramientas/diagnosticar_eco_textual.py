"""Reproduce decisiones textuales medidas; no valida acústica ni usa hardware."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voice_engine import VoiceEngine


NUEVAS = ("abre spotify", "pon música", "sube el volumen", "apaga las luces",
          "qué hora es", "quién fue Marie Curie", "qué significa corriente alterna",
          "puedes explicar cómo funcionan las plantas", "para", "cállate", "cancela")


def diagnosticar(fixture):
    voz = VoiceEngine.__new__(VoiceEngine)
    ecos, nuevas = [], []
    for caso in fixture["casos"]:
        descartado = voz._es_eco(caso["escuchado"], caso["guion"],
                                voz.CONTENCION_ECO_HABLANDO)
        ecos.append({**caso, "descartado_actualmente": descartado})
        for texto in NUEVAS:
            for fase, minimo in (("solapamiento", voz.CONTENCION_ECO_HABLANDO),
                                 ("gracia", voz.CONTENCION_ECO_GRACIA)):
                nuevas.append({"escuchado": texto, "informe": caso["informe"],
                               "fase": fase, "descartado": voz._es_eco(texto, caso["guion"], minimo)})
    return {"validacion_acustica": False, "ecos": ecos, "interrupciones": nuevas,
            "ecos_que_pasan": sum(not c["descartado_actualmente"] for c in ecos),
            "interrupciones_descartadas": sum(c["descartado"] for c in nuevas)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path,
                        default=Path(__file__).resolve().parent.parent / "tests/fixtures/eco_confirmado_2026-10-04.json")
    parser.add_argument("--guardar", type=Path, required=True)
    args = parser.parse_args()
    if args.guardar.exists():
        parser.error("El informe ya existe; elige otro nombre")
    resultado = diagnosticar(json.loads(args.fixture.read_text(encoding="utf-8")))
    args.guardar.parent.mkdir(parents=True, exist_ok=True)
    args.guardar.write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in resultado.items() if k not in ("ecos", "interrupciones")}, indent=2))


if __name__ == "__main__":
    main()
