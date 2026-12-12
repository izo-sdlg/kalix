<div align="center">

# KALIX

**Asistente personal de escritorio para Windows** con interfaz **Isla dinámica en PyQt6**, **audio dúplex con cancelación de eco (AEC)** en proceso aislado, **cerebro híbrido Chat + Agente** (Antigravity CLI + Ollama), **control por gestos 3D** y automatización real del sistema.

[![Release](https://img.shields.io/github/v/release/izo-sdlg/kalix?label=Release&color=4fd18b&style=flat-square)](https://github.com/izo-sdlg/kalix/releases/latest)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white&style=flat-square)](#requisitos-previos)
[![Platform](https://img.shields.io/badge/Windows-10%20%2F%2011-0078D6?logo=windows&logoColor=white&style=flat-square)](#descarga-rápida-portable)
[![UI](https://img.shields.io/badge/UI-PyQt6%20Isla-41CD52?logo=qt&logoColor=white&style=flat-square)](#vistas-reales-de-la-interfaz-isla)
[![Tests](https://img.shields.io/badge/Tests-1%2C699%20passed-2ea44f?style=flat-square)](#pruebas-y-verificación)

<br />

<img src="docs/media/kalix-isla-hero.gif" alt="Demostración animada real de la Interfaz Isla de KALIX" width="840" />

*Animación capturada directamente desde los widgets PyQt6 reales de KALIX: reposo, escucha dúplex con AEC, barra de progreso híbrida del agente (Forma A / Forma B / Listo 100%) e Isla expandida.*

</div>

---

## ¿Qué diferencia a KALIX de otros asistentes open-source?

La mayoría de repositorios de asistentes en Python son un bucle simple de `speech_recognition` + llamada a una API en consola. **KALIX está diseñado como un producto de escritorio completo**:

| Capacidad | Asistente Python típico | **KALIX** |
|---|---|---|
| **Interfaz** | Consola negra o ventana estática básica | **Isla dinámica flotante (`PyQt6`)** anclada al borde superior, con muesca viva, barra de progreso híbrida, Spotify Connect, mezclador por app y **Modo Juego** silencioso |
| **Audio y voz** | *Half-duplex*: se sorda al hablar o se escucha a sí mismo | **Audio dúplex real con AEC continuo en proceso aislado** (puedes interrumpirlo a mitad de frase), Google STT + respaldo offline **Faster-Whisper / Silero VAD** y voz local **Piper (Daniela)** |
| **Cerebro e inteligencia** | Solo chat textual sin contexto ni herramientas | **Chat rápido + Agente autónomo (`agy` CLI)** con acceso real a archivos/código, respaldo 100% offline con **Ollama**, memoria semántica **ChromaDB** y **memoria de sesión compartida** |
| **Entrada multimodal** | Solo teclado o solo micrófono | **Voz + texto + gestos de mano por cámara (`MediaPipe Tasks`) + OCR de pantalla (`EasyOCR`)** + atajo global `Ctrl+Shift+Alt+K` |
| **Seguridad** | Ejecuta `os.system` o borra sin preguntar | **Confirmaciones visuales en la Isla** antes de correos o acciones destructivas, filtros anti-comandos peligrosos en terminal, agente confinado y papelera segura (`Send2Trash`) |
| **Calidad e ingeniería** | Scripts sin tests | **1,699 pruebas automatizadas (`pytest`)**, autodiagnóstico nativo (`--comprobar-paquete`) y ejecutable `.exe` portable verificado |

---

## Vistas reales de la Interfaz Isla

<div align="center">
  <img src="docs/media/kalix-vistas.png" alt="Vistas reales de la Interfaz Isla de KALIX" width="880" />
</div>

- **01 · Inicio:** estado en vivo del asistente, tarjeta interactiva de Spotify y temporizador de **Enfoque** (Pomodoro) controlable sin salir de la Isla.
- **02 · Reproductor Spotify:** carátula, progreso y controles de reproducción + **Spotify Connect** integrados en la propia muesca.
- **03 · Escritorio:** bandeja de Gmail, historial de portapapeles de la sesión y zona para soltar o adjuntar archivos locales al encargo.
- **04 · Sistema:** CPU/RAM en vivo, **mezclador de volumen individual por aplicación** y **Modo Juego** para suprimir avisos mientras juegas.

---

## Espectros reactivos 3D y 6 paletas visuales

<div align="center">
  <img src="docs/media/kalix-espectro-paletas.gif" alt="Espectros reactivos 3D y las 6 paletas de KALIX" width="840" />
</div>

El motor visual `EspectroWidget` procesa **64 bandas de audio/voz en tiempo real** con 6 formas (`Enjambre 3D`, `Núcleo`, `Aro`, `Dial`, `Vector`, `Lineal`) y **6 paletas** (`Nácar`, `Glaciar`, `Kalix`, `Fósforo`, `Hielo`, `Nébula`) que adaptan toda la interfaz, los paneles translúcidos y los indicadores de estado.

---

## Simulaciones de uso real

### 1 · Agente autónomo + memoria compartida (sin repetir rutas)

```text
Tú     ▸ "Programa un Pac-Man en un HTML en mi escritorio y ábrelo"
KALIX  ▸ [Isla → Forma A 18% "Iniciando agente…" → 64% "Creando pacman.html…" → 100% Listo]
       ▸ Abre C:\Users\<tu-usuario>\Desktop\pacman.html automáticamente y registra el contexto local.

Tú     ▸ "Corrige los fantasmas, solo el rojo se mueve"
KALIX  ▸ Hereda la carpeta del escritorio y el archivo pacman.html sin que tengas que repetirlos,
         aplica la corrección y guarda el avance en memoria compartida (chat + agente).

Tú     ▸ "Ábrelo de nuevo"
KALIX  ▸ Lo reabre al instante en local sin volver a gastar una llamada a la IA.
```

### 2 · Interrupción natural en vivo (Audio Dúplex + AEC)

```text
KALIX  ▸ "La teoría de la relatividad formulada por Albert Einstein se divide en..."
Tú     ▸ (hablas encima sin pulsar nada) "Para, mejor abre Spotify y pon lo-fi"
AEC    ▸ Cancela la propia voz de KALIX en el proceso de audio aislado y detecta tu voz real.
KALIX  ▸ Frena la locución al instante y lanza el despachador local → Spotify reproduciendo.
```

### 3 · Seguridad con confirmación visual antes de actuar

```text
Tú     ▸ "Manda un correo a ana@ejemplo.com diciendo que mañana nos vemos a las 10"
KALIX  ▸ No envía nada a ciegas: muestra el borrador (destinatario, asunto y cuerpo)
         en el panel de Confirmaciones de la Isla y espera tu "Confirmo" o clic explícito.
```

---

## Arquitectura del sistema

```mermaid
flowchart LR
    subgraph Entrada["Entrada Multimodal"]
        MIC["Micrófono + Audio Dúplex<br/>(proceso aislado + WebRTC AEC)"]
        CAM["Cámara<br/>(MediaPipe Tasks · Gestos)"]
        SCR["Pantalla<br/>(mss + EasyOCR)"]
        UI_IN["Isla PyQt6 / Atajo<br/>Ctrl+Shift+Alt+K"]
    end

    subgraph Nucleo["Núcleo KALIX (kalix_neural.py)"]
        STT["VoiceEngine STT<br/>Google STT · Faster-Whisper · Silero VAD"]
        DISP["Despachador Local<br/>+ Rescate de Intenciones"]
        ROUTER["LLMRouter<br/>Antigravity CLI (Chat/Agente) · Ollama"]
        MEM["Memoria Híbrida<br/>ChromaDB + Sesión Compartida"]
    end

    subgraph Salida["Acción y Respuesta"]
        TTS["Voz TTS<br/>Edge TTS · Piper Daniela · SAPI"]
        ISLA["Interfaz Isla PyQt6<br/>Progreso Híbrido · Spotify · Mascota"]
        WIN["Control Windows<br/>Apps · Ventanas · Terminal Segura · Google · RGB · IoT"]
    end

    MIC --> STT --> DISP
    UI_IN --> DISP
    CAM --> DISP
    SCR --> DISP
    DISP <--> ROUTER
    ROUTER <--> MEM
    DISP --> WIN
    DISP --> TTS --> MIC
    DISP --> ISLA
```

---

## Descarga rápida (portable)

Si solo quieres probar KALIX en Windows 10/11 (64 bits) **sin instalar Python ni dependencias**:

1. Descarga **`KALIX-v1.0.0-win64.zip`** desde la sección [**Releases**](https://github.com/izo-sdlg/kalix/releases/latest).
2. *(Opcional)* Verifica el archivo con `SHA256SUMS.txt`:
   ```powershell
   Get-FileHash .\KALIX-v1.0.0-win64.zip -Algorithm SHA256
   ```
3. Descomprime el `.zip` y ejecuta **`KALIX\KALIX.exe`**.
4. Asegúrate de tener **Antigravity CLI (`agy`)** con sesión iniciada y/o **Ollama** corriendo en local (`ollama serve`).

---

## Instalación desde código fuente

### Requisitos previos
- **Windows 10 u 11** (64 bits) y **Python 3.11+**.
- **FFmpeg** en el `PATH`:
  ```powershell
  winget install Gyan.FFmpeg
  ```
- **Cerebro de IA** (al menos uno): **Antigravity CLI (`agy`)** con sesión iniciada y/o **Ollama** en local (`ollama serve` + un modelo como `phi3:latest`).

### Pasos
```powershell
git clone https://github.com/izo-sdlg/kalix.git
cd kalix
py -3.11 -m venv venv
venv\Scripts\python.exe -m pip install --upgrade pip
venv\Scripts\python.exe -m pip install -r requirements.txt
```

*(Opcional)* Descarga el modelo de gestos de MediaPipe y crea tu `.env` local:
```powershell
venv\Scripts\python.exe herramientas/probar_gestos.py --descargar
copy .env.example .env
venv\Scripts\python.exe verify_env.py
```

### Lanzadores incluidos
- `INICIAR_KALIX.cmd` — inicia KALIX sin ventana de consola (`pythonw.exe kalix_arranque.py`).
- `ALTERNAR_KALIX.cmd` — abre o cierra la instancia activa con animación.
- `ACTIVAR_ATAJO_KALIX.cmd` — activa el atajo global **`Ctrl+Shift+Alt+K`** en segundo plano.

---

## Estructura del proyecto

```text
kalix/
├── kalix_arranque.py             # Entrada ligera, diagnóstico CLI y proceso aislado
├── kalix_window.py               # Ventana principal, bandeja y coordinación de la Isla
├── kalix_neural.py               # Despachador de intenciones, hilo neural y modo agente
├── kalix_settings.py             # Panel de preferencias y calibración de audio/voz
├── disenos/isla/                 # Componentes PyQt6 de la Isla (muesca, Spotify, volumen, etc.)
├── llm_router.py                 # Enrutador IA (Antigravity CLI + Ollama) y memoria compartida
├── cli_brain.py                  # Integración con Antigravity CLI (chat rápido y modo agente)
├── kalix_memory.py               # Memoria vectorial a largo plazo (ChromaDB)
├── kalix_personalidades.py       # 7 personalidades y contrato de salida para voz
├── kalix_espectro.py             # Espectros 3D/FFT reactivos (6 formas)
├── kalix_paletas.py              # 6 paletas visuales unificadas
├── voice_engine.py               # STT/TTS (Google STT, Faster-Whisper, Edge TTS, local)
├── voz_local.py                  # Voz offline Piper (Daniela) y respaldo Windows SAPI
├── audio_duplex_experimental.py  # Motor de audio dúplex y cancelación de eco (AEC)
├── audio_duplex_aislado.py       # Subproceso aislado para el stream PortAudio/AEC
├── gestos_camara.py              # Cámara y detector MediaPipe Tasks
├── gestos_engine.py              # Intérprete de gestos y puntero por mano
├── vision_engine.py              # Captura de pantalla y OCR (EasyOCR)
├── system_controller.py          # Control de apps, ventanas, energía y utilidades Windows
├── terminal_agent.py             # Terminal con filtros anti-comandos destructivos
├── verify_env.py                 # Auditoría completa de dependencias y cerebros IA
├── KALIX.spec                    # Empaquetado PyInstaller para KALIX.exe
├── docs/media/                   # Animaciones y capturas reales usadas en este README
└── tests/                        # Suite automatizada de pruebas (1,699 tests)
```

---

## Pruebas y verificación

```powershell
# Suite completa de regresión
venv\Scripts\python.exe -m pytest -q

# Autodiagnóstico nativo de todos los subsistemas (Qt, Isla, MediaPipe, Whisper VAD, Daniela, AEC)
venv\Scripts\python.exe kalix_arranque.py --comprobar-paquete --guardar-diagnostico diag.json
venv\Scripts\python.exe kalix_arranque.py --comprobar-audio-aislado
```

### Compilar el ejecutable (`.exe`)
```powershell
venv\Scripts\pyinstaller.exe --noconfirm KALIX.spec
Start-Process -FilePath .\dist\KALIX\KALIX.exe -ArgumentList "--comprobar-paquete","--guardar-diagnostico","diag_exe.json" -Wait -PassThru
Remove-Item -Recurse -Force build
```

---

## Privacidad y seguridad

Todos los archivos con credenciales, sesiones o datos personales están excluidos en `.gitignore` y nunca se versionan:

- **Secretos y sesiones:** `.env`, `credentials.json`, `token.json`, `iot_secrets.json`, `.spotify-session.dpapi`.
- **Estado y memoria local:** `kalix_config.json`, `kalix_memoria_sesion.json`, `kalix_brain/`, `*.db`.
- **Artefactos pesados:** `venv/`, `dist/`, `build/`, `modelos/`.
