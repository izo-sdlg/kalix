# Continuidad: gestos de manos y anti-eco de KALIX

Guardado el 04/10/2026, zona America/Lima, para continuar en otro chat.
Proyecto: `C:\Users\USUARio\Documents\kalix` (Windows, PowerShell).

## Encargo y punto de partida

El usuario quiere terminar el control por gestos, programar autónomamente lo
que no necesita su intervención y participar en las pruebas físicas cuando
hagan falta. El trabajo actual es cerrar la convivencia con voz/anti-eco;
después se retoman las pruebas pendientes de gestos. No comenzar otra vez
desde cero ni dar por terminado el proyecto por los resultados parciales.

El usuario pidió cambiar de chat para no saturar su memoria y guardar el
estado y los siguientes pasos. Este archivo es el traspaso; no se ha creado
automáticamente otro chat ni se ha enviado un mensaje a uno existente.

Hay muchos cambios locales previos y archivos nuevos de otros trabajos.
Inspeccionar antes de editar y conservarlos: no resetear, limpiar, revertir,
reemplazar el árbol ni hacer commits sin encargo. No se encontró AGENTS.md
en la revisión de esta sesión; comprobar instrucciones aplicables al retomar.

## Qué hay que hacer ahora

Continuación más reciente del 11/10:
CIERRE BÁSICO: anterior 73, siguiente 80, clic/victoria 83 con efectos
nativos aprobados; puño/freno conservan sus pruebas anteriores.
1416 tests finales aprobados, uno omitido por enlace simbólico sin permiso.
EXE nuevo instalado en dist/KALIX y diagnóstico final sin errores;
respaldo en distribucion_antes_gestos_2026-10-11/KALIX, perfil conservado.
El usuario autorizó explícitamente instalar y conservar sus datos tras
rechazo inicial del auto-review. No queda sonda ni cámara activa.
Pendientes: ampliar condiciones y uso del EXE en otras aplicaciones.
Los párrafos que siguen conservan la evolución previa de esta sesión.
`ESTADO_GESTOS_2026-10-11.md` conserva la suite completa y el diagnóstico
reproducible de 64–66. La cámara funciona fuera del entorno restringido;
la guía se corrigió para papeles visibles, preparación automática,
primera dirección libre, foco y tiempo desde INICIAR. 1415 tests finales
aprobados y uno omitido por permiso de enlace simbólico en Windows (estado intermedio).
Anterior ya tiene efecto real aprobado en 73. Se añadió recorrido corto
para índice confirmado y tolerancia breve de su pose, comprobados con
grabaciones y tests, manteniendo candado y umbral general. La toma 80
continúa solo derecha/clic/victoria con participación autorizada. No iniciar otra
sonda mientras conserve la cámara ni presentar las tomas anteriores
como efectos aprobados. Hay una variante --solo-ventana preparada
para victoria entre monitores sin repetir pestañas/clic.

### Actualización de esta continuación (prevalece sobre el punto de partida)

Antes de leer la evolución histórica, atender esta corrección vigente:
**ÚLTIMA CONTINUACIÓN 11/10: EXE ACTUALIZADO, GESTOS AÚN PENDIENTES.**
Nuevo `dist/KALIX/KALIX.exe` instalado y comprobado con Qt/plataforma,
MediaPipe/detector nativo/modelo, Whisper/ChromaDB, AEC nativo y spawn
de audio simulado. Perfil conservado con AEC y sin palabra. Antiguo
respaldado en `kalix_backups/distribucion_anterior_2026-10-11/KALIX`.
Se arreglaron ICU de Poppler colada por PATH y recurso dinámico Tasks C.
No abrió hardware la comprobación del paquete; no equivale a nuevo test
físico de todas las funciones. Ver `ACTUALIZACION_EXE_2026-10-11.md`.
Sonda acciones 58 inválida: usuario no veía cámara/aviso. Sonda 60 con
guía corregida: usuario sí veía cámara/roles/aviso y deslizó ACTORA, pero
no llegó el primer siguiente. Solo clics/anterior omitidos, ningún efecto.
No aprobar acciones reales ni repetir automáticamente ahora. Faltaron
trayectorias en esas tomas; se añadió registro v2 completo a la sonda para
diagnóstico/reproducción posterior, comprobado solo sin dispositivos.
No queda sonda activa. Usuario pidió dejar de controlar su ordenador:
no más entradas de computer-use; kernel reiniciado. Puede cerrar overlay
con Escape. La siguiente guía usa botones manuales propios del usuario.

