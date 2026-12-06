# Sesión de pruebas de gestos — 3 de octubre de 2026

## Preparación

Idea de gestos personalizados guardada en `IDEA_GESTOS_PERSONALIZADOS.md`.
Las sondas cuentan intenciones sin ejecutar clics, teclas o macros.
Usan el intérprete real con candado y guardan landmarks, no vídeo.

## 1. Silencio de uso normal

Estado: terminada. Duración: 300,03 segundos después de confirmar
que la cámara ve una mano y retirarla.

Toma: `kalix_backups/medidas_gestos/silencio_candado_v2_2026-10-03_01.json`.

Protocolo: usar el ordenador normalmente, sin hacer gestos a propósito.
Contar activaciones no pedidas y exposición de manos. Un resultado de
cero con poca exposición no demuestra fiabilidad con las manos visibles.

Resultado: 3175 fotogramas (~10,6 fps), 132 con una mano (4,16 %, unos
12,5 segundos de exposición estimada), cero con dos manos y cero con una
llave reconocida. Cero activaciones; el intérprete estuvo esperando llave
durante toda la toma. No valida el comportamiento del candado armado ni
el reconocimiento de acciones. Necesita una toma con mayor exposición.

Reproducción: 3175 fotogramas, cero intenciones y cero diferencias.
Informe: `kalix_backups/medidas_gestos/reproduccion_silencio_v2_2026-10-03_01.json`.

## 2. Deslizamientos con dos manos

Estado: terminada; requiere repetición con guion corregido. Cuatro golpes por lado, palma fija como llave
y otra mano como actora. Cuenta atrás inicial de 12 segundos y 8 segundos
de preparación por paso; no ejecuta acciones del PC.

Toma: `kalix_backups/medidas_gestos/deslizamiento_candado_v2_2026-10-03_01.json`.

Resultado: 1174 fotogramas, 973 con dos manos, 850 con acciones habilitadas.
Ninguno de los ocho recorridos medidos de la actora alcanzó 0,25 en 0,6 s;
máximo 0,14, mediana 0,05. Dos pasos tuvieron baja cobertura de actora.
Se contaron seis clics: dos en medida del primer paso y cuatro en preparación
de pasos posteriores. No se ejecutaron clics reales.

Reproducción: seis intenciones y cero diferencias. Informe:
`kalix_backups/medidas_gestos/reproduccion_deslizamiento_v2_2026-10-03_01.json`.

Límite del protocolo: el texto pedía esperar al verde para mover, pero el
verde solo aparecía después de alcanzar el recorrido. Se corrigió para
mostrar «MUEVE AHORA» en verde desde el comienzo de la medida; rojo indica
pareja no disponible. Se aclaró que se mueve la actora y la palma llave
permanece fija. El usuario confirmó que movía la otra mano y mantenía fija
la palma llave. Esta toma
no valida una tasa de acierto del detector ni atribuye definitivamente los
clics a una postura involuntaria.

La revisión de landmarks encontró puntos fuera del cuadro en varios pasos
y muñecas de actora cerca del borde inferior al comienzo. En los pasos
finales hubo movimiento lateral, pero el recorrido dentro de 0,6 s quedó
por debajo del umbral. Se mantienen los umbrales hasta tener golpes válidos.

Repetición corta terminada: dos golpes por lado con aviso «MUEVE AHORA»
y etiquetas visibles LLAVE/ACTORA. Toma:
`kalix_backups/medidas_gestos/deslizamiento_candado_v2_2026-10-03_02.json`.

Resultado: 706 fotogramas; 581 con dos manos, 560 habilitados. Cobertura
de actora del 100 % en los cuatro pasos, sin puntos fuera del cuadro en las
fases de medida. Los avances en 0,6 s fueron 0,03–0,08: ninguno alcanzó 0,25.
Los recorridos completos de muñeca durante 3 s fueron 0,116, 0,224, 0,119
y 0,281; la llave varió solo 0,008–0,023 en X. El usuario confirmó que
la mano que movía estaba etiquetada ACTORA. Esto apunta al tamaño/tiempo
del movimiento medido, sin demostrar un intercambio de roles.

