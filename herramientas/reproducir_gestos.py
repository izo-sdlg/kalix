"""Reproduce una toma de gestos sin webcam, MediaPipe ni acciones sobre el PC."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gestos_registro import cargar_toma, reproducir_toma  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("toma", help="JSON versión 2 generado por probar_gestos --guardar")
    parser.add_argument("--config", help="JSON de parámetros alternativos del intérprete")
    parser.add_argument("--guardar", help="guardar el informe de comparación en JSON")
    parser.add_argument("--verificar", action="store_true",
                        help="salir con código 1 si las intenciones difieren de lo grabado")
    parser.add_argument("--diagnosticar", action="store_true",
                        help="medir permiso, recorrido y reposo por fase/paso, sin ejecutar acciones")
    args = parser.parse_args()
    try:
        config = json.loads(Path(args.config).read_text(encoding="utf-8")) if args.config else None
        informe = reproducir_toma(cargar_toma(args.toma), config, diagnosticar=args.diagnosticar)
        if args.guardar:
            Path(args.guardar).write_text(json.dumps(informe, ensure_ascii=False, indent=2),
                                         encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(2, f"No pude reproducir la toma: {error}\n")
    print(f"{informe['fotogramas']} fotogramas, {len(informe['eventos'])} intenciones, "
          f"{len(informe['diferencias'])} diferencias.")
    for evento in informe["eventos"]:
        print(f"  {evento['t']:.3f}s  {evento['intencion']}  "
              f"llave={evento['diagnostico']['llave']} actor={evento['diagnostico']['actor']}")
    for paso in informe.get("diagnostico_pasos", []):
        print(f"  {paso['fase']} / paso {paso['paso']}: "
              f"permiso {paso['con_permiso']}/{paso['fotogramas']}, "
              f"recorrido derecha {paso['avance_derecha_maximo']:.3f}, "
              f"izquierda {paso['avance_izquierda_maximo']:.3f}; "
              f"{paso['estados_deslizamiento']}")
    return 1 if args.verificar and informe["diferencias"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