**ESTADO VIGENTE 11/10/2026: PALABRA RETIRADA POR EL USUARIO.**
La toma 56 reconoció ambas llamadas y descartó el turno viejo, pero el
usuario confirmó que tuvo que repetir «Hey Kalix» varias veces. NO es
aprobación de comodidad ni detección al primer intento. Solicitó quitarla
y poder interrumpir con cualquier pregunta u orden mientras KALIX habla.
Implementado: retirada de la puerta y de sus controles del panel; incluso
una configuración vieja con palabra activa se ignora. Toda petición
normal pasa por anti-eco, corta la voz y sustituye el turno anterior.
«Para» conserva el corte. El flujo vuelve al probado físicamente en 42;
no pedir otra tanda de palabra ni entrenar Kalix/Jarvis por iniciativa.
402 tests afectados aprobados con conversación abierta y regresiones
de AEC/ajustes/cola/gestos. Se conservan los WAV/JSON de 56 y su límite.
El AEC continuo comprobado queda seleccionado en kalix_config.json de
este equipo: Voice.audio_backend=aec_continuo. VoiceEngine lo recupera
al iniciar sin bandera especial; no graba audio en el producto. La opción
de sonda tiene prioridad. Si falta la biblioteca seleccionada, falla
con explicación en vez de volver al eco en silencio. Instalaciones nuevas
mantienen backend normal por defecto. INICIAR_KALIX.cmd abre el código
actual con el launcher ligero para Windows spawn. KALIX.spec incluye la
biblioteca disponible para futuros builds; NO se recompiló el EXE anterior.
Gestos: la toma 49 muestra LLAVE Open_Palm con permiso válido durante los
dos extras (22,075 y 30,204 s). Son movimientos de preparación con permiso
abierto; no afirmar que ambos se debieron al único olvido reconocido por
el usuario. La limitación queda explícita: cerrar LLAVE al recolocar. No
alterar umbrales para ocultar estos eventos ni exigir manos en escritorio.
Acciones reales en otras ventanas siguen pendientes; pruebas anteriores
de freno/macro usaban salida aislada. No declarar todo KALIX validado.

**ENCARGO MÁS RECIENTE: terminar pendientes y llamar «Hey Kalix», no
«Hey Jarvis».** Implementada llamada por transcripción Whisper local,
sin renombrar un modelo acústico. Código y configuración del proyecto
usan `hey_kalix`; `palabra_clave_activa` sigue false para conservar la
conversación abierta. La llamada sola cancela voz/TTS pendiente y turno
IA, sin mandar el nombre al chat; nombre + orden usa la misma captura.
Si se exige palabra, la llamada sola permite una orden durante 8 s;
«para» no exige nombre. Filtro anti-eco antes de despertar/cortar;
lectura inicial sin hotwords y selección pareada conservada. Ese modo
no recurre a Google si Whisper falla. La UI explica su latencia y
deshabilita sensibilidad/VAD acústicos para hey_kalix.
419 tests de regresión afectados aprobados; después 110 tests de
Hey Kalix/ajustes/STT aprobados con nuevos casos pareados/freno. Se
solapan; no sumar. Sonda preparada por defecto para Hey Kalix, no
iniciada. Jarvis queda solo como comparación histórica explícita.
Reproducción 55: Whisper small real, caché local, sin hotwords,
3/3 llamadas sintéticas españolas y 0 activaciones en 18 contrastes
(10 capturas anteriores + 8 negativos sintéticos). 3/3 llamadas de
voz inglesa fallan como «Kalex»; no ampliar a parecidos arbitrarios.
Se admiten Calix/Cálix/Calyx, con límites de palabra, y se equiparan
también en el filtro de eco. Transcripción ~1 s, además de cierre de
frase/carga inicial. NO demuestra corte cómodo con la voz del usuario
ni con eco real de altavoz para esta llamada nueva. No lanzar otra
tanda ahora: código/reproducciones terminados; una validación final
breve de esta variante será distinta de repetir los fallos de Jarvis.
Detalle: `PRUEBAS_HEY_KALIX_2026-10-04.md`.

