# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all, collect_data_files, get_package_paths
from pathlib import Path

datas = []
raiz = Path(SPECPATH)
datas.append((str(raiz / 'disenos' / 'isla' / 'sonidos' / 'aplausos-*.wav'), 'disenos/isla/sonidos'))
voz_daniela = raiz / 'modelos' / 'voz-daniela'
for nombre in ('es_AR-daniela-high.onnx', 'es_AR-daniela-high.onnx.json', 'MODEL_CARD'):
    recurso = voz_daniela / nombre
    if not recurso.is_file() or not recurso.stat().st_size:
        raise FileNotFoundError(f'Falta el recurso de voz local {recurso}')
    datas.append((str(recurso), 'modelos/voz-daniela'))
datas += collect_data_files('piper', includes=['espeak-ng-data/**'])
modelo_gestos = raiz / 'modelos' / 'gesture_recognizer.task'
if not modelo_gestos.is_file():
    raise FileNotFoundError(f'Falta el modelo de gestos para empaquetar KALIX: {modelo_gestos}')
datas.append((str(modelo_gestos), 'modelos'))
modelo_vad = Path(get_package_paths('faster_whisper')[1]) / 'assets' / 'silero_vad_v6.onnx'
if not modelo_vad.is_file():
    raise FileNotFoundError(f'Falta el modelo VAD usado por Whisper: {modelo_vad}')
datas.append((str(modelo_vad), 'faster_whisper/assets'))
aec_biblioteca = raiz / 'kalix_backups' / 'aec_laboratorio' / 'pywebrtc_0_2_0'
if aec_biblioteca.is_dir():
    datas.append((str(aec_biblioteca), 'kalix_backups/aec_laboratorio/pywebrtc_0_2_0'))
detector_caras = raiz / 'haarcascade_frontalface_default.xml'
if detector_caras.is_file():
    datas.append((str(detector_caras), '.'))
binaries = []
# PyAudioWPatch loads this top-level extension for playback echo detection.
# cli_brain se importa de forma diferida desde llm_router/kalix_settings.
hiddenimports = ['_portaudiowpatch', 'cli_brain']
tmp_ret = collect_all('chromadb')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ['kalix_arranque.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
# Qt 6.11 en Windows importa la ICU del sistema (símbolos sin sufijo).
# Un PATH con Poppler puede hacer que bindepend recoja una icuuc.dll de
# Conda con símbolos *_78. No empaquetar esa sombra como DLL del producto.
a.binaries = [entrada for entrada in a.binaries
              if entrada[0].lower() != 'icuuc.dll']
# MediaPipe 1.x busca este paquete mediante importlib.resources, no por
# imports estáticos. Mantener su pequeño __init__ y DLL juntos en disco.
mp_c = Path(get_package_paths('mediapipe')[1]) / 'tasks' / 'c'
if not (mp_c / 'libmediapipe.dll').is_file():
    raise FileNotFoundError('Falta la DLL nativa de MediaPipe Tasks C')
a.datas.append(('mediapipe/tasks/c/__init__.py', str(mp_c / '__init__.py'), 'DATA'))
a.binaries.append(('mediapipe/tasks/c/libmediapipe.dll', str(mp_c / 'libmediapipe.dll'), 'BINARY'))
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='KALIX',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='KALIX',
)