Hubo dos clics en toda la toma: uno durante encuadre y uno durante preparación
del paso 3; ninguno durante los cuatro golpes. Reproducción sin diferencias:
`kalix_backups/medidas_gestos/reproduccion_deslizamiento_v2_2026-10-03_02.json`.

Comparación terminada: dos golpes rápidos y amplios (uno por lado), manteniendo
los umbrales actuales. Toma:
`kalix_backups/medidas_gestos/deslizamiento_candado_v2_2026-10-03_03.json`.

Resultado original en cámara: derecha +0,44 y reconocida; izquierda −0,48
sin intención durante medida. La actora faltó un fotograma en mitad de ese
golpe. Se emitió una intención de pestaña anterior al colocarse en la
preparación del primer paso, no después del golpe. No demuestra por sí sola
un rebote de regreso. Los dos eventos originales se reprodujeron sin diferencias:
`kalix_backups/medidas_gestos/reproduccion_deslizamiento_v2_2026-10-03_03.json`.

## Corrección derivada de la toma

El candado suspendía órdenes correctamente al perder una mano, pero borraba
también la traza al faltar la actora un fotograma. Se conserva la traza
durante la tolerancia solo si la llave sigue visible y corresponde al papel
asignado; retirar la llave o bajar su confianza corta el movimiento.
Una palma actora sola no se trata como llave. No se ejecuta ninguna orden
durante la ausencia; se exige pareja válida para completar el movimiento.

Con el intérprete corregido, la reproducción reconoce ambos golpes rápidos:
se añade únicamente la intención esperada de pestaña anterior en el segundo
paso. Informe de comparación:
`kalix_backups/medidas_gestos/comparacion_deslizamiento_v2_2026-10-03_03_tolerancia.json`.
Esto es 2/2 en reproducción; no una nueva toma 2/2 en vivo después del arreglo.
Las otras tres tomas conservan exactamente sus eventos originales.
81 pruebas de regresión aprobaron, incluidas pérdidas de actora, retirada
de llave, caída de confianza y ausencia prolongada.

## Pellizcos guiados

Se añadió `herramientas/probar_pellizco.py`: primero registra mano abierta
y movimiento sin pellizcar; después alterna abrir, cerrar y soltar. Guarda
landmarks, contexto de cada paso, cobertura de pareja e intenciones, sin
ejecutar clics ni atajos. ESC o fallo conservan la parte capturada y liberan
la cámara. Cuatro pruebas con cámara simulada verifican el recorrido completo,
un clic fuera del paso esperado y la conservación del registro al abortar.

Primera toma:
`kalix_backups/medidas_gestos/pellizco_guiado_v2_2026-10-03_01.json`.
798 fotogramas; 12 intenciones de clic y una de parar; reproducción con
cero diferencias. Los pasos de cierre registraron 1, 0, 2, 2 y 2 clics.
Otros cinco clics quedaron en movimiento, apertura o suelta. El usuario
confirmó que hizo varios pellizcos, por lo que no se clasifica la repetición
como un defecto del detector ni se calcula un acierto de cinco cierres únicos.
Las secuencias muestran aperturas entre esos cierres; en `cerrar_2` la
separación permaneció entre 1,322 y 1,361, sin alcanzar el umbral de cierre.
El usuario confirmó también que juntó pulgar e índice durante el paso de
movimiento sin clic. Esa detección correspondió a un pellizco real y no se
cuenta como falso positivo. Los otros pasos fuera de cierre no tienen una
confirmación individual de sus movimientos.

Se aclaró el aviso a «CIERRA UNA VEZ» y se ampliaron abrir/cerrar/soltar
a cuatro segundos cada uno. Segunda toma, tres repeticiones:
`kalix_backups/medidas_gestos/pellizco_guiado_v2_2026-10-03_02.json`.
707 fotogramas; dos intenciones de clic; reproducción con cero diferencias.

| Comprobación | Resultado | Cobertura habilitada |
|---|---|---|
| Mano abierta y quieta, 8 s | 0 clics | 100 % |
| Movimiento sin pellizcar, 10 s | 0 clics | 100 % |
| Cierre sostenido 1, 4 s | 1 clic | 100 % |
| Cierre sostenido 2, 4 s | 1 clic | 100 % |
| Cierre 3, 4 s | 0 clics; pendiente de repetir | 51 % |

