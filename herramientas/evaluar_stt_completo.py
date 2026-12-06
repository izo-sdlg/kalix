"""
Evaluador completo de reconocimiento de voz (STT) para KALIX.

Graba tu voz UNA sola vez sobre una batería real de:
  - Órdenes cortas críticas (apágate, cancelar, para, confirmar, abre spotify...)
  - Instrucciones con argumentos, artistas y cortesía (Spotify, YouTube, apps...)
  - Frases libres y preguntas negativas (no deben disparar acciones locales)

Después reproduce EXACTAMENTE los mismos audios por distintos modelos de Whisper
(`base`, `small`, `medium`, `large-v3-turbo`) y parámetros (`beam_size`, `cpu_threads`)
usando el mismo decodificador (`VoiceEngine._transcribir_con_whisper`) y la misma
tabla de intenciones de KALIX (`NeuralThread`).

Uso habitual:
    # Grabar una vez y evaluar toda la matriz automáticamente
    venv\\Scripts\\python.exe herramientas/evaluar_stt_completo.py

    # Reevaluar los audios ya grabados (sin volver a hablar)
    venv\\Scripts\\python.exe herramientas/evaluar_stt_completo.py --solo-evaluar

    # Probar solo ciertos modelos o parámetros
    venv\\Scripts\\python.exe herramientas/evaluar_stt_completo.py --solo-evaluar --perfiles small:5:4 small:5:8 large-v3-turbo:1:8 large-v3-turbo:5:8

Los audios y reportes se guardan en `kalix_backups/bench_stt_audio/` (ignorado por Git).
"""
import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re
import sys
import time
import unicodedata
import wave

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import speech_recognition as sr  # noqa: E402

from herramientas.comparar_stt import esqueleto_del_nucleo, motor_hueco  # noqa: E402
from kalix_neural import FRASES_CANCELAR, limpiar_busqueda_spotify  # noqa: E402
from kalix_intenciones import normalizar as normalizar_intencion  # noqa: E402


CARPETA_POR_DEFECTO = Path(__file__).resolve().parent.parent / "kalix_backups" / "bench_stt_audio"
_CANCELAR_NORM = frozenset(normalizar_intencion(f) for f in FRASES_CANCELAR)


@dataclass(frozen=True)
class CasoSTT:
    id: str
    categoria: str          # "orden_corta" | "instruccion" | "frase_libre"
    texto: str
    intencion_esperada: str  # id de intención, "apagate", "cancelar", o "chat_ia"
    arg_spotify: str = ""    # argumento esperado en limpiar_busqueda_spotify si aplica


BATERIA_CASOS = (
    # --- Órdenes cortas críticas ---
    CasoSTT("01_apagate", "orden_corta", "apágate", "apagate"),
    CasoSTT("02_cancelar", "orden_corta", "cancelar", "cancelar"),
    CasoSTT("03_para", "orden_corta", "para", "cancelar"),
    CasoSTT("04_confirmar", "orden_corta", "confirmar", "confirmar"),
    CasoSTT("05_abre_spotify", "orden_corta", "abre spotify", "abrir_programa"),
    CasoSTT("06_hora", "orden_corta", "qué hora es", "que_hora_es"),

    # --- Instrucciones reales con argumentos, artistas y cortesía ---
    CasoSTT(
        "07_spotify_bad_bunny",
        "instruccion",
        "reproduce una canción de Bad Bunny en Spotify",
        "spotify",
        arg_spotify="bad bunny",
    ),
    CasoSTT(
        "08_spotify_queen",
        "instruccion",
        "pon Bohemian Rhapsody en Spotify",
        "spotify",
        arg_spotify="bohemian rhapsody",
    ),
    CasoSTT("09_cortesia_discord", "instruccion", "oye, me puedes abrir Discord", "abrir_programa"),
    CasoSTT("10_youtube_lofi", "instruccion", "pon música lo-fi en YouTube", "youtube"),
    CasoSTT("11_busca_pasta", "instruccion", "busca en internet recetas de pasta", "busca_en_internet"),
    CasoSTT("12_sube_volumen", "instruccion", "sube el volumen", "sube_el_volumen"),
    CasoSTT("13_cierra_chrome", "instruccion", "cierra Chrome", "cerrar_programa"),

    # --- Frases libres y control de falsos positivos ---
    CasoSTT("14_seguridad_pregunta", "frase_libre", "qué significa apaga el equipo", "chat_ia"),
    CasoSTT(
        "15_libre_agujero_negro",
        "frase_libre",
        "cómo funciona un agujero negro en pocas palabras",
        "chat_ia",
    ),
    CasoSTT("16_libre_japon", "frase_libre", "cuéntame un dato curioso sobre Japón", "chat_ia"),
)