**CORRECCIÓN DEL USUARIO AL FINAL DE ESTA TANDA:** siente repeticiones sin
avance y confirma que no puede asignar las manos apoyadas en escritorio
con ese ángulo. Se detuvo la tanda; NO lanzar más pruebas físicas ahora.
El modo gestual deliberado usa manos levantadas; teclado/ratón naturales
son otra condición, donde perder actora debe cerrar permiso. No convertir
esa limitación de postura/encuadre en una cadena de recolocaciones y pruebas.
Consolidar resultados y avanzar primero mediante código/reproducciones.
53 terminó con error interno de MediaPipe y error al cerrar detector; no
generó JSON. No es aprobación ni evidencia contra el usuario. No queda
sonda activa. Se arregló limpieza para intentar todos los recursos y
guardar informe aun si close falla, conservando el error de proceso.
51 tests de sondas/postura aprobados después del arreglo de limpieza;
325 de audio/neural/gestos antes de los últimos cambios de sonda, sin sumar
ambas suites como si fueran conjuntos disjuntos.

**Resultados que se conservan:** no repetir
gracia, karaoke/orbe ni freno/macro desde cero: 41–43 ya se hicieron.
AEC opcional integrado y selección STT por confianza, con errores normales
de reconocimiento aún presentes; preferencia normal/backend sin cambiar.
Palabra clave NO aprobada: 44–48 fallaron. Nueva variante pareada solo de
laboratorio lista (`--solo-palabra --palabra-pareada --umbral-palabra 0.1`),
sin prueba física; offline 3 positivos conocidos y cero en 416 s de
contraste. No pedir otra repetición del mismo ensayo fallido en esta tanda.
325 pruebas afectadas aprobadas. Gestos 49: 6/6 golpes, cero en regresos,
dos extras de preparación pendientes. 50: 3/3 pellizcos, cero extras;
inputs seguros con pérdida de actora, aún falta ambas manos visibles.
51 terminó: 300 s, 3175 fotogramas, cero intenciones, pero solo 21 % de
mano visible; NO aprueba exposición suficiente. No queda sonda activa.
Usuario confirma que puede orientar cámara hacia teclado/ratón conservando
posición habitual del micrófono. Vista previa 60 s terminada: 1796
fotogramas, 96,9 % con mano, 1282 con dos manos. No es intención gestual
ni convivencia con voz (preview a 30 fps, sondas/producto ~15).
52 terminada, solo teclado/ratón: cero intenciones; 195 teclas, 534
movimientos y 30 pulsaciones. Dos manos 35/315 teclado, 0/213 ratón;
usuario confirmó ACTORA fuera/cortada. Reproducción cero diferencias.
Segunda preview 40 s terminada: 816/1181 con dos manos; no prueba inputs.
53 ya terminada por error de MediaPipe, sin JSON; se cierra esta tanda.
Su variante --inputs-con-pareja pausa sin permiso, pero NO se insiste con
manos apoyadas ni se trata la nueva condición como criterio obligatorio.
También registra actividad_con_permiso; no atribuye teclas de pausas al
tiempo de pareja. 50 tests de sonda/postura aprobados tras esos cambios.
No combinar otra sonda de cámara. --solo-inputs evita repetir pellizcos;
48 tests de sondas/postura aprobados después de esa opción y stdout directo.
Después: resolver preparación y encuadre, luz/distancia/orientación,
validar nueva palabra pareada cuando corresponda, y acciones reales en
entorno controlado. Conservar todos los cambios y audios; no hacer commits.

### Evolución y detalle de esta continuación (estados anteriores incluidos)

**RETOMADO por el usuario después de comer.** La toma 39 de
preguntas en gracia se interrumpió con Ctrl+C; no generó informe y NO es
una validación. Al retomar, leer primero el informe de pruebas continuo.
40 atendió las dos preguntas tras voz, pero la relectura cruda empeoró
Marie Curie que el residual había reconocido bien. Primera pregunta sin
contexto de gracia registrado; segunda sí. Usuario confirmó completas,
una vez y posición habitual. Variante nueva: seleccionar entre crudo y
residual por logprob media de la primera pasada sin hotwords, preferir
residual ante empate o confianza ausente. No activar backend por defecto.
Comparación offline de 35/38/40 recupera las dos órdenes perdidas de 35,
conserva la pregunta larga de 38 y Marie Curie de 40; esto no demuestra
precisión universal. Validación física de la selección pendiente.