No hubo clics en las aperturas ni sueltas. Los dos primeros cierres bajaron
a 0,110 y 0,120 y permanecieron cerrados sin repetirse. En el tercer ciclo
la llave dejó de reconocerse como palma; la pareja perdió sus roles. Durante
gran parte de la apertura ambas manos eran `Open_Palm`, sin una llave única
para volver a asignarlos. Al empezar el cierre se recuperó una pareja válida,
pero la actora ya tenía separación 0,542 y después inferior a 0,48:
`pellizco_preparado=False` impidió emitir un clic al rearmar con la mano cerrada.
Es una suspensión de seguridad; no se cuenta ese ciclo como un cierre válido.

Los umbrales 0,48/0,83 permanecen intactos. Ambos procesos terminaron normalmente
y liberaron cámara y detector. En esas tomas la prueba seguía un reloj continuo,
incluso si se perdía permiso. Sus pasos con poca cobertura deben repetirse.
La sonda se corrigió después para pausar y guiar la reasignación de la actora.

Informes:
`kalix_backups/medidas_gestos/reproduccion_pellizco_guiado_v2_2026-10-03_01.json`
y `kalix_backups/medidas_gestos/reproduccion_pellizco_guiado_v2_2026-10-03_02.json`.

## Continuación: teclado, ratón y postura del pellizco

La sonda pausa los pasos gestuales al perder pareja o apertura previa y
se detiene si no recupera permiso en 90 s. Los pasos de teclado/ratón consumen
tiempo real, porque perder la actora al acercarla a la mesa forma parte de
la comprobación. Cuenta teclas y movimientos dentro de su propia ventana;
no guarda caracteres ni ejecuta acciones de KALIX. Once pruebas comprobaron
la sonda, incluidos el reloj suspendido y esos contadores.

Tomas de esta continuación, todas en `kalix_backups/medidas_gestos/`:

| Toma | Resultado en cámara | Límite de interpretación |
|---|---|---|
| `pellizco_actividad_v2_2026-10-03_03.json` | 1063 fotogramas, 19 clics: 14 en ratón, 2 en cierre, 2 en apertura y 1 en suelta; 0 en teclado | Usuario confirmó ratón físico sin pellizcar y varios pellizcos en cierre. Los 14 del ratón son no deseados. La ventana no recibió teclas ni eventos físicos de ratón. |
| `pellizco_cierre016_v2_2026-10-03_04.json` | 598 fotogramas, 0 clics y 1 parar en cierre; 0 clics en ratón | Usuario confirmó que cerró toda la mano como un puño. No valida el pellizco con el umbral candidato. |
| `pellizco_cierre016_v2_2026-10-03_05.json` | 567 fotogramas, 1 clic en suelta y 1 en ratón | Bajar el umbral a 0,16 no basta. El cierre perdió permiso y luego quedó pendiente de apertura. |
| `pellizco_postura_v2_2026-10-03_06.json` | 575 fotogramas, 1 clic en suelta; 0 clics en ratón | Con puerta de postura y umbrales originales; pareja habilitada en 182/212 fotogramas de ratón (85,8 %). Cierre inicial bloqueado al perder llave, luego reconocido fuera del paso solicitado. |

Todas terminaron normalmente, liberaron cámara y detector, y sus informes
`reproduccion_` correspondientes tienen cero diferencias. Los contadores
de entrada de ventana fueron cero: no confirman actividad física dentro
de la imagen. El uso de ratón físico de la toma 03 sí fue confirmado por
el usuario. No se afirma una validación de teclado a partir de sus ceros.

### Corrección de postura

La comparación offline con cierre 0,16 quitaba los 14 clics de ratón de la
toma 03 y conservaba los dos cierres sostenidos de la toma 02. Sin embargo,
la toma 05 mostró una separación de 0,054 durante ratón: no hay separación
fiable usando solo distancia. El umbral 0,16 se descartó para KALIX.
Informe: `comparacion_cierre_016_2026-10-03.json`.

