# Pruebas pendientes y cierre del control por gestos

Actualizado el 11/10/2026, America/Lima. Este estado prevalece sobre los
pendientes históricos de PLAN_GESTOS.md y la continuación del 04/10.

## Comprobaciones de código

La suite completa final aprobó 1426 pruebas, con una omitida por falta de permiso
para crear un enlace simbólico en Windows. Informe:
`kalix_backups/pruebas_hud_voz_final_2026-10-11.xml`.
Las pruebas específicas de gestos/sondas incluyen trayectorias reales
de las tomas 68/73 y la continuación sin repetir efectos aprobados.
Las cifras se solapan; no sumarlas.

El primer error del corpus de intenciones era su inventario de líneas
desactualizado, no una orden de apagado nueva: regenerar con
`venv\Scripts\python.exe tests/inventario.py` conserva el golden y aprueba
las 162 pruebas de intenciones. No se regeneraron las respuestas esperadas.

El arranque de la sonda importaba pywhatkit, que comprueba Internet incluso
sin usar YouTube. Ahora se importa solo al ejecutar la acción de YouTube;
una regresión verifica arranque local y carga diferida. El umbral general
0,25, la ventana de 0,6 s y el candado conservan sus condiciones. Un índice
Pointing_Up confirmado admite recorrido 0,20 y tolera durante 0,6 s los
cambios breves a palma/None al mover. Perder permiso cancela esa tolerancia;
puño, victoria y cerrar el pellizco también la cancelan.

## Diagnóstico físico conservado

- 63: no pudo abrir cámara 0 dentro del entorno restringido. Cero
  fotogramas; no es una prueba de reconocimiento. Fuera del entorno
  restringido, la misma cámara abrió y entregó 640×480.
- 64: 988 fotogramas, reproducción exacta. Durante el paso derecho,
  permiso en 248/369 fotogramas, avance válido máximo derecho 0,129
  frente al mínimo 0,25. La llave se clasificó como Pointing_Up en 107
  fotogramas sin permiso. El usuario confirmó que los papeles de las
  manos no estaban claros. No atribuir el resultado a falta de esfuerzo.
- 65: 1238 fotogramas, reproducción exacta. La guía automática logró
  permiso en 366/368 fotogramas del paso; emitió izquierda, no derecha.
  La guía descartó ese movimiento por exigir derecha primero. Sin
  efectos reales aprobados.
- 66: 1540 fotogramas, reproducción exacta. Reconoció derecha con avance
  0,425 y permiso en 322/323 fotogramas del paso. El efecto se rechazó
  porque otra ventana estaba activa. Además, el límite global contaba
  la espera anterior a INICIAR. No aprobar el cambio de pestaña.
- 67: construcción/cierre de la variante de ventana entre monitores,
  sin dispositivos. No es validación del atajo Win+Shift+Left.
- 68: 532 fotogramas, reproducción exacta. Permiso en 367/367 fotogramas
  del paso; recorridos máximos 0,170 derecho y 0,223 izquierdo, insuficientes
  para 0,25. Bajar el umbral general a 0,20 o extender la ventana a 0,8 s
  recuperaba izquierda pero añadía movimientos a tomas antes aprobadas:
  ambas alternativas generales se descartaron.
- 72/74: comparar el recorrido corto solo para índice confirmado conserva
  las ocho tomas de contraste (silencio, inputs, pellizcos, ida/regreso)
  y recupera el golpe izquierdo de 68. 74 usa la implementación real.
- 73: **pestaña anterior aprobada mediante gesto y atajo nativo**, con
  cambio observado a índice 0. Derecha no emitió pese a permiso 370/370:
  máximo 0,239 y cambio de Pointing_Up a palma durante el movimiento.
- 77: permitir recorrido corto a palmas confirmadas no recupera ese caso;
  variante descartada, no integrada.
- 78: conservar brevemente la pose de índice confirmada recupera derecha
  de 73 y mantiene la secuencia de las nueve tomas de contraste, incluida
  68. Dos fixtures de landmarks reales y tests de caducidad, otras poses
  y pérdida de permiso cubren el ajuste implementado.
- 80: **pestaña siguiente aprobada** mediante atajo nativo, cambio observado
  a índice 2. Hereda anterior de 73. Clic reconocido pero rechazado porque
  el puntero estaba fuera del botón; victoria todavía no se ejecutó.
- 82: la guía ya espera al puntero en el botón antes de preparar clic.
  El usuario confirmó después que siguió deslizando en este paso, por lo
  que no es un fallo medido del pellizco. No repetir las pestañas aprobadas.