**Último estado posterior:** 41 registra ambas preguntas en gracia;
qué hora es correcta, Marie Curie mal igual en ambos audios, usuario
completas/cómodas. 42 ventana/listen/encolar/worker reales: turno anterior
invalidado y resultado tardío descartado, para cancela sin reiniciar voz.
Usuario confirmó comodidad, karaoke acompañando voz y orbe reactivo.
43 puño/freno con voz y motor de macro real de salida AISLADA: todos los
checks aprobados; puño conserva voz/macro, freno corta ambos, sin pulsaciones
tardías y entradas liberadas. Usuario confirmó comportamiento.
44 palabra hey_jarvis sobre residual FALLÓ: activación tardía tras repetir,
resultado anterior llegó a publicarse. No aprueba palabra clave.
Se corrigió cancelación de turno al detectar palabra incluso sin frase
posterior, y se conserva evidencia de interrupción en el texto.
Ahora palabra clave lee PCM crudo pareado del mismo dueño; STT sigue
residual/selección de confianza. 44 tests dirigidos posteriores aprobados.
45 FALLÓ también: usuario repitió al no cortar. No grabó WAV porque la
carpeta no se creó; se corrigió y se comprobó creación exclusiva y tres
WAV alineados. Su cancelación al cerrar NO acredita detección, aunque el
informe antiguo marque palabra_cancela_turno: se corrigió ese falso positivo.
46 y 47: una sola vez confirmada, no detectadas con 0,50 y 0,30; crudo
offline máximo 0,361/0,132, residual 0,058/0,027. Se guarda telemetría.
34/36/35/38/41 reproducidas en detector real: 416 s de contraste, máximo
con VAD 0,0134. Candidato 0,10 solo en sonda, NO en preferencias. 48
FALLÓ también, una vez confirmada: máximo en vivo crudo cercano a 0,01;
offline crudo con VAD 0,017 y residual 0,277. En esta muestra residual
conserva mejor la palabra; no asumir siempre mejor crudo. Los contrastes
residuales 34/36/35/38/41 tampoco llegan a 0,10 (máximo 0,0209), lo que
prepara evaluar ambas entradas con contextos separados, NO aprobación
física ni ajuste definitivo. No pedir más repeticiones del mismo modelo
en esta tanda. Cámara/hijo/escucha/listener de 48 cerrados sin error.
49 terminada: seis golpes correctos, regresos sin extras, 93–98 % cobertura.
Dos intenciones extra en preparación de pasos 1/2, llave Open_Palm y
permiso activo. Usuario cerró llave menos en una recolocación: preparación
no aprobada; no atribuir ambos eventos sin certeza a ese descuido.
Reproducción: ocho intenciones, cero diferencias; no cambiar parámetros.
50 terminada: tres pellizcos, una intención cada uno; cero extras en
apertura/liberación/movimiento. 1404 fotogramas, reproducción tres eventos
sin diferencias. 209 teclas, 250 movimientos y 7 pulsaciones de ratón,
sin intenciones gestuales. Al ratón actora fuera de detección y permiso
cerrado, llave visible: no acredita input con ambas manos en cuadro.
Respuesta del usuario 'ai' a pregunta compuesta: no asegurar todos los
detalles de comodidad/visibilidad sin confirmación inequívoca.
51 terminada: silencio gestual 5 minutos, 3175 fotogramas, cero intenciones.
Mano visible 21 % (63 s estimados por cobertura): exposición insuficiente,
no aprobación del silencio ni tasa general de falsos. Se corrigieron avisos
de CLI para que stdout con pipe muestre inicio/cobertura en directo.
No queda toma activa. Esperar ajuste/limitación física de cámara antes
de repetir actividad natural; no exigir alejarse del micrófono.
Revisar informe/procesos antes de otra toma. Palabra comparada offline
con ambos canales separados: 3/3 positivos y 0/5 contrastes (416 s),
informe palabra_pareada_offline_2026-10-04_48.json. NO validación física.
Variante pareada preparada: DetectorPalabraClavePareado mantiene dos
contextos/VAD independientes, stream leído una sola vez; solo sonda
`--solo-palabra --palabra-pareada --umbral-palabra 0.1` futura, NO ejecutada.
Suite afectada final 325 aprobados (aifc/audioop deprecados).
Cancelación por
cierre no cuenta; sonda termina tras 12 s si no detecta. Se corrigió también
BrokenPipe de unload al cerrar TTS: libera MP3 aunque el IPC ya cerró.
318 tests de suite afectada antes del último ajuste de cierre; 51 dirigidos
después, incluida regresión del MP3 y hilo sin excepción durante apagado.
Preferencia habitual
de palabra clave sigue inactiva; solo la sonda la activa temporalmente.
Arranque opcional integrado: `kalix_arranque.py --aec-biblioteca
kalix_backups/aec_laboratorio/pywebrtc_0_2_0`, sin guardar preferencias.
Suite completa antes de últimos cambios de palabra/macro: 292 aprobados.
32 macro/gestos después de corregir arnés antiguo sin stub de señal gestual.
Próximos: cerrar palabra clave, luego pendientes de gestos (ida/regreso,
pellizco, silencio prolongado, luz/distancia/orientación, centinela e inputs
reales controlados). No declarar validada una acción externa por contarla.
Última variante: `--stt-crudo-validado`, puerta/primera lectura residual,
relectura de las mismas muestras crudas tras filtro/fusible y corte.
36: silencio confirmado, cero ecos/autocortes. 37: cortes cómodos y cinco
textos correctos reales, recuento automático inválido por espera antigua;
última relectura cancelada por la sonda. 38: espera corregida, cancela y
pregunta larga exactos; Marie Curie con errores también en crudo. Usuario
confirmó tres frases completas, una vez y cómodas. Suite completa 284 tests
antes de los últimos cambios de guion; 43 tests de medición tras gracia.
Entrada ligera `kalix_arranque.py` preparada, spawn simulado cerrado sin
módulos pesados; spec apunta a ella. Backend normal todavía sin activar.
Siguiente: repetir gracia (nuevo nombre/directorio, 39 incompleta puede
tener archivos), luego convivencia neural, karaoke/orbe/palabra clave y
cancelación de tareas/macros. No declarar anti-eco cerrado.

