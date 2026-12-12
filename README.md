# KALIX

**Asistente personal de escritorio para Windows** con interfaz Isla flotante en PyQt6, audio dúplex con cancelación de eco (AEC), cerebro de IA híbrido (Antigravity CLI + Ollama local), control por gestos con cámara, visión por pantalla y automatización real del sistema.

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?logo=windows&logoColor=white)
![UI](https://img.shields.io/badge/UI-PyQt6%20Isla-41CD52?logo=qt&logoColor=white)
![Tests](https://img.shields.io/badge/Tests-1%2C699%20passed-2ea44f)

---

## Características principales

### Interfaz Isla flotante (`PyQt6`)
- **Isla dinámica adaptativa**: muesca discreta en reposo que se expande para conversación, barra de progreso híbrida de tareas de agente, confirmaciones de acciones sensibles, portapapeles, bitácora y herramientas rápidas.
- **6 paletas visuales** (`Nácar`, `Glaciar`, `Kalix`, `Fósforo`, `Hielo`, `Nébula`), mascota animada interactiva y **Modo Juego** silencioso.
- **Control multimedia y audio por app**: integración con la sesión multimedia de Windows, **Spotify Connect** y mezclador de volumen individual por aplicación.
- **Atajo global**: `Ctrl+Shift+Alt+K` para abrir o cerrar KALIX con animación, más *kill switch* de emergencia configurable (`Ctrl+Shift+Q`).

### Voz y audio dúplex (AEC)
- **Audio dúplex aislado**: captura y reproducción simultánea con cancelación acústica de eco (`aec_continuo`) ejecutada en un proceso separado para evitar bloqueos de la interfaz.
- **Reconocimiento de voz (STT)**: Google STT con respaldo automático offline mediante **Faster-Whisper** (`large-v3-turbo` / `small`) y detección de actividad de voz **Silero VAD**.
- **Síntesis de voz (TTS)**: **Edge TTS**, voz neuronal local offline (**Piper / Daniela**) y respaldo nativo de Windows (SAPI).

### Cerebro IA y memoria
- **Enrutador híbrido**:
  - **Antigravity CLI (`agy`)** como cerebro principal para conversación rápida y ejecución de tareas de agente con archivos y herramientas.
  - **Ollama** como respaldo 100% local y sin conexión.
- **Memoria en dos niveles**:
  - Memoria semántica a largo plazo con **ChromaDB**.
  - Memoria de sesión compartida entre el chat rápido y el modo agente (seguimiento natural de archivos y tareas recientes).
- **7 personalidades configurables**: `KALIX (la de casa)`, `Seca`, `Mentor`, `Copiloto técnico`, `Cercana`, `Borde` y `Personalizada`, con contrato de salida limpio para lectura en voz alta.

### Visión, gestos y automatización del sistema
- **Control por gestos**: seguimiento de manos con **MediaPipe Tasks** (`gesture_recognizer.task`) para puntero, clics y gestos dedicados.
- **Visión y lectura de pantalla**: captura rápida (`mss`), detección con OpenCV y OCR con **EasyOCR**.
- **Despachador local y automatización**:
  - Abridor universal de aplicaciones, carpetas, archivos y URLs.
  - Control de ventanas nativas, volumen, brillo, energía y monitor del sistema.
  - Terminal con filtros de seguridad contra comandos destructivos, agente de desarrollo confinado, gestor de archivos (con papelera segura `Send2Trash`), lector de PDF/DOCX, macros y programador de tareas.
  - Integraciones opcionales: **Google Workspace** (Gmail, Calendar, Drive), **Spotify**, **WhatsApp**, **OpenRGB**, **RetroArch**, **IFTTT (IoT)**, auditor de red local y descargas multimedia (`yt-dlp` + `ffmpeg`).

---

## Requisitos previos

- **Sistema operativo**: Windows 10 u 11 (64 bits).
- **Python**: 3.11 o superior.
- **FFmpeg** en el `PATH` del sistema:
  ```powershell
  winget install Gyan.FFmpeg
  ```
- **Cerebro de IA** (al menos uno):
  - **Antigravity CLI (`agy`)** con sesión iniciada, y/o
  - **Ollama** corriendo en local (`ollama serve`) con un modelo descargado (por ejemplo `phi3:latest`).

---

## Instalación rápida

1. **Clonar el repositorio y crear el entorno virtual**:
   ```powershell
   git clone https://github.com/izo-sdlg/kalix.git
   cd kalix
   py -3.11 -m venv venv
   venv\Scripts\python.exe -m pip install --upgrade pip
   venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

2. **Descargar el modelo de gestos de MediaPipe** (opcional, requerido para control por gestos):
   ```powershell
   venv\Scripts\python.exe herramientas/probar_gestos.py --descargar
   ```

3. **Configurar variables de entorno**:
   ```powershell
   copy .env.example .env
   ```
   Edita `.env` si deseas personalizar `OLLAMA_URL`, `OLLAMA_MODEL`, credenciales de Spotify o `DEFAULT_CITY`.

4. **Auditar el entorno**:
   ```powershell
   venv\Scripts\python.exe verify_env.py
   ```

---

## Uso

- **Arranque normal** (sin consola): ejecuta `INICIAR_KALIX.cmd` o:
  ```powershell
  venv\Scripts\pythonw.exe kalix_arranque.py
  ```
- **Alternar abrir/cerrar KALIX**: ejecuta `ALTERNAR_KALIX.cmd` (`kalix_arranque.py --alternar`).
- **Activar el atajo global `Ctrl+Shift+Alt+K`**: ejecuta `ACTIVAR_ATAJO_KALIX.cmd`.

---

## Estructura del proyecto

```text
kalix/
├── kalix_arranque.py             # Punto de entrada ligero, CLI de diagnóstico y spawn aislado
├── kalix_window.py               # Ventana principal, bandeja y coordinación de la Isla
├── kalix_neural.py               # Despachador de intenciones, hilo neural y modo agente
├── kalix_settings.py             # Panel de preferencias y calibración
├── disenos/isla/                 # Componentes de la interfaz Isla (muesca, Spotify, volumen, etc.)
├── llm_router.py                 # Enrutador IA (Antigravity CLI + Ollama) y memoria compartida
├── cli_brain.py                  # Integración con Antigravity CLI (chat y agente)
├── kalix_memory.py               # Memoria vectorial a largo plazo (ChromaDB)
├── kalix_personalidades.py       # Personalidades y contrato de formato para voz
├── voice_engine.py               # Motor STT/TTS (Google STT, Faster-Whisper, Edge TTS, local)
├── voz_local.py                  # Voz offline Piper (Daniela) y respaldo SAPI
├── audio_duplex_experimental.py  # Motor de audio dúplex y cancelación de eco (AEC)
├── audio_duplex_aislado.py       # Proceso aislado para el stream de audio dúplex
├── gestos_camara.py              # Captura de cámara y detector MediaPipe Tasks
├── gestos_engine.py              # Intérprete de gestos y puntero por mano
├── vision_engine.py              # Captura de pantalla y OCR (EasyOCR)
├── system_controller.py          # Control de apps, energía, brillo y utilidades Windows
├── native_ui.py                  # Gestión nativa de ventanas Win32
├── file_controller.py            # Gestión segura de archivos y carpetas
├── terminal_agent.py             # Ejecución de comandos con guardas de seguridad
├── google_agent.py               # Integración con Gmail, Google Calendar y Drive
├── verify_env.py                 # Auditoría completa de dependencias y cerebros IA
├── KALIX.spec                    # Especificación de empaquetado PyInstaller
├── herramientas/                 # Utilidades de diagnóstico (AEC, STT, gestos, isla)
└── tests/                        # Suite automatizada de pruebas (pytest)
```

---

## Pruebas y verificación

Ejecutar la suite completa de regresión:
```powershell
venv\Scripts\python.exe -m pytest -q
```

Verificar todos los subsistemas en tiempo de ejecución (Qt, Isla, MediaPipe, Whisper VAD, voz local, AEC y audio aislado):
```powershell
venv\Scripts\python.exe kalix_arranque.py --comprobar-paquete --guardar-diagnostico diag.json
venv\Scripts\python.exe kalix_arranque.py --comprobar-audio-aislado
```

---

## Compilar el ejecutable (`.exe`)

El proyecto incluye `KALIX.spec` para generar un ejecutable autocontenido con PyInstaller:

```powershell
venv\Scripts\pyinstaller.exe --noconfirm KALIX.spec
```

Validar el binario generado y limpiar los archivos temporales de compilación:
```powershell
Start-Process -FilePath .\dist\KALIX\KALIX.exe -ArgumentList "--comprobar-paquete","--guardar-diagnostico","diag_exe.json" -Wait -PassThru
Remove-Item -Recurse -Force build
```

---

## Privacidad y seguridad

Los archivos locales, credenciales y datos personales están excluidos explícitamente en `.gitignore` y nunca deben subirse al repositorio:

- Secretos y sesiones: `.env`, `credentials.json`, `token.json`, `iot_secrets.json`, `.spotify-session.dpapi`.
- Configuración y estado personal: `kalix_config.json`, `kalix_memoria_sesion.json`, `kalix_brain/`, `*.db`.
- Artefactos pesados: `venv/`, `dist/`, `build/`, `modelos/`.