@dataclass(frozen=True)
class PerfilSTT:
    etiqueta: str
    modelo: str
    beam_size: int = 5
    hilos: int = 4
    computo: str = "int8"


PERFILES_POR_DEFECTO = (
    PerfilSTT("base (beam=5, 4h)", "base", 5, 4),
    PerfilSTT("small (beam=5, 4h) [actual]", "small", 5, 4),
    PerfilSTT("small (beam=5, 8h)", "small", 5, 8),
    PerfilSTT("medium (beam=5, 8h)", "medium", 5, 8),
    PerfilSTT("large-v3-turbo (beam=5, 4h)", "large-v3-turbo", 5, 4),
    PerfilSTT("large-v3-turbo (beam=5, 8h)", "large-v3-turbo", 5, 8),
    PerfilSTT("large-v3-turbo (beam=1, 8h)", "large-v3-turbo", 1, 8),
)


def parsear_perfil(spec: str) -> PerfilSTT:
    """Parsea `google` o `modelo[:beam[:hilos]]`, ej. `small:5:8` o `large-v3-turbo:1:8`."""
    partes = [p.strip() for p in spec.split(":") if p.strip()]
    if not partes:
        raise ValueError(f"Perfil vacío: {spec!r}")
    modelo = partes[0]
    if modelo.lower() == "google":
        return PerfilSTT("google (online es-ES)", "google", 0, 0, "online")
    beam = int(partes[1]) if len(partes) >= 2 else 5
    hilos = int(partes[2]) if len(partes) >= 3 else 4
    return PerfilSTT(f"{modelo} (beam={beam}, {hilos}h)", modelo, beam, hilos)


def _normalizar_palabras(texto: str) -> list[str]:
    descompuesto = unicodedata.normalize("NFD", (texto or "").lower())
    sin_tildes = "".join(c for c in descompuesto if unicodedata.category(c) != "Mn")
    limpio = re.sub(r"[^a-z0-9ñ]+", " ", sin_tildes)
    return [p for p in limpio.split() if p]


def similitud_palabras(esperado: str, obtenido: str) -> float:
    """
    Exactitud textual en [0.0, 1.0] basada en distancia de edición de palabras (1 - WER acotado).
    """
    ref = _normalizar_palabras(esperado)
    hyp = _normalizar_palabras(obtenido)
    if not ref:
        return 1.0 if not hyp else 0.0
    if not hyp:
        return 0.0
    fila = list(range(len(hyp) + 1))
    for i, rw in enumerate(ref, 1):
        anterior = fila[0]
        fila[0] = i
        for j, hw in enumerate(hyp, 1):
            temp = fila[j]
            coste = 0 if rw == hw else 1
            fila[j] = min(fila[j] + 1, fila[j - 1] + 1, anterior + coste)
            anterior = temp
    errores = fila[-1]
    return max(0.0, round(1.0 - (errores / len(ref)), 4))


def resolver_intencion_real(esqueleto, texto: str) -> tuple[str, str]:
    """
    Ejecuta la misma resolución que NeuralThread.procesar_comando sin disparar efectos.
    Devuelve `(id_intencion, arg_spotify_normalizado)`.
    """
    if not texto or not texto.strip():
        return "vacio", ""
    sin_nombre = esqueleto._sin_nombre(texto)
    minusculas = sin_nombre.lower().strip()
    if esqueleto._es_apagado_de_emergencia(minusculas):
        return "apagate", ""
    if normalizar_intencion(minusculas).strip(" .,;:¿?¡!") in _CANCELAR_NORM:
        return "cancelar", ""
    intencion = esqueleto.registro.resolver(minusculas, origen="voz")
    if intencion is None:
        return "chat_ia", ""
    arg = ""
    if intencion.id == "spotify":
        arg = " ".join(_normalizar_palabras(limpiar_busqueda_spotify(sin_nombre)))
    return intencion.id, arg