Leer `PRUEBAS_ANTIECO_CONTINUO_2026-10-04.md`: ya se implementó AEC
continuo experimental con dueño de audio en proceso aislado. El producto
normal conserva pygame y la puerta original; no se cambiaron preferencias.
278 tests afectados aprobados. La toma 33 confirmó en ventana real que el
puño conserva la voz y Ctrl+Shift+Q la corta. La toma 34 dio cero ecos y
cero autocortes, con tres respuestas completas y silencio confirmado.
La 35 dio 6/6 cortes pero solo 4/6 textos correctos: «abre Spotify» y
«qué hora es» se perdieron. Comparar muestras crudas/residuales guardadas
antes de aceptar el backend; no declarar resuelto ni atribuir el error
automáticamente al usuario o a los gestos. Queda integración normal,
entrada ligera para Windows spawn/empaquetado, preguntas en gracia y los
contratos físicos restantes. Los registros 22–35 son posteriores al estado
histórico que sigue. No repetir desde cero las tomas ya confirmadas.

**Corregir el anti-eco sin exigir que el usuario grite, repita o se acerque
al micrófono.** El eco reapareció en pruebas actuales con altavoces, también
sin cámara ni MediaPipe. No está demostrado que sea una regresión causada
por gestos. Aumentar la puerta de energía no resolvió eco y comodidad a la vez.

Orden de trabajo para el nuevo chat:

1. Leer este archivo y la actualización inicial de `PLAN_ANTIECO.md`.
   Leer las secciones finales de `PRUEBAS_GESTOS_2026-10-04.md`; el resto
   del plan anti-eco contiene resultados históricos que no sustituyen los actuales.
2. Revisar el camino real de `voice_engine.py`: `listen`, `_es_eco`,
   `_lo_que_sonaba`, `_apuntar_lo_dicho`, `_limpiar_texto`, fusible,
   segunda pasada y cancelación. Revisar las herramientas y sus informes.