- 83: **clic y victoria aprobados**. Un clic nativo en el botón; la ventana
  pasó de monitor (0,0,1920,1080) a (-1920,2,1920,1080). Conserva ambas
  pestañas aprobadas. 419 fotogramas, reproducción exacta; hubo otro clic
  durante preparación de victoria, registrado y omitido. No presentar
  la toma como cero intenciones extra durante preparación. Cámara y gestos
  apagados al finalizar; proceso cerrado con código 0.

El catálogo básico está validado en la guía: siguiente, anterior, clic y
ventana al otro monitor. Puño/apagado y freno conservan sus aprobaciones
anteriores (14/43); no se repitieron. La guía usa manejadores y entradas
nativas reales, pero sus permisos restringen los efectos a su propia ventana.

Los registros completos están en `kalix_backups/medidas_gestos/`.
`herramientas/reproducir_gestos.py TOMA --verificar --diagnosticar`
informa por fase/paso de permiso, recorrido, reposo e intenciones;
no abre cámara ni ejecuta acciones.

## Qué cambió en la guía

LLAVE verde queda quieta y abierta; ACTORA azul realiza el gesto. Círculos,
etiquetas y flechas muestran los papeles y el recorrido en la vista en
espejo. La preparación usa fotogramas nuevos y una postura estable; no
pide pulsar LISTO después de asignar las manos. La primera dirección es
libre; la segunda prueba la contraria. Tres pestañas permiten distinguir
el efecto de Ctrl+Tab del de Ctrl+Shift+Tab.

Los errores y el resultado final quedan visibles después de liberar la
cámara. Escape cierra la guía. La comprobación de acciones pausa cuando
otra ventana está activa y exige volver a preparar antes de continuar.
El límite general cuenta desde iniciar la cámara. No se controló el
ratón ni el teclado del usuario mediante computer-use.
La opción `--continuar INFORME` omite solo acciones con resultado y evento
de efecto correcto, guardando aparte las evidencias anteriores.

## Ampliación de uso final completada

El usuario aprobó los dos cambios de pestaña, un clic por pellizco y el
traslado de ventana en Opera usando el EXE real. Aprobó también menos luz,
20–30 cm más de distancia y pellizco con ACTORA ligeramente girada.
No se midieron lux/ángulos ni se grabaron nuevos landmarks. Las pruebas
anteriores se conservan; no afirmar por ello funcionamiento universal.

En el EXE final confirmó voz audible y convivencia de voz, gestos y
centinela con HUD armado. Centinela desactivado por el usuario al terminar;
KALIX permanece abierto. Se corrigieron un modelo VAD ausente y la falta
de audio causada por HTTP 403 del servicio neuronal. El respaldo local
español conserva el canal AEC y se anuncia en HUD/chip, manteniendo la
voz neuronal elegida como preferida. Hay botones para activar/desactivar
gestos, y se retiraron todos los rótulos que pedían decir «kalix».
Evidencias y límites: `PRUEBAS_USO_FINAL_GESTOS_2026-10-11.md`.

## Distribución instalada

`dist/KALIX/KALIX.exe` actualizado, 75 922 710 bytes.
SHA-256: `B21CCC7FEF9E6A9541D58F6F243595488DA839C621403FFADE051D41230BA8E4`.
Diagnóstico del paquete final: cero errores; Qt/plataforma, modelo/detector
MediaPipe, Whisper/VAD nativo, ChromaDB, AEC, cierre del audio aislado
simulado y generación/decodificación de voz local comprobados. Ese diagnóstico
no abre dispositivos; las pruebas físicas se describen arriba.
Configuración embebida: candado,
umbral general 0,25; índice 0,20, tolerancia de pose 0,6 s.

Respaldo íntegro: `kalix_backups/distribucion_antes_voz_gestos_2026-10-11/KALIX`.
Se conservaron .env, credenciales/token, IoT, configuración, base de datos,
memoria y scripts. Los seis archivos raíz de datos comparados conservaron
la misma huella SHA-256; no se mostraron sus contenidos ni se enviaron.
Manifest: `dist/KALIX/COMPILACION_2026-10-11.json`.
Diagnóstico final: `kalix_backups/diagnostico_exe_voz_gestos_2026-10-11.json`.

La revisión automática bloqueó inicialmente sustituir la distribución y
copiar esos datos por falta de autorización explícita. El usuario autorizó
después actualizar dist/KALIX y conservar los datos locales; solo entonces
se instaló. No hubo cambio de distribución antes de ese permiso.

Las acciones de la guía se restringen a su propia ventana. No acreditar
por ellas todas las aplicaciones de escritorio. Cerrar LLAVE al recolocar
sigue siendo el contrato; manos fuera del encuadre cierran el permiso.
Puntero continuo y gestos personalizados son etapas posteriores; la tabla
de mapeos de IDEA_GESTOS_PERSONALIZADOS.md aún no está implementada.