def guardar_audio_wav(audio: sr.AudioData, destino: Path) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    crudo = audio.get_raw_data(convert_rate=16000, convert_width=2)
    with wave.open(str(destino), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(crudo)


def cargar_audio_wav(ruta: Path) -> sr.AudioData:
    with wave.open(str(ruta), "rb") as wf:
        crudo = wf.readframes(wf.getnframes())
        return sr.AudioData(crudo, wf.getframerate(), wf.getsampwidth())


def leer_ajustes_microfono():
    try:
        from config_manager import ConfigManager
        cfg = ConfigManager()
        indice = int(cfg.get("Voice", "mic_index") or -1)
        umbral = int(cfg.get("Voice", "energy_threshold") or 0)
        return (None if indice < 0 else indice), umbral
    except Exception:
        return None, 0


def grabar_bateria(carpeta: Path, casos=BATERIA_CASOS, umbral_forzado=None) -> list[CasoSTT]:
    carpeta.mkdir(parents=True, exist_ok=True)
    indice, umbral_cfg = leer_ajustes_microfono()
    umbral = umbral_forzado if umbral_forzado is not None else umbral_cfg

    rec = sr.Recognizer()
    rec.pause_threshold = 0.8
    if umbral > 0:
        rec.energy_threshold = umbral
        rec.dynamic_energy_threshold = False

    print("\n" + "=" * 68)
    print("GRABACIÓN ÚNICA DE BATERÍA STT DE KALIX")
    print("=" * 68)
    print(f"Son {len(casos)} frases cortas/medias. Hablarás UNA sola vez y luego")
    print("el evaluador comparará todos los modelos con esos mismos audios.")
    print("Cuando veas 'Habla ahora ->', di la frase con tu voz normal.")
    input("\nPulsa ENTER cuando estés listo para calibrar y empezar... ")

    grabados = []
    with sr.Microphone(device_index=indice) as fuente:
        if umbral <= 0:
            print("Calibrando ruido ambiente (1s, guarda silencio)...", flush=True)
            rec.adjust_for_ambient_noise(fuente, duration=1.0)
            print(f"Umbral calibrado: {int(rec.energy_threshold)}\n")
        else:
            print(f"Usando umbral configurado: {umbral}\n")

        for i, caso in enumerate(casos, 1):
            destino = carpeta / f"{caso.id}.wav"
            while True:
                print(f"[{i:02d}/{len(casos)}] ({caso.categoria}) Di:")
                print(f"   «{caso.texto}»")
                print("   Habla ahora -> ", end="", flush=True)
                try:
                    audio = rec.listen(fuente, timeout=7, phrase_time_limit=10)
                    guardar_audio_wav(audio, destino)
                    duracion = len(audio.get_raw_data(16000, 2)) / (16000.0 * 2)
                    print(f"grabado ({duracion:.1f}s)\n")
                    grabados.append(caso)
                    break
                except sr.WaitTimeoutError:
                    print("no oí nada.")
                    accion = input("   Pulsa ENTER para reintentar o escribe 's' para saltar: ").strip().lower()
                    if accion == "s":
                        print("   (saltada)\n")
                        break
    return grabados


def evaluar_perfil(perfil: PerfilSTT, carpeta: Path, casos, esqueleto) -> dict:
    es_google = perfil.modelo.lower() == "google"
    if es_google:
        rec_google = sr.Recognizer()
        motor = None
        carga_ms = 0
    else:
        rec_google = None
        motor = motor_hueco(perfil.modelo, perfil.computo, con_segunda_pasada=True)
        motor.WHISPER_BEAM = perfil.beam_size
        motor.whisper_hilos = perfil.hilos

        t_carga_0 = time.perf_counter()
        cargado = motor._cargar_whisper()
        carga_ms = round((time.perf_counter() - t_carga_0) * 1000)
        if cargado is None:
            return {
                "perfil": asdict(perfil),
                "error": f"No se pudo cargar Whisper '{perfil.modelo}'",
                "resultados": [],
            }

    resultados = []
    for caso in casos:
        ruta = carpeta / f"{caso.id}.wav"
        if not ruta.is_file():
            continue
        audio = cargar_audio_wav(ruta)
        t0 = time.perf_counter()
        if es_google:
            try:
                texto = rec_google.recognize_google(audio, language="es-ES") or ""
            except sr.UnknownValueError:
                texto = ""
            except Exception as exc:
                texto = f"[error: {exc}]"
            primario = texto
            uso_segunda_pasada = False
        else:
            texto = motor._transcribir_con_whisper(audio) or ""
            primario = str(getattr(audio, "_kalix_texto_primario", "") or "")
            uso_segunda_pasada = bool(primario and texto and primario != texto)
        latencia_ms = round((time.perf_counter() - t0) * 1000)

        intencion_real, arg_spotify = resolver_intencion_real(esqueleto, texto)
        intencion_ok = (intencion_real == caso.intencion_esperada)
        arg_ok = True
        if caso.arg_spotify:
            arg_ok = (arg_spotify == caso.arg_spotify)
        acierto = intencion_ok and arg_ok
        sim = similitud_palabras(caso.texto, texto)

        resultados.append({
            "id": caso.id,
            "categoria": caso.categoria,
            "esperado": caso.texto,
            "transcrito": str(texto),
            "primario": primario,
            "segunda_pasada": uso_segunda_pasada,
            "intencion_esperada": caso.intencion_esperada,
            "intencion_obtenida": intencion_real,
            "arg_spotify_esperado": caso.arg_spotify,
            "arg_spotify_obtenido": arg_spotify,
            "acierto": acierto,
            "similitud": sim,
            "latencia_ms": latencia_ms,
        })

    # Liberar memoria del modelo antes de cargar el siguiente.
    if motor is not None:
        motor._whisper = None

    total = len(resultados)
    aciertos = sum(1 for r in resultados if r["acierto"])
    latencias = sorted(r["latencia_ms"] for r in resultados)
    p95 = latencias[min(total - 1, int(round(0.95 * (total - 1))))] if latencias else 0
    lat_media = round(sum(latencias) / total) if total else 0
    sim_media = round(sum(r["similitud"] for r in resultados) / total, 4) if total else 0.0

    por_categoria = {}
    for cat in ("orden_corta", "instruccion", "frase_libre"):
        sub = [r for r in resultados if r["categoria"] == cat]
        if sub:
            por_categoria[cat] = {
                "aciertos": sum(1 for r in sub if r["acierto"]),
                "total": len(sub),
                "similitud_media": round(sum(r["similitud"] for r in sub) / len(sub), 4),
                "latencia_media_ms": round(sum(r["latencia_ms"] for r in sub) / len(sub)),
            }

    return {
        "perfil": asdict(perfil),
        "carga_ms": carga_ms,
        "aciertos": aciertos,
        "total": total,
        "tasa_acierto": round(aciertos / total, 4) if total else 0.0,
        "similitud_media": sim_media,
        "latencia_media_ms": lat_media,
        "latencia_p95_ms": p95,
        "segundas_pasadas": sum(1 for r in resultados if r["segunda_pasada"]),
        "por_categoria": por_categoria,
        "fallos": [r for r in resultados if not r["acierto"]],
        "resultados": resultados,
    }


def formatear_resumen_md(informe: dict) -> str:
    lineas = [
        "# Benchmark STT de KALIX",
        "",
        f"- Fecha: {informe['fecha']}",
        f"- Audios evaluados: {informe['audios_evaluados']} / {len(BATERIA_CASOS)}",
        "",
        "## Comparativa general",
        "",
        "| Perfil | Acierto | Órdenes | Instrucciones | Libres | Similitud | Latencia media | p95 | 2.ª pasada |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for bloque in informe["perfiles"]:
        et = bloque["perfil"]["etiqueta"]
        if "error" in bloque:
            lineas.append(f"| {et} | ERROR: {bloque['error']} | - | - | - | - | - | - | - |")
            continue
        cats = bloque["por_categoria"]
        def _fmt_cat(k):
            c = cats.get(k)
            return f"{c['aciertos']}/{c['total']}" if c else "-"
        pct = f"{bloque['aciertos']}/{bloque['total']} ({bloque['tasa_acierto']*100:.0f}%)"
        lineas.append(
            f"| {et} | {pct} | {_fmt_cat('orden_corta')} | {_fmt_cat('instruccion')} | "
            f"{_fmt_cat('frase_libre')} | {bloque['similitud_media']*100:.0f}% | "
            f"{bloque['latencia_media_ms']} ms | {bloque['latencia_p95_ms']} ms | "
            f"{bloque['segundas_pasadas']} |"
        )

    lineas.append("")
    lineas.append("## Detalle de fallos por perfil")
    lineas.append("")
    for bloque in informe["perfiles"]:
        et = bloque["perfil"]["etiqueta"]
        fallos = bloque.get("fallos") or []
        lineas.append(f"### {et}")
        if not fallos:
            lineas.append("- Sin fallos.")
        else:
            for f in fallos:
                extra = ""
                if f["arg_spotify_esperado"] and f["arg_spotify_obtenido"] != f["arg_spotify_esperado"]:
                    extra = f" | arg Spotify: `{f['arg_spotify_obtenido']}` (esperado `{f['arg_spotify_esperado']}`)"
                lineas.append(
                    f"- **{f['id']}**: esperado «{f['esperado']}» → oyó «{f['transcrito']}» "
                    f"(intención `{f['intencion_obtenida']}`, esperada `{f['intencion_esperada']}`{extra}, "
                    f"{f['latencia_ms']} ms)"
                )
        lineas.append("")
    return "\n".join(lineas)


def imprimir_tabla_consola(informe: dict) -> None:
    print("\n" + "=" * 92)
    print(f"{'PERFIL':<31} {'ACIERTO':<12} {'ORD':<6} {'INST':<6} {'LIB':<6} {'SIM':<6} {'MEDIA':<9} {'P95':<9}")
    print("-" * 92)
    for b in informe["perfiles"]:
        et = b["perfil"]["etiqueta"]
        if "error" in b:
            print(f"{et:<31} ERROR: {b['error']}")
            continue
        cats = b["por_categoria"]
        fc = lambda k: f"{cats[k]['aciertos']}/{cats[k]['total']}" if k in cats else "-"
        ac = f"{b['aciertos']}/{b['total']} ({b['tasa_acierto']*100:.0f}%)"
        print(
            f"{et:<31} {ac:<12} {fc('orden_corta'):<6} {fc('instruccion'):<6} "
            f"{fc('frase_libre'):<6} {b['similitud_media']*100:>4.0f}%  "
            f"{b['latencia_media_ms']:>6}ms  {b['latencia_p95_ms']:>6}ms"
        )
    print("=" * 92)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--carpeta", type=Path, default=CARPETA_POR_DEFECTO,
                        help="Carpeta donde guardar/leer los WAVs y reportes.")
    parser.add_argument("--grabar", action="store_true",
                        help="Fuerza nueva grabación aunque ya existan audios.")
    parser.add_argument("--solo-evaluar", action="store_true",
                        help="No graba; evalúa los audios ya guardados en --carpeta.")
    parser.add_argument("--umbral", type=int, default=None,
                        help="Fuerza el umbral de energía del micrófono al grabar.")
    parser.add_argument("--perfiles", nargs="+", default=None,
                        help="Lista de perfiles `modelo[:beam[:hilos]]` (ej. small:5:4 small:5:8 large-v3-turbo:1:8).")
    args = parser.parse_args()

    carpeta: Path = args.carpeta
    wavs_existentes = [c for c in BATERIA_CASOS if (carpeta / f"{c.id}.wav").is_file()]

    if args.solo_evaluar:
        if not wavs_existentes:
            print(f"No encontré audios grabados en {carpeta}. Ejecuta primero sin --solo-evaluar.")
            return 1
        print(f"Usando {len(wavs_existentes)} audios ya grabados en {carpeta}.")
    elif args.grabar or not wavs_existentes:
        grabar_bateria(carpeta, BATERIA_CASOS, umbral_forzado=args.umbral)
        wavs_existentes = [c for c in BATERIA_CASOS if (carpeta / f"{c.id}.wav").is_file()]
        if not wavs_existentes:
            print("No se grabó ningún audio.")
            return 1
    else:
        print(f"Encontré {len(wavs_existentes)} audios previos en {carpeta}.")
        resp = input("¿Quieres reutilizarlos (ENTER) o grabar de nuevo ('g')? ").strip().lower()
        if resp == "g":
            grabar_bateria(carpeta, BATERIA_CASOS, umbral_forzado=args.umbral)
            wavs_existentes = [c for c in BATERIA_CASOS if (carpeta / f"{c.id}.wav").is_file()]

    esqueleto = esqueleto_del_nucleo()
    if esqueleto is None:
        print("Error: no se pudo construir el registro de intenciones de KALIX.")
        return 1

    perfiles = tuple(parsear_perfil(p) for p in args.perfiles) if args.perfiles else PERFILES_POR_DEFECTO
    resultados_perfiles = []
    for perfil in perfiles:
        print(f"\n>>> Evaluando {perfil.etiqueta}...")
        bloque = evaluar_perfil(perfil, carpeta, wavs_existentes, esqueleto)
        resultados_perfiles.append(bloque)
        if "error" not in bloque:
            print(
                f"    Acierto: {bloque['aciertos']}/{bloque['total']} "
                f"({bloque['tasa_acierto']*100:.0f}%) | "
                f"Similitud: {bloque['similitud_media']*100:.0f}% | "
                f"Latencia media: {bloque['latencia_media_ms']} ms"
            )

    informe = {
        "fecha": time.strftime("%Y-%m-%d %H:%M:%S"),
        "carpeta": str(carpeta),
        "audios_evaluados": len(wavs_existentes),
        "perfiles": resultados_perfiles,
    }
    imprimir_tabla_consola(informe)

    ruta_json = carpeta / "resultados.json"
    ruta_md = carpeta / "resumen.md"
    ruta_json.write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
    ruta_md.write_text(formatear_resumen_md(informe), encoding="utf-8")
    print(f"\nReportes guardados en:\n  - {ruta_md}\n  - {ruta_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