3. Sin intervención humana: organizar los casos textuales medidos como
   regresiones de diagnóstico, contrastándolos con órdenes nuevas, preguntas
   normales y frases de corte. Determinar qué cambio puede separar mejor
   voz propia y voz del usuario. Preparar e implementar una solución
   justificable, manteniendo el contrato de interrupción del plan.
   Si hace falta una técnica acústica, revisar la arquitectura y dependencias
   antes de añadirla; todavía no se eligió ni implementó AEC/VAD nuevo.
4. Ejecutar las pruebas automatizadas afectadas. No bajar la contención
   global ni añadir una lista de frases prohibidas solo para hacer pasar
   los ejemplos. No presentar los casos textuales como validación acústica:
   las sondas actuales no guardaron audio.
5. Después, coordinar nuevas tomas físicas: silencio con voz y gestos activos,
   interrupciones desde la posición habitual, sin repetir ni alzar la voz,
   órdenes normales además de «para/cállate/cancela», preguntas y gracia.
   Exigir reproducción real, exposición con permiso gestual y limpieza final.
6. Solo aceptar un cambio del producto si mejora el eco conservando
   interrupciones cómodas y los contratos existentes. Actualizar informes
   y retomar los pendientes de gestos indicados más abajo.

Ahora no hay una prueba en marcha ni preguntas pendientes. Cámara y escucha
de las últimas sondas terminaron; la toma 21 registra todos sus hilos
inactivos y cero suscriptores. La siguiente prueba física se anuncia primero.

## Lo que acaba de medir la voz

Condiciones: altavoces y volumen habitual, micrófono predeterminado Windows,
umbral manual del Panel **500**, voz `es-MX-DaliaNeural`, volumen +0 y
velocidad +0, Whisper small int8 local, segunda pasada activa con 22 palabras,
palabra clave inactiva. Multiplicador del producto **2,0** (puerta 1000
cuando la escucha empieza con voz propia). Se conserva ese valor original.
Los valores 3 y 2,5 se aplicaron solo a las instancias de diagnóstico;
no se guardaron preferencias ni se cambió esa constante del producto.

| Toma | Condición | Resultado |
|---|---|---|
| 17 | Gestos/cámara, puerta 1000 | 2 ecos, 2/3 autocortes; 27,26 s de audio, 332 inferencias con permiso durante audio |
| 18 | Otro proceso sin cámara ni MediaPipe, puerta 1000 | 2 ecos, 1/3 autocortes; 37,62 s de audio |
| 19 | Gestos/cámara, puerta temporal 1500 | 0 ecos y 0/3 autocortes en tres respuestas; 45,16 s de audio, 555 inferencias con permiso |
| 20 | Interrumpir con puerta temporal 1500 | 6/6 cortes, 5/6 transcripciones correctas automáticas; falló comodidad |
| 21 | Gestos/cámara, puerta temporal 1250 | 1 eco entregado en la pausa, 0/3 autocortes; 45,20 s de audio, 556 inferencias con permiso |

Confirmaciones del usuario que prevalecen sobre suposiciones:

- En las tomas 17 y 18 permaneció en silencio. En 17 oyó los tres
  comienzos de respuesta, aunque alguno se cortara. Es eco real.
- En la toma 20 dijo también «DI AHORA» al decir «abre Spotify»: se
  transcribió «día hora. abre spotify». El texto extra no se atribuye
  a un fallo del reconocimiento. Se conserva el resultado automático 5/6.
- En 20 primero respondió «volumen habitual, sin repetir», **pero después
  corrigió explícitamente esa respuesta: tuvo que repetir y acercarse al
  micrófono**. Usar la corrección; 1500 se descarta como ajuste definitivo.
- En 21 confirmó silencio también durante las pausas. «Incluida la mesa»
  es eco y 1250 no aprueba. No pedirle otra vez estas aclaraciones.

Caso concreto 21: el guion termina «incluida la nuestra» y el reconocedor
devuelve «incluida la mesa». `_es_eco` recibió el guion correcto, contención
0,75 y devolvió False: dos palabras comunes de tres dan 0,67. La entrega fue
después de terminar el audio, pero la captura se solapó con la voz propia.
No atribuirlo a falta de guion ni a ignorar toda la ventana de eco.

Otros ejemplos aceptados: «niko gachasofo, un ingeniero e inventor servio
estadounidense conocido», «a la gente y sal», «y no haría eso» y «el sol y
me metí aquí». Consultar guiones y tiempos originales en JSON. El filtro
textual tiene problemas con eco transcrito de forma distinta; subir el
umbral lo oculta a costa de comodidad. Aún no se implementó una corrección.

