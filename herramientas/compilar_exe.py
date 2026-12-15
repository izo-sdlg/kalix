"""
Compilación segura de KALIX.exe conservando los datos personales del usuario.

Por defecto:
  1. Respalda los datos personales existentes en `dist/KALIX/` antes de compilar.
  2. Ejecuta PyInstaller sobre `KALIX.spec`.
  3. Restaura los datos personales respaldados en `dist/KALIX/` (y con
     `--desde-raiz`, sincroniza los datos personales desde la raíz del proyecto).
  4. Ejecuta el autodiagnóstico oficial `--comprobar-paquete` sobre el `.exe`.

Con `--limpio-release`:
  Compila en `dist_release/KALIX/` sin tocar `dist/KALIX/` ni copiar secretos,
  ideal para empaquetar zips públicos (GitHub Releases).
"""
from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


RAIZ = Path(__file__).resolve().parent.parent

ARCHIVOS_DATOS = (
    "kalix_config.json",
    ".env",
    "credentials.json",
    "token.json",
    "iot_devices.json",
    "iot_secrets.json",
    ".spotify-session.dpapi",
    "kalix_logic.db",
    "kalix_espacio.db",
    "kalix_memoria_sesion.json",
)

CARPETAS_DATOS = (
    ".kalix-preview",
    "kalix_brain",
    "kalix_scripts",
    "kalix_workspace",
)


def _copiar_item(origen: Path, destino: Path) -> bool:
    if not origen.exists():
        return False
    if origen.is_dir():
        if destino.exists():
            shutil.rmtree(destino)
        shutil.copytree(origen, destino)
        return True
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(origen, destino)
    return True


def _copiar_datos_locales(origen_dir: Path, destino_dir: Path, *, solo_si_falta: bool = False) -> list[str]:
    copiados = []
    for nombre in (*ARCHIVOS_DATOS, *CARPETAS_DATOS):
        origen = origen_dir / nombre
        destino = destino_dir / nombre
        if not origen.exists():
            continue
        if solo_si_falta and destino.exists():
            continue
        if _copiar_item(origen, destino):
            copiados.append(nombre)
    return copiados


def _kalix_exe_en_ejecucion() -> bool:
    if sys.platform != "win32":
        return False
    res = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq KALIX.exe", "/NH"],
        capture_output=True,
        text=True,
        encoding="oem",
        errors="replace",
        check=False,
    )
    return "kalix.exe" in (res.stdout or "").lower()


def _resolver_pyinstaller() -> list[str]:
    venv_py = RAIZ / "venv" / "Scripts" / "python.exe"
    python_bin = str(venv_py if venv_py.is_file() else Path(sys.executable))
    return [python_bin, "-m", "PyInstaller"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Compila KALIX.exe protegiendo los datos locales.")
    parser.add_argument(
        "--desde-raiz",
        action="store_true",
        help="Usa los datos personales de la raíz del repositorio para poblar dist/KALIX.",
    )
    parser.add_argument(
        "--limpio-release",
        action="store_true",
        help="Compila una copia limpia sin secretos en dist_release/KALIX sin tocar dist/KALIX.",
    )
    parser.add_argument(
        "--sin-diagnostico",
        action="store_true",
        help="Omite la comprobación --comprobar-paquete al terminar.",
    )
    args = parser.parse_args()

    spec = RAIZ / "KALIX.spec"
    if not spec.is_file():
        print(f"[ERROR] No encontré {spec}", file=sys.stderr)
        return 1

    dist_base = RAIZ / ("dist_release" if args.limpio_release else "dist")
    dist_kalix = dist_base / "KALIX"

    if not args.limpio_release and _kalix_exe_en_ejecucion():
        print("[ERROR] KALIX.exe está en ejecución. Ciérralo antes de recompilar.", file=sys.stderr)
        return 2

    respaldo_dir = None
    respaldados: list[str] = []
    try:
        if not args.limpio_release and dist_kalix.is_dir():
            respaldo_dir = Path(tempfile.mkdtemp(prefix="kalix_datos_backup_"))
            respaldados = _copiar_datos_locales(dist_kalix, respaldo_dir)
            print(f"[COMPILAR] Datos personales respaldados desde dist/KALIX: {respaldados}")

        cmd = _resolver_pyinstaller() + [
            "--clean",
            "--noconfirm",
            "--distpath", str(dist_base),
            str(spec),
        ]
        print(f"[COMPILAR] Ejecutando: {' '.join(cmd)}")
        proc = subprocess.run(cmd, cwd=str(RAIZ), check=False)
        if proc.returncode != 0:
            print(f"[ERROR] PyInstaller terminó con código {proc.returncode}.", file=sys.stderr)
            if respaldo_dir is not None and dist_kalix.is_dir():
                _copiar_datos_locales(respaldo_dir, dist_kalix)
            return proc.returncode

        if not args.limpio_release:
            if args.desde_raiz:
                copiados_raiz = _copiar_datos_locales(RAIZ, dist_kalix)
                print(f"[COMPILAR] Datos personales restaurados desde la raíz: {copiados_raiz}")
                # Si dist/KALIX tenía una sesión de Spotify válida que no estaba en la raíz, conservarla.
                if respaldo_dir is not None:
                    extras = _copiar_datos_locales(respaldo_dir, dist_kalix, solo_si_falta=True)
                    if extras:
                        print(f"[COMPILAR] Extras conservados de dist/KALIX: {extras}")
            elif respaldo_dir is not None:
                restaurados = _copiar_datos_locales(respaldo_dir, dist_kalix)
                print(f"[COMPILAR] Datos personales restaurados en dist/KALIX: {restaurados}")
                faltantes = _copiar_datos_locales(RAIZ, dist_kalix, solo_si_falta=True)
                if faltantes:
                    print(f"[COMPILAR] Datos faltantes completados desde la raíz: {faltantes}")

        exe = dist_kalix / "KALIX.exe"
        if not exe.is_file():
            print(f"[ERROR] No apareció el ejecutable esperado: {exe}", file=sys.stderr)
            return 1

        if not args.sin_diagnostico:
            marca = datetime.now().strftime("%Y-%m-%d_%H%M%S")
            diag_path = RAIZ / "kalix_backups" / f"diagnostico_exe_{marca}.json"
            diag_path.parent.mkdir(parents=True, exist_ok=True)
            print(f"[COMPILAR] Verificando {exe} con --comprobar-paquete...")
            verif = subprocess.run(
                [str(exe), "--comprobar-paquete", "--guardar-diagnostico", str(diag_path)],
                cwd=str(dist_kalix),
                check=False,
            )
            if diag_path.is_file():
                datos = json.loads(diag_path.read_text(encoding="utf-8"))
                print(f"[COMPILAR] Diagnóstico ({diag_path.name}): errores={len(datos.get('errores', []))}")
                if datos.get("errores"):
                    for err in datos["errores"]:
                        print(f"  - {err}", file=sys.stderr)
            if verif.returncode != 0:
                print(f"[ERROR] --comprobar-paquete devolvió {verif.returncode}", file=sys.stderr)
                return verif.returncode

        print(f"[COMPILAR] Listo: {exe} ({exe.stat().st_size:,} bytes)")
        return 0
    finally:
        if respaldo_dir is not None:
            shutil.rmtree(respaldo_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