El motor mantiene 0,48/0,83 y ahora exige medio, anular y meñique extendidos:
ángulo mínimo de 150 grados y punta más alejada de la muñeca que la
articulación. Los cierres sostenidos válidos midieron 162–180 grados y
distancias positivas; los eventos no deseados del ratón fallaban al menos
una de las dos condiciones. Perder la postura obliga a abrir antes de otro
cierre. El puño sigue emitiendo parar; no se le permite convertirse en clic.

Se conservaron 19 muestras de landmarks como regresiones en
`tests/fixtures/pellizco_raton_2026-10-03.json`: 15 eventos de ratón rechazados
y cuatro muestras de los dos cierres válidos conservadas. Se comprueban
rotación/distancia, rearmado con puntas juntas y compatibilidad de tomas
antiguas. Comparación completa: `comparacion_postura_2026-10-03.json`.
Las nuevas grabaciones guardan la regla de postura; una toma v2
anterior que no la declare se reproduce con su lógica original, salvo
comparación explícita `exigir_pose_pellizco=true`.

La verificación final conjunta aprobó 116 pruebas de motor, cámara, registro,
sondas e integración. La puerta queda aplicada
al intérprete que crea KALIX. La muestra en vivo sigue siendo corta y el
cierre de la toma 06 quedó fuera de su paso; no se certifica aún el control.

## Cierres confirmados y actividad recibida

Se añadió `--confirmar-cierre`: el aviso de pellizco espera una intención de
clic y cuenta después tres segundos con cierre y permiso. Apertura/suelta
dan seis segundos para colocarse. Si falta llave, apertura o sostenimiento,
se muestra el motivo y se suspende el reloj. Los pasos de teclado esperan
la primera tecla de la propia ventana antes de consumir veinte segundos;
se muestran cantidades y las nuevas tomas guardan contadores por fotograma,
sin caracteres. No cambia la lógica del intérprete ni ejecuta acciones.

Toma: `kalix_backups/medidas_gestos/pellizco_confirmado_v2_2026-10-03_07.json`.
2015 fotogramas, aproximadamente 190,4 s incluyendo encuadre, pausas y espera
de foco. Terminó normalmente y liberó la cámara. Se reprodujo sin diferencias.

| Comprobación | Resultado |
|---|---|
| Tres cierres solicitados | Un clic en cada paso; sostuvieron el cierre sin repeticiones |
| Suelta del segundo ciclo | Un clic adicional; el usuario confirmó que volvió a juntar las puntas |
| Mano quieta, movimiento y aperturas | Cero intenciones |
| Teclado | 107 teclas recibidas; cero intenciones gestuales |
| Ratón | 74 movimientos recibidos, cero pulsaciones físicas y cero intenciones gestuales |

El clic adicional no se clasifica como falso positivo: la secuencia abrió
hasta 0,958 y luego cerró a 0,118, y el usuario confirmó el movimiento.
La llave parpadeó en algunos pasos y el guion esperó la recuperación sin
permitir órdenes durante las ausencias. La cobertura habilitada en cierre
fue 93,2 %, 89,3 % y 89,7 %; no se afirma seguimiento continuo perfecto.

Durante todo el paso de teclado, incluida la espera de foco, hubo 299/534
fotogramas habilitados. Durante ratón hubo una mano en 208/213 y ninguna en
los otros cinco: cero pareja habilitada. Es una comprobación de actividad
real y suspensión por actora fuera de cámara, no una nueva validación de
ratón con ambas manos visibles. Los contadores recibidos evitan atribuir
actividad a un paso únicamente por el tiempo transcurrido.

Informe: `kalix_backups/medidas_gestos/reproduccion_pellizco_confirmado_v2_2026-10-03_07.json`.
119 pruebas relevantes aprobaron después del ajuste de la sonda, incluidos
espera de primer clic, falta de teclas y recorrido completo confirmado.

## Silencio alternado: exposición real y apertura espuria

Toma: `kalix_backups/medidas_gestos/silencio_alternado_v2_2026-10-03_08.json`.
Cinco ciclos de treinta segundos con llave/actora visibles y treinta segundos
de descanso bajando la llave. La herramienta mantuvo el tiempo real incluso
sin permiso para medir esa exposición, además del encuadre inicial.
3466 fotogramas, unos 327,5 s de grabación completa. Los tramos de medida
sumaron cinco minutos. Terminó normalmente y liberó cámara y detector.

