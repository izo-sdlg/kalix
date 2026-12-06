# EXE actualizado y continuación de gestos

**Distribución vigente al cerrar las pruebas de uso final:**
75 922 710 bytes, SHA-256
`B21CCC7FEF9E6A9541D58F6F243595488DA839C621403FFADE051D41230BA8E4`.
Incluye botones de gestos en el HUD, arranque visible opcional, retirada
de rótulos de palabra de activación, VAD de Whisper y respaldo español
local por el canal AEC. Suite: 1426 aprobadas, una omitida. Paquete: cero
errores; voz audible, Opera, condiciones ampliadas y convivencia con
centinela confirmadas por el usuario. Respaldo anterior:
`kalix_backups/distribucion_antes_voz_gestos_2026-10-11/KALIX`.
Datos locales conservados. Los estados siguientes son históricos;
ver `PRUEBAS_USO_FINAL_GESTOS_2026-10-11.md` para el cierre actual.

Actualización posterior del mismo día: **cierre del catálogo básico y EXE
nuevo instalado**. Anterior 73, siguiente 80, clic/victoria 83 ejecutaron
sus efectos reales en la guía; puño/freno conservan validaciones anteriores.
1416 tests aprobados y uno omitido. El paquete instalado pasó diagnóstico
sin hardware, con cero errores y ajustes de gestos embebidos comprobados.
SHA-256 nuevo: B02604120F175C33812B480BB650D3D27209AC598FAFCB4DD2C950C095F76591.
Respaldo de la distribución reemplazada: distribucion_antes_gestos_2026-10-11/KALIX.
Datos locales conservados tras autorización explícita del usuario.
Ver `ESTADO_GESTOS_2026-10-11.md` para evidencias y pendientes de ampliación.
Los datos y pendientes que siguen describen la actualización anterior.

Encargo: actualizar el ejecutable antiguo y continuar. Se construyó por
separado y, tras comprobarlo, se sustituyó `dist/KALIX`. El anterior se
conserva íntegro en `kalix_backups/distribucion_anterior_2026-10-11/KALIX`.
Configuración, .env, credenciales/token locales, IoT, base de datos,
memoria y scripts disponibles se copiaron a la nueva distribución. No
se enviaron a terceros ni se mostraron sus contenidos. Perfil nuevo:
audio_backend=aec_continuo, palabra_clave_activa=false, modelo vacío.

EXE: `dist/KALIX/KALIX.exe`, 75 916 805 bytes.
SHA-256: `2F6EC50BEF36E9F615B4B9E853308433AF5CBB9C037F0E9931315BA3E8DAE792`.
Manifest local: `dist/KALIX/COMPILACION_2026-10-11.json`.

## Correcciones necesarias para empaquetar

La primera comprobación falló al importar QtWidgets. El análisis de DLL
mostró que PyInstaller tomó icuuc.dll de Poppler en el PATH de las
herramientas de Codex. Qt usa la ICU de Windows con símbolos sin sufijo;
la DLL de Poppler tenía símbolos de ICU 78. Se excluye esa sombra del
spec; no se modificó Windows ni el entorno global.

La segunda comprobación detectó que MediaPipe 1.x carga dinámicamente el
paquete mediapipe.tasks.c con importlib.resources. Se incorporan su
__init__.py y libmediapipe.dll en la ruta requerida. El detector real
ahora se crea y cierra desde el EXE, sin cámara. Modelo .task y biblioteca
AEC están incluidos. Entrada ligera conservada para Windows spawn.

Diagnóstico definitivo: `kalix_backups/diagnostico_exe_mediapipe_2026-10-11.json`,
exit 0 y cero errores. Comprueba imports de ventana/ajustes, plataforma
Qt, MediaPipe, Whisper, ChromaDB, archivo de modelo, construcción/cierre
del detector, import AEC nativo y spawn/cierre del audio simulado. El hijo
congelado carga el paquete PyQt6 por el hook de PyInstaller; no informa
torch, cv2 ni mediapipe cargados en ese hijo. No se abre ningún dispositivo
en este diagnóstico. No presentar esto como validación física nueva de
voz en el EXE ni como ejecución completa de todas las funciones.

40 tests de arranque/integración/cámara/registro aprobados después de los
cambios del launcher; los otros resultados de suites se solapan.

## Continuación de acciones con gestos

Se preparó `herramientas/probar_acciones_gestos.py`: cámara compartida,
intérprete, señales Qt, despacho y manejadores reales; ninguna voz, IA,
macro ni red. Solo pestaña siguiente/anterior y clic en un botón vacío.
Rechaza acciones si otra ventana está activa, eventos fuera del paso y
clics con puntero fuera del botón. No prueba Win/ubicación en otro monitor.

58: la guía no mostraba cámara y el usuario confirmó que no vio el aviso.
No sirve para aprobar ni juzgar los gestos. Registró puño/pellizcos y
omitió sus acciones; cerró cámara. Se corrigió la guía con vista en espejo,
etiquetas LLAVE/ACTORA, avisos grandes y avance manual mediante LISTO.

El usuario pidió detener el control de ChatGPT sobre ratón/teclado. Se
detuvieron las llamadas a computer-use y se reinició su kernel. Puede
pulsar Escape para cerrar el control; compilar y los botones propios de
la guía no dependen de ese control. No retomar entradas UI sin encargo.

60: usuario confirmó que veía cámara, etiquetas y aviso, y deslizaba la
ACTORA. No se reconoció el primer deslizamiento a la derecha. Durante ese
paso se registraron pellizcos y una intención anterior, todas omitidas.
No hubo efecto de pestaña ni clic; cerró cámara/gestos. No es aprobación
de acciones reales ni motivo para culpar al usuario. No repetirla ahora.

Estas dos tomas tenían eventos pero no la trayectoria completa; no se
puede determinar por ellas dónde falló desplazamiento/identidad/tiempo.
Se añadió registro v2 de landmarks antes del primer fotograma del bucle,
con fase/paso y parámetros, para una reproducción posterior sin webcam.
Nunca se guardan imágenes. Esa corrección se comprobó construyendo la
UI sin dispositivos; no se lanzó otra toma física. No modificar umbrales
a ciegas ni reconstruir datos que no se capturaron.

Pendiente concreto: diagnosticar el deslizamiento no reconocido y luego
aprobar los efectos reales. Las tomas anteriores de gestos/voz/freno
se conservan; no empezar otra cadena de pruebas repetidas. El EXE quedó
actualizado, pero no se declara terminado todo el control por gestos.