Las tasas FC históricas usan tiempo de `speak_blocking`, incluida generación,
no solo audio efectivo: 3,60 / 2,82 / 0 / 1,20 por minuto en 17/18/19/21.
Las latencias de interrupción de 20 promedian 9,7 s desde el aviso e incluyen
reacción y repeticiones; no son latencia pura de STT ni del detector gestual.
Tres respuestas por condición no permiten concluir igualdad de rendimiento
con/sin MediaPipe ni fiabilidad prolongada.

## Gestos: implementación y pruebas ya hechas

- LLAVE: palma abierta fija. ACTORA: la otra mano, que mueve o pellizca.
  El HUD muestra ambos papeles. Gestos emiten intenciones y utilizan el
  despachador de KALIX; no se crea otro sistema que pulse teclas directamente.
- `gestos_engine.py`: candado obligatorio en KALIX, identidad espacial estricta
  de la pareja, ambigüedad/cruce suspende permiso, postura de otros tres dedos
  para pellizco, apertura confirmada en tres lecturas, límites 0,48/0,83.
  Deslizamiento 0,25 del ancho en 0,6 s y reposo medido de **1,5 s**.
  La llave débil/ausente bloquea inmediatamente acciones; detalles en código.
- `gestos_camara.py` y `vision_engine.py`: cámara compartida, gestos 15 fps,
  centinela 5 fps, arranque espera inferencia real, cancelación de suscripción,
  cierre del detector, captura liberada al salir el último consumidor.
- `kalix_neural.py`: señales de gestos etiquetadas por sesión de activación.
  Apagar/frenar/fallar invalida antes de detener; cada nueva activación crea
  bucle/intérprete. Un clic/estado/error tardío de otra sesión se descarta.
  Regresión con entrega encolada de Qt real comprobada.
- `gestos_registro.py`: JSON v2 con landmarks, configuración y contexto;
  reproducción offline sin cámara ni acciones. Conserva defaults históricos
  al leer registros anteriores.
- Silencio alternado: cero intenciones en cinco minutos, 88,3 % de permiso
  en tramos activos. Fue antes de todos los cambios finales de identidad/reposo;
  repetir una toma larga con la configuración final sigue pendiente.
- Última toma de ida/regreso con configuración final: **2/2**, cero extras.
  Reposicionar cerrando la llave. No implica que un regreso tardío superior
  a 1,5 s nunca pueda generar otra intención; faltan más ciclos/condiciones.
- Pellizcos con identidad nueva: **3/3**, un clic por cierre. El puño extra
  fue un movimiento real confirmado por el usuario, no un falso positivo.
- Toma 14: ventana/núcleo/HUD/Qt/atajo global físicos, **5/5**: puño apaga,
  reactivar, Ctrl+Shift+Q frena, reactivar, doble Ctrl+Shift+Q solicita cierre.
  Limpieza real; cierre de diagnóstico sale de Qt para guardar JSON, mientras
  el cierre normal también usa `os._exit`. No atribuirle voz/macros en uso.
- Toma 13 comprobó captura/reapertura/liberación con otro consumidor.
- Toma 16 ejecutó worker y reconocimiento facial reales del centinela,
  compartiendo con gestos en ambos órdenes. Presencia 3/4 solo y 4/4, 3/3,
  4/4 en las otras fases faciales. Consumidor restante conserva cámara.
  Sin intenciones/teclas multimedia; limpieza final de cámara y centinela.
  La toma 15 falló por espera inicial insuficiente de la sonda, ya corregida.
  Toma 16 no midió explícitamente hilo gestual tras cada apagado; se agregó
  después esa comprobación a la herramienta, pendiente de exposición física.

Las sondas no ejecutaron clics ni atajos gestuales sobre aplicaciones
externas. En toma 14 sí se ejecutaron los manejadores reales de apagado/freno;
el resto de acciones se contaron. No declarar validado un clic real por una
intención registrada. No se guardaron imágenes ni audio en los informes.

## Pendientes de gestos después de cerrar la voz

1. Ampliar ida/regreso, pellizcos y silencio prolongado con todos los cambios
   actuales; variar luz, distancia y orientación, sin confundir movimiento
   equivocado del usuario con fallo del detector.