| Tramos | Fotogramas | Habilitados | Intenciones originales en cámara |
|---|---:|---:|---:|
| Llave y actora visibles | 1594 | 1452 (91,1 %) | 1 clic |
| Descanso | 1595 | 249 (15,6 %) | 0 |

El usuario confirmó que mantuvo las puntas separadas. El clic a 111,760 s,
en el segundo tramo activo, es un falso positivo. La reproducción original
conserva ese evento, sin diferencias:
`kalix_backups/medidas_gestos/reproduccion_silencio_alternado_v2_2026-10-03_08.json`.
No fue una toma de silencio cero. La cobertura activa es mucho mayor que
la prueba inicial con solo una mano y evita atribuir fiabilidad a ausencia
de exposición. Parte del descanso conservó pareja válida, por ejemplo al
colocarse o bajar las manos; no se equipara el aviso a permiso retirado.

La secuencia de separación fue 0,288 → 0,474 → 0,935 → 0,442. Solo el
fotograma 0,935 volvió a preparar el pellizco; después hubo un cierre medido
de 0,424–0,466 con dedos extendidos. La puerta de postura no descarta por
sí sola una apertura transitoria del seguimiento.

### Filtro de apertura confirmado

El motor exige ahora tres fotogramas consecutivos por encima de 0,83 para
preparar o reabrir el clic. Deben tener permiso y postura válida. Bajar de
umbral, perder postura o perder permiso corta el conteo parcial. Un cierre
ya confirmado conserva la histéresis durante la tolerancia de pérdida de mano.
Se mantienen 0,48/0,83. A la frecuencia real observada, la apertura añade
aproximadamente 0,19–0,28 s para rearmar el clic según cuándo llegue el primer fotograma.

La comparación con el motor corregido elimina el único clic de silencio
y conserva los tres cierres confirmados y el cuarto pellizco físico de suelta
en la toma 07. Informe: `comparacion_apertura3_2026-10-03.json`.
Esto es un resultado de reproducción; todavía no una nueva toma de cinco
minutos cero en cámara con el filtro aplicado.

Se guardaron sesenta fotogramas del fallo en
`tests/fixtures/apertura_espuria_2026-10-03.json`. Las regresiones verifican
que la regla antigua produce el clic, la nueva lo rechaza y un solo fotograma
de apertura tampoco repite un pellizco sostenido. La confirmación parcial
no atraviesa una pérdida de permiso. Las tomas v2 sin `confirmacion_apertura`
se reproducen con el valor antiguo 1; las nuevas guardan el valor 3.
122 pruebas relevantes aprobaron el motor, sus registros, cámara, sondas
e integración de KALIX.

## Pendientes después de esta sesión

- Silencio repetido el 04/10 con confirmación de apertura 3: cinco minutos
  alternados sin intenciones y 88,3 % de exposición habilitada activa.
  [Resultados y límites de esa continuación](PRUEBAS_GESTOS_2026-10-04.md).
  La toma de esta sesión conservó su falso clic histórico.
- Ampliar los tres cierres confirmados en cámara con otras condiciones de
  luz, distancia y orientación; hubo parpadeos de llave aunque completaron
  el sostenimiento sin repeticiones.
- Ampliar teclado y ratón con actora visible y llave sostenida.
  La nueva puerta rechazó las muestras de ratón y la toma 06 dio cero en ese
  paso, pero no basta una ronda de veinte segundos para medir fiabilidad.
- Validar en vivo el arreglo y controlar los movimientos de colocación
  y regreso con llave sostenida. No se certifica aún cero acciones no pedidas.
- Completar cambios de luz/distancia, comodidad, centinela, anti-eco y freno.

## Siguientes comprobaciones

1. Reproducir la toma sin webcam y comparar las intenciones.
2. Validar deslizamientos a ambos lados con dos manos y regreso del brazo.
3. Comparar pellizcos voluntarios con movimientos de teclado/ratón, también
   mientras se sostiene la llave.
4. Comprobar pérdida de seguimiento, orden de manos, luz, distancia y comodidad.
5. Validar centinela, anti-eco y freno de emergencia en KALIX.

Anotar resultados y limitaciones; no cerrar la fase solo por las pruebas automáticas.
