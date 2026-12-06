"""Compara puntuaciones ya guardadas de crudo/residual; no toma audio nuevo."""
import argparse
import json
from pathlib import Path


def comparar(rutas, umbral):
    grupos = {}
    for ruta in rutas:
        for lectura in json.loads(ruta.read_text(encoding="utf-8")):
            archivo = Path(lectura["archivo"])
            canal = ("crudo" if archivo.name == "duplex_microfono_crudo.wav"
                     else "residual" if archivo.name == "duplex_residual_aec.wav" else None)
            if canal is None:
                raise ValueError(f"Canal desconocido: {archivo}")
            par = grupos.setdefault(str(archivo.parent), {})
            if canal in par:
                raise ValueError(f"Canal duplicado: {archivo}")
            par[canal] = lectura
    resultados = []
    for carpeta, par in grupos.items():
        if set(par) != {"crudo", "residual"}:
            raise ValueError(f"Falta un canal en {carpeta}")
        crudo, residual = par["crudo"]["puntuaciones"], par["residual"]["puntuaciones"]
        if len(crudo) != len(residual) or any(a["segundo"] != b["segundo"]
                                             for a, b in zip(crudo, residual)):
            raise ValueError(f"Puntuaciones no alineadas: {carpeta}")
        cruces = [{"segundo": a["segundo"], "crudo": a["con_vad"],
                   "residual": b["con_vad"]} for a, b in zip(crudo, residual)
                  if max(a["con_vad"], b["con_vad"]) >= umbral]
        resultados.append({"carpeta": carpeta, "duracion": par["crudo"]["duracion"],
            "detectaria": bool(cruces), "primera_activacion": cruces[0] if cruces else None,
            "fotogramas_sobre_umbral": len(cruces)})
    return resultados


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--positiva", type=Path, action="append", required=True)
    parser.add_argument("--contraste", type=Path, action="append", required=True)
    parser.add_argument("--umbral", type=float, required=True)
    parser.add_argument("--guardar", type=Path, required=True)
    args = parser.parse_args()
    if not 0 < args.umbral <= 1:
        parser.error("Umbral fuera de rango")
    positivos = comparar(args.positiva, args.umbral)
    contrastes = comparar(args.contraste, args.umbral)
    informe = {"validacion_fisica": False, "umbral_temporal": args.umbral,
        "positivos": positivos, "contrastes": contrastes,
        "positivos_detectados": sum(p["detectaria"] for p in positivos),
        "contrastes_activados": sum(p["detectaria"] for p in contrastes),
        "segundos_contraste": sum(p["duracion"] for p in contrastes)}
    args.guardar.parent.mkdir(parents=True, exist_ok=True)
    with args.guardar.open("x", encoding="utf-8") as salida:
        json.dump(informe, salida, ensure_ascii=False, indent=2)
    print(json.dumps(informe, ensure_ascii=False))


if __name__ == "__main__":
    main()