2. Probar voz/tareas/macros en uso durante puño/freno: cancelación y ausencia
   de acciones tardías. Probar convivencia completa dentro de KALIX;
   centinela y voz se midieron en sondas separadas, no todo junto.
3. Repetir convivencia centinela con comprobaciones nuevas de hilo; ampliar
   ausencia/regreso facial y multimedia si corresponde.
4. Uso de teclado/ratón físicos con pareja visible, comodidad y acciones
   gestuales reales en un entorno de prueba controlado y reversible.
5. Después de cerrar la base, retomar `IDEA_GESTOS_PERSONALIZADOS.md`:
   grabar movimiento, preguntar qué acción/macro asociar y generar una tabla
   de mapeos. Idea guardada, **no implementada ni prioridad actual**.
   Puntero continuo y objetivos distintos por mano también siguen diferidos.

## Archivos y comandos para retomar

Leer primero:

- `PLAN_GESTOS.md`, `PRUEBAS_GESTOS_2026-10-04.md` y `PLAN_ANTIECO.md`.
- `PRUEBAS_GESTOS_2026-10-03.md` para antecedentes, solo si son necesarios.
- `herramientas/probar_eco_con_gestos.py`, `herramientas/medir_eco.py`.
- `tests/test_eco_con_gestos.py`, `tests/test_medir_eco.py`,
  `tests/test_voz_limpia.py`, `tests/test_fusible_eco.py`,
  `tests/test_interrupcion.py`, `tests/test_cola.py`, `tests/test_transcripcion.py`.
- Para gestos: herramientas `probar_gestos.py`, `probar_pellizco.py`,
  `probar_apagado_gestos.py`, `verificar_camara_gestos.py`, `reproducir_gestos.py`;
  tests de gestos, postura, seguridad, cámara, registro e integración.

Informes locales (directorio ignorado por Git; conservar):
`kalix_backups/medidas_gestos/`. Últimos nombres:

```text
centinela_gestos_2026-10-04_15.json
centinela_gestos_2026-10-04_16.json
eco_gestos_2026-10-04_17.json
eco_control_2026-10-04_18.json
eco_puerta3_2026-10-04_19.json
interrupcion_puerta3_2026-10-04_20.json
eco_puerta25_2026-10-04_21.json
```

Última verificación afectada: **104 tests aprobados**, dos avisos de
deprecación de `aifc/audioop` en Python 3.11. Antes, 233 pruebas afectadas
del bloque gestos/núcleo/atajo aprobaron. No presentarlos como un único
recuento nuevo de toda la suite. `git diff --check` de cambios rastreados
de esta etapa pasó, con avisos benignos LF/CRLF.

```powershell
.\venv\Scripts\python.exe -m pytest tests/test_eco_con_gestos.py tests/test_medir_eco.py tests/test_fusible_eco.py tests/test_camara_compartida.py tests/test_gestos_camara.py -q
```

Las sondas `--interrupcion --intentos 6`, `--sin-gestos` y
`--multiplicador` existen en `probar_eco_con_gestos.py`; antes de repetir,
consultar `--help`, elegir un nombre nuevo de informe y anunciar el guion.
No sobrescribir tomas previas. `--multiplicador` es temporal, no una
preferencia guardada. La validez exige audio reproducido, llamadas reales
de escucha e hilos/recursos detenidos: cero transcripciones sin sonido no
aprueba eco. Los avisos de interrupción esperan `is_playing`, no generación.

En esta sesión el ejecutable del venv requería escalación del sandbox para
ejecutarse; las solicitudes fueron aprobadas automáticamente. No hubo
rechazos de aprobación ni permisos pendientes. Respetar las restricciones
y capacidades del nuevo chat al ejecutar allí.

## Texto breve para empezar el nuevo chat

> Continuemos KALIX en `C:\Users\USUARio\Documents\kalix`. Lee
> `CONTINUACION_GESTOS_ANTIECO_2026-10-04.md` y continúa desde «Qué hay que
> hacer ahora». La prioridad es corregir el anti-eco sin perder interrupciones
> cómodas: 1500 exigió repetir/acercarme y 1250 dejó pasar eco confirmado.
> Conserva mis cambios locales y las pruebas ya hechas. Avanza con lo que
> no requiera mi intervención y avísame cuando toque una nueva prueba física.
