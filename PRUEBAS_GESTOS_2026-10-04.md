# Continuación de pruebas de gestos — 04/10/2026

Sesión anterior: [registro del 03/10](PRUEBAS_GESTOS_2026-10-03.md).
Las sondas registran intenciones y landmarks; no ejecutan clics, teclas
ni cambios de pestaña. Los resultados en cámara se distinguen de reproducción.

## Silencio con apertura confirmada

Cinco ciclos de 30 s con llave/actora visibles y 30 s de descanso bajando
la llave, más encuadre inicial. Interprete real con candado, puerta de postura
y `confirmacion_apertura=3`. Distancias 0,48/0,83 sin cambios.

Toma: `kalix_backups/medidas_gestos/silencio_alternado_v2_2026-10-04_01.json`.
3440 fotogramas; 327,5 s de grabación completa. Los pasos suman cinco minutos.
Terminó por tiempo completado y liberó cámara y detector.

| Tramos | Fotogramas | Pareja habilitada | Intenciones |
|---|---:|---:|---:|
| Activos, 5 × 30 s | 1594 | 1408 (88,3 %) | 0 |
| Descanso, 5 × 30 s | 1594 | 55 (3,5 %) | 0 |

Los restantes 252 fotogramas pertenecen al encuadre inicial. Cada tramo activo
tuvo 75–100 % de pareja habilitada. No se equipara el aviso de descanso a
desarmado: la transición al bajar/levantar manos puede conservar permiso.
Es una nueva toma cero en cámara con exposición efectiva, después del falso
clic de la sesión anterior; no certifica fiabilidad en otras condiciones.

La reproducción mantiene cero intenciones y cero diferencias:
`kalix_backups/medidas_gestos/reproduccion_silencio_alternado_v2_2026-10-04_01.json`.

## Deslizamientos

Guion de dos golpes por lado, 12 s de arranque, 8 s de preparación y 3 s de
medida por paso. La llave permanece fija; solo se mueve la actora, con
recorrido rápido y amplio. El aviso de preparación se aclaró a «colócate
despacio en el lado indicado», porque derecha/izquierda se alternan.

Toma: `kalix_backups/medidas_gestos/deslizamiento_candado_v2_2026-10-04_02.json`.
711 fotogramas, cuatro intenciones, ninguna coincide con el sentido y paso
solicitados: 0/4. La reproducción conserva las cuatro sin diferencias.

| Paso | Avance solicitado en 0,6 s | Pareja habilitada | Intenciones en medida |
|---|---:|---:|---|
| Derecha 1 | +0,18 | 81 % | Anterior, en el regreso |
| Izquierda 1 | −0,10 | 53 % | Ninguna |
| Derecha 2 | +0,00 | 41 % | Anterior |
| Izquierda 2 | −0,04 | 61 % | Ninguna |

Las otras dos intenciones «siguiente» ocurrieron durante preparación.
El usuario confirmó que esperaba «MUEVE AHORA», pero regresaba enseguida
hacia la izquierda después del golpe derecho. No se atribuye el fallo a
iniciar antes del aviso. El primer avance derecho quedó bajo 0,25; su regreso
izquierdo llegó a −0,35 y sí disparó. El segundo evento izquierdo atravesó
un fotograma sin actora con llave válida: el arreglo de conservación de traza
funcionó en cámara, aunque no constituye un acierto del guion.

Informe: `kalix_backups/medidas_gestos/reproduccion_deslizamiento_candado_v2_2026-10-04_02.json`.

### Guías de recorrido y papeles

Se añadieron líneas INICIO/FINAL a 0,35 y 0,75 del ancho, título explícito
de espera durante preparación y la instrucción de mantener la muñeca en
FINAL. Toma: `kalix_backups/medidas_gestos/deslizamiento_guias_v2_2026-10-04_03.json`.
453 fotogramas, cero intenciones, 0/2 pasos acertados. Reproducción idéntica:
`kalix_backups/medidas_gestos/reproduccion_deslizamiento_guias_v2_2026-10-04_03.json`.

- Derecha: 18/32 fotogramas habilitados. La muñeca LLAVE pasó de x≈0,35
  a 0,66 mientras ACTORA permanecía cerca de 0,75; después solo se veía
  una mano. El usuario confirmó que movió la etiquetada LLAVE.
- Izquierda: 11/32 habilitados. ACTORA avanzó de 0,75 a 0,52 con permiso;
  luego la llave perdió confianza/pose y el detector terminó viendo una
  sola mano. El avance válido en 0,6 s fue −0,22, inferior al umbral.

No se redujo el umbral ni se permitió emitir sin pareja. Se añadieron
círculos y rótulos junto a las muñecas «LLAVE: QUIETA» y «ACTORA: MUEVE ESTA»;
las etiquetas de manos visibles se dibujan también cuando falta la pareja.
Se pide colocar la llave arriba a la izquierda, fuera del recorrido.

Toma con esos rótulos: `kalix_backups/medidas_gestos/deslizamiento_roles_v2_2026-10-04_04.json`.
491 fotogramas y una intención. Izquierda acertó una vez (avance −0,29),
con 100 % de cobertura durante ambos pasos. Derecha solo avanzó +0,06
en su medida: arrancó con la actora en x≈0,66, ya próxima a FINAL, y después
regresó. Resultado 1/2, sin dobles ni otras intenciones en la toma completa.
La reproducción conserva el único evento a 44,235 s sin diferencias:
`kalix_backups/medidas_gestos/reproduccion_deslizamiento_roles_v2_2026-10-04_04.json`.

La sonda ahora espera tres lecturas consecutivas con permiso y muñeca
ACTORA a ±0,07 de INICIO antes de dar «MUEVE AHORA», una vez transcurrida
la preparación mínima. Si no se coloca, espera hasta 90 s adicionales y
aborta guardando el registro. La medida iniciada sigue durante tres segundos
de tiempo real, incluyendo pérdidas de seguimiento; no pausa ni reinicia
el intérprete, y las intenciones durante colocación se siguen registrando.
Tres regresiones verifican inicio desde FINAL, pérdida de pareja, preparación
mínima y límite de espera; siete pruebas de la sonda aprueban.

### Repetición con INICIO confirmado

Toma: `kalix_backups/medidas_gestos/deslizamiento_inicio_v2_2026-10-04_05.json`.
408 fotogramas, 38,38 s completos. Terminó y liberó cámara/detector.

| Paso | Muñeca al inicio | Avance en 0,6 s | Pareja habilitada | Resultado |
|---|---:|---:|---:|---|
| Derecha | 0,378 | +0,274 | 32/32 (100 %) | Siguiente una vez, 25,147 s |
| Izquierda | 0,722 | −0,331 | 31/32 (96,9 %) | Anterior una vez, 36,108 s |

**2/2 en cámara**, sin dobles, eventos opuestos ni otras intenciones en la
toma completa; también cero durante preparación. No se cambió el motor:
desplazamiento mínimo 0,25, ventana 0,6 s y reposo 0,8 s, con los filtros
de pellizco vigentes. La reproducción confirma dos eventos y cero diferencias:
`kalix_backups/medidas_gestos/reproduccion_deslizamiento_inicio_v2_2026-10-04_05.json`.

Es un golpe por lado, con mantenimiento en FINAL y colocación lenta. No
certifica regreso inmediato, repetición extensa ni otras luces/distancias.
El avance derecho supera el umbral solo por 0,024: ampliar muestras antes
de decidir sensibilidad. El informe ya pide esa comparación en lugar de
ordenar reducir el umbral a partir de una ronda corta.

## Pendientes tras la primera ronda

- Repetir más golpes por lado y caracterizar regreso/reposicionamiento,
  especialmente el regreso rápido que antes produjo intención opuesta.
- Ampliar pellizcos, teclado/ratón con ambas manos visibles, luz, distancia
  y orientación. El cero de silencio se limita a las condiciones medidas.
- Comprobar convivencia con centinela/cámara, anti-eco, apagado y freno
  dentro de KALIX. Las sondas de esta sesión no ejecutaron acciones reales.

## Continuación: más golpes y regreso

### Ocho golpes manteniendo FINAL

Toma: `kalix_backups/medidas_gestos/deslizamiento_repetido_v2_2026-10-04_06.json`.
1335 fotogramas, 126,10 s completos; 5/8 pasos acertados, cinco intenciones
en medida y dos adicionales durante preparación. Sin dobles en medida.
Terminó y liberó la cámara. Reproducción histórica: siete intenciones,
cero diferencias, en `reproduccion_deslizamiento_repetido_v2_2026-10-04_06.json`.

| Paso | Avance solicitado | Pareja habilitada | Resultado en medida |
|---|---:|---:|---|
| Derecha 1 | +0,2456 | 100 % | Ninguna: bajo 0,25 |
| Izquierda 1 | −0,3095 | 100 % | Anterior una vez |
| Derecha 2 | +0,2856 | 100 % | Siguiente una vez |
| Izquierda 2 | −0,3150 | 100 % | Anterior una vez |
| Derecha 3 | +0,3551 | 100 % | Siguiente una vez |
| Izquierda 3 | −0,2654 | 90,9 % | Anterior una vez |
| Derecha 4 | +0,0094 en el papel asignado | 78,1 % | Ninguna: ver intercambio de papeles |
| Izquierda 4 | −0,2566 | 87,9 % | Ninguna: permiso perdido durante el golpe |

Los eventos de preparación fueron anterior a 28,922 s (paso 1) y siguiente
a 122,688 s (paso 8). No son aciertos y el protocolo no pedía acciones
al colocarse. El informe redondeaba el primer avance a 0,25; su valor real
estaba por debajo. No se redujo la sensibilidad.

### Corrección de identidad al perder confianza

En el paso 7, la muñeca llave quedó cerca de x=0,15 mientras la actora avanzó
desde ≈0,42 hacia 0,74. Ambas seguían detectadas, pero la confianza de la
palma llave cayó por debajo de 0,60 durante cinco lecturas. El desarmado
borraba posiciones; al volver a evaluar, la actora abierta con mayor
confianza pasó a ser llave y la mano quieta pasó a ser actora. Por eso el
avance resumido del papel ACTORA no describe el movimiento físico completo.

El motor ahora conserva y actualiza posiciones de la pareja mientras ambas
manos sigan visibles, aunque no haya permiso. Desarmar sigue borrando poses,
pellizco y traza: no se ejecutan acciones con llave débil ni se recupera el
golpe anterior. Quitar manos durante el desarmado o reiniciar permite una
nueva asignación. Dos palmas sin identidad previa tampoco se asignan por
diferencia de confianza: hay que presentar la actora semiabierta.

Parámetro guardado en nuevas tomas: `identidad_pareja_estricta=true`.
Las tomas anteriores sin él usan `false` al reproducir para conservar sus
resultados históricos. Cuatro regresiones cubren confianza débil prolongada,
asignación inicial ambigua, nueva asignación después de retirar manos y
39 fotogramas reales guardados en `tests/fixtures/identidad_llave_2026-10-04.json`.

Comparación: `kalix_backups/medidas_gestos/comparacion_identidad_2026-10-04.json`.
La corrección conserva las siete intenciones de la toma 06: arreglar papeles
no recupera movimientos que perdieron permiso. También conserva 2/2 de la
toma 05 y cero del silencio 01 en reproducción.

En la toma de pellizco 07 del 03/10, con apertura 3, la nueva identidad
recupera un cierre a 68,157 s que el motor anterior bloqueaba por tener los
papeles invertidos. La distancia de la actora bajó de 1,074 a 0,322 y se
mantuvo cerrada; después se abrió durante cinco lecturas y volvió a cerrar
a 69,757 s. La sonda antigua seguía esperando el primer clic durante ese
tramo. No se reutiliza su resumen 3/3 como validación del motor nuevo:
hay que repetir el guion confirmado, cuyo reloj ahora responderá al primer
cierre recuperado. No se atribuye ese cambio a un clic espontáneo sin
información adicional del movimiento físico.

### Guion de regreso rápido

Se agregó `--con-regreso` a `--deslizar`: el aviso pide golpear y volver
enseguida a INICIO sin bajar la llave. El intérprete conserva su estado;
todo lo emitido durante los tres segundos cuenta, incluido el regreso.
El contexto registra `protocolo=golpe_y_regreso` y el resumen `con_regreso`.
Se mantiene la misma sensibilidad y reposo. Se usa un golpe por lado para
separar esta prueba de la ronda de mantenimiento en FINAL.

Primera toma: `kalix_backups/medidas_gestos/deslizamiento_regreso_v2_2026-10-04_07.json`.
542 fotogramas, 51,15 s; nueva identidad estricta activada. Una intención en
medida (siguiente) y tres durante preparación: anterior a 30,363 s, anterior
a 40,588 s y siguiente a 47,932 s. Resultado del guion 1/2, no una prueba
de regreso sin acciones. La pareja estuvo habilitada en todos los fotogramas
de medida y no cambió de identidad.

El regreso tras el golpe derecho se registró a 40,588 s, unos 3,9 s después
del evento derecho a 36,684 s, ya durante preparación del siguiente paso.
El usuario respondió que volvió en cuanto llegó a FINAL: se conserva esa
respuesta y la diferencia temporal observada, sin atribuirla a desobedecer
el guion. La izquierda perdió su emisión por otro motivo comprobable:
se inició medida a 48,140 s, solo 0,208 s después del siguiente de colocación.
La ventana de reposo de 0,8 s bloqueó el movimiento pedido. Reproducción
histórica idéntica: `reproduccion_deslizamiento_regreso_v2_2026-10-04_07.json`.

La sonda ahora espera a que expire ese reposo antes de confirmar INICIO.
El cuaderno conserva el instante de la última intención de deslizamiento
entre pasos. En modo regreso, llegar a ±0,07 de FINAL con permiso cambia
el título y pie a «VUELVE AHORA A INICIO» y abre tres segundos de registro
de regreso. Se guardan contexto `fase=regreso`, instante del aviso y sus
intenciones. Si no llega a FINAL en la medida, no se inventa un aviso.
Once pruebas de sonda aprueban, incluidas cuatro nuevas de espera del reposo,
medida completa de regreso, ausencia de aviso y conservación entre pasos.

Segunda toma: `kalix_backups/medidas_gestos/deslizamiento_regreso_aviso_v2_2026-10-04_08.json`.
430 fotogramas, 40,59 s, dos golpes acertados y un anterior de preparación
a 18,266 s. Derecha +0,337 e izquierda −0,435, con cobertura 100 %/97,5 %.
Los avisos de regreso se emitieron a 25,818 y 37,643 s, pero las muñecas
permanecieron junto a FINAL durante los tres segundos siguientes. No se
interpreta cero eventos de vuelta como vuelta segura: no hubo retorno amplio
observable. La reproducción conserva tres intenciones sin diferencias:
`reproduccion_deslizamiento_regreso_aviso_v2_2026-10-04_08.json`.

Se corrigieron las ayudas de pantalla: durante regreso dejan de describir
INICIO→FINAL y pasan a pedir FINAL→INICIO, con flecha grande y color distinto.
El informe muestra avance de regreso y avisa si no se observó recorrido.
Además, la intención emitida en la lectura que alcanza FINAL precede a mostrar
el aviso: se cuenta como ida, aunque coincidan tiempos. La toma 08 antigua
etiquetaba el evento izquierdo coincidente como regreso; la nueva sonda usa
`t > aviso_regreso` y una regresión verifica esa frontera. No se altera la
etiqueta guardada en la toma histórica. Doce pruebas de sonda aprueban.

### Regreso observado y colocación sin permiso

Toma 09: `kalix_backups/medidas_gestos/deslizamiento_regreso_flecha_v2_2026-10-04_09.json`.
506 fotogramas, 47,74 s. Ida 2/2 (+0,357 / −0,449), regreso amplio −0,428 /
+0,477, sin intenciones durante esos regresos. Exposición de regreso:
30/31 lecturas habilitadas en cada lado. Hubo dos intenciones durante
colocación: anterior a 25,419 s y siguiente a 37,339 s. No fue una toma
completa sin acciones adicionales. Reproducción: cuatro eventos, cero
diferencias, en `reproduccion_deslizamiento_regreso_flecha_v2_2026-10-04_09.json`.

Comparar la misma toma con reposo 0 añadió anterior a 33,643 s y siguiente
a 45,564 s, ambos durante regreso. El reposo de 0,8 protegía esta ronda
concreta; no se atribuye su cero a falta de seguimiento. Informe:
`comparacion_regreso_sin_reposo_2026-10-04.json`. Se guardó un recorte de
106 fotogramas reales como regresión en `tests/fixtures/regreso_2026-10-04.json`.

Se agregó `--colocar-sin-permiso`: cerrar LLAVE como puño, posicionar
ACTORA en INICIO y reabrir LLAVE, esperando «MUEVE AHORA». Es una indicación
del guion, no un bypass: el motor observa y registra todo, y decide permiso
por la misma llave que KALIX. Una regresión verifica que cerrar llave
suspende un recorrido amplio y conserva papeles para el siguiente golpe.

Toma 10: `kalix_backups/medidas_gestos/deslizamiento_colocacion_v2_2026-10-04_10.json`.
669 fotogramas, 63,15 s. Ambas idas emitieron la intención correcta, pero
los dos regresos también emitieron la opuesta: 0/2 ciclos sin adicionales.
Derecha siguiente a 47,836 s y regreso anterior a 49,340 s (1,504 s después);
izquierda anterior a 60,109 s y regreso siguiente a 61,341 s (1,232 s después).
Hubo otro anterior de preparación a 57,932 s. Reproducción: cinco eventos,
cero diferencias, en `reproduccion_deslizamiento_colocacion_v2_2026-10-04_10.json`.

La llave se detectó Closed_Fist durante la colocación izquierda, y no hubo
permiso ni intenciones mientras la actora pasó de ≈0,37 a 0,75. Después
de reabrir, otro movimiento izquierdo durante preparación emitió el evento
de 57,932 s. No se atribuye a una llave cerrada que autorizara acciones.
La sonda aclara «ACTORA QUIETA: ESPERA MUEVE AHORA» una vez colocada y armada.

### Reposo medido de 1,5 s

Comparación de 0,8 / 1,0 / 1,2 / 1,5 s en tomas 09, 10, 06 y silencio 01:
`comparacion_reposo_2026-10-04.json`. 1,0 y 1,2 todavía dejan un regreso
de la toma 10; 1,5 elimina ambos, conserva las idas de 09/10 y los cinco
golpes válidos de 06, y mantiene cero en el silencio grabado. No elimina
los eventos de preparación: cerrar la llave al colocar sigue siendo necesario.

El valor por defecto pasa de 0,8 a 1,5 s. Solo afecta al deslizamiento y
limita la cadencia; pellizco y poses conservan sus reglas. Las tomas previas
guardan su 0,8 y siguen reproduciendo ese comportamiento. Regresión de
133 fotogramas reales: `tests/fixtures/regreso_tardio_2026-10-04.json`.
137 pruebas relevantes aprueban la configuración, ambas vueltas grabadas,
conservación de identidad, registro, cámara, sondas e integración.

### Nueva toma en cámara con reposo 1,5 s

Toma: `kalix_backups/medidas_gestos/deslizamiento_reposo15_v2_2026-10-04_11.json`.
544 fotogramas, 51,24 s completos. Configuración nueva: identidad estricta,
apertura 3 y reposo 1,5 s. Guion con regreso y colocación con llave cerrada.
Terminó y liberó cámara y detector.

| Paso | Ida en 0,6 s | Regreso en 0,6 s | Permiso ida/regreso | Intenciones |
|---|---:|---:|---:|---|
| Derecha | +0,291 | −0,262 | 13/13 y 31/31 | Siguiente una vez, 35,915 s |
| Izquierda | −0,300 | +0,308 | 13/13 y 31/31 | Anterior una vez, 48,108 s |

**2/2 ciclos en cámara sin intenciones adicionales**. Cero en preparación,
cero en regreso y cero en encuadre: dos eventos en toda la toma. Preparación
tuvo permiso en 37/86 y 50/85 lecturas; cerrar llave suspende temporalmente
el permiso mientras se coloca. No se confunde ese protocolo con permitir
colocación rápida manteniendo llave abierta.

Reproducción histórica: dos intenciones, cero diferencias, en
`reproduccion_deslizamiento_reposo15_v2_2026-10-04_11.json`. El reposo no
garantiza cualquier regreso tardío: transcurrido 1,5 s puede comenzar otro
deslizamiento. La prueba cubre un ciclo por lado, sus tiempos y condiciones,
no una sesión larga ni otras luces/distancias.

### Pellizcos sostenidos con la identidad nueva

Toma 12: `kalix_backups/medidas_gestos/pellizco_identidad_v2_2026-10-04_12.json`.
1875 fotogramas, 177,16 s completos, con candado, identidad estricta,
apertura de tres lecturas y reposo de deslizamiento de 1,5 s. Terminó
normalmente y liberó cámara y detector.

Los tres cierres sostenidos emitieron exactamente un clic cada uno:
133,682 / 149,826 / 167,972 s. Todos sus fotogramas tuvieron permiso
(47/47, 41/41 y 44/44). Cero clics en apertura, movimiento lento sin
pellizcar y liberación; los tramos quieto y de movimiento tuvieron 100 %
de cobertura. La primera apertura tuvo 71/94 lecturas habilitadas y la
segunda liberación 66/83; el reloj pausó al faltar permiso.

Se registró además `gesto_parar` a 158,819 s en `soltar_2`. El usuario
confirmó que cerró ACTORA como puño en ese paso; corresponde a una pose
real, no se clasifica como detección falsa. La sonda solo contó la intención:
en KALIX ese puño apagaría los gestos y haría falta reactivarlos antes
del siguiente clic. Reproducción: cuatro intenciones, cero diferencias,
en `reproduccion_pellizco_identidad_v2_2026-10-04_12.json`.

### Apagado, reactivación y avisos pendientes

Una regresión reprodujo que un clic encolado antes de apagar podía ejecutarse
después de reactivar, si la nueva pareja ya tenía permiso. Se reprodujo
también tras freno y fallo de cámara. Ahora cada activación crea su propio
bucle/intérprete y vincula los avisos a una sesión. Apagar, frenar, perder
cámara o fallar el arranque invalida esa sesión antes de aceptar otra.
Un clic antiguo se descarta; un fallo o estado tardío del bucle anterior
no apaga ni cambia el estado de la sesión actual.

Se verificó el caso con la señal real de Qt y entrega encolada, sin construir
motores ni ejecutar acciones físicas. La señal antigua quedó pendiente,
se apagó y reactivó el control, y al procesar la cola no ejecutó el manejador;
una señal nueva sí llegó al manejador simulado. También se verificaron
fallos de arranque y apagado antes de detener el hilo.

233 pruebas aprueban motor, seguridad, registro, postura, cámara, sondas,
integración, núcleo y atajo de emergencia. Los tests de cámara y atajo usan
hardware simulado; la prueba Qt utiliza Qt real fuera de pantalla. No es
todavía una comprobación física del atajo global ni de la convivencia de
los motores dentro de KALIX.

### Captura compartida con cámara y detector físicos

Se añadió `herramientas/verificar_camara_gestos.py`, que solo cuenta
intenciones y comprueba suscripciones; no guarda imágenes ni ejecuta
acciones. Informe: `kalix_backups/medidas_gestos/camara_compartida_2026-10-04_13.json`.
Seis estados correctos en 5,16 s de medición, sin error ni intenciones:

- Un consumidor adicional mantiene la captura a 5 fps.
- Arrancar el bucle real de gestos comparte esa cámara y pide 15 fps.
- Detener gestos termina su hilo y conserva cámara y consumidor adicional,
  volviendo a 5 fps.
- Retirar ese último consumidor libera la captura.
- Reactivar gestos vuelve a abrir cámara y realiza inferencia real.
- Detenerlos sin otro consumidor termina el hilo y libera la cámara.

La cámara quedó inactiva y sin suscriptores al finalizar. El consumidor
adicional solo representa otra suscripción: no ejecutó reconocimiento
facial del centinela ni voz/anti-eco. Por tanto esta medición valida el bus
de cámara y el detector físicos; la convivencia completa y el freno por
teclado dentro de KALIX siguen pendientes.

### Puño, reactivación y teclado físico en la ventana de KALIX

Herramienta: `herramientas/probar_apagado_gestos.py`. Construye la ventana,
HUD y núcleo reales de KALIX. Usa sus métodos de activación, despacho,
apagado, freno y liberación de recursos; la cámara, MediaPipe, Qt y el
listener global de pynput son reales. El guion solo permite el comando
de activar gestos y sustituye las acciones gestuales de clic/atajos por
conteos. La voz, agenda y exploración de red no se ejecutan en este modo.

Primero se comprobó arranque y cierre, sin intervención, con recursos
liberados: `apagado_arranque_2026-10-04.json`. Después se ejecutó el guion
físico, informe `kalix_backups/medidas_gestos/apagado_kalix_2026-10-04_14.json`.
Terminó normalmente en 71,05 s y aprobó cinco comprobaciones:

| Comprobación | Evidencia | Resultado |
|---|---|---|
| ACTORA como puño apaga | Despacho a 29,413 s; cámara liberada y sin suscriptores a 29,975 s | Correcto |
| Reactivar después del puño | Pareja habilitada a 41,980 s en sesión 3 | Correcto |
| Ctrl+Shift+Q una vez frena | Señal física a 52,339 s; gestos y cámara apagados a 52,603 s; ventana sigue abierta | Correcto |
| Reactivar después del freno | Pareja habilitada a 63,641 s en sesión 5 | Correcto |
| Ctrl+Shift+Q dos veces cierra | Primera señal a 70,475 s; solicitud de cierre a 70,745 s, 0,270 s después | Correcto |

Al finalizar: cámara inactiva, cero suscriptores, gestos inactivos,
listener global detenido y ningún error. No hubo otras intenciones
despachadas. No se simularon las pulsaciones de teclado ni las manos.
El cierre de diagnóstico ejecuta la limpieza real y sale del bucle Qt
para guardar el informe; el cierre normal de KALIX usa además `os._exit`.

Esta toma valida esa cadena física de apagado/freno en la ventana real.
La cancelación de voz/macros en uso simultáneo y el reconocimiento facial
del centinela no estuvieron expuestos; no se declaran comprobados por ella.
No es una prueba de clics reales sobre aplicaciones externas.

### Centinela real y gestos compartiendo cámara

Se amplió `herramientas/verificar_camara_gestos.py` con `--centinela-real`.
Ejecuta `_sentinel_worker`, `VisionEngine.check_presence` y el detector
gestual reales. Las teclas multimedia y las respuestas del centinela se
registran sin ejecutarse. La vista de prueba reutiliza la misma captura.

La toma 15 terminó con «No hay fotograma reciente»: la sonda comprobaba
captura antes de que llegara el primer fotograma. Se corrigió la espera
inicial; cámara y worker quedaron apagados. Se conserva el informe fallido
`centinela_gestos_2026-10-04_15.json`, sin contarlo como acierto.

Toma 16: `kalix_backups/medidas_gestos/centinela_gestos_2026-10-04_16.json`.
64,13 s completos, seis estados de suscripción correctos. Centinela solo
pidió 5 fps y ambos consumidores 15 fps; retirar cualquiera conservó la
captura del restante, y retirar el último liberó la cámara.

| Fase | Presencia facial | Inferencias gestuales |
|---|---:|---:|
| Centinela solo | 3/4 | Sin exposición gestual del guion |
| Centinela iniciado antes de gestos | 4/4 | 117 |
| Centinela después de apagar gestos | 3/3 | Una lectura en transición |
| Gestos solos, después de reabrir | — | 37 |
| Gestos iniciados antes del centinela | 4/4 | 151 |
| Gestos después de apagar centinela | — | 80 |

Ninguna intención ni tecla multimedia. Al final, cámara inactiva, cero
suscriptores y worker del centinela detenido. Esta toma comprueba propiedad
de la captura y continuidad facial/gestual, sin simular la detección de
caras. No midió explícitamente el estado del hilo gestual inmediatamente
después de cada apagado; se añadió esa comprobación a la sonda para las
siguientes tomas. No certifica ausencia/presencia prolongada ni reproducción
multimedia real.

### Eco con altavoces, con y sin gestos

Nueva sonda `herramientas/probar_eco_con_gestos.py`: usa `VoiceEngine.listen`
y `speak_blocking` reales, segunda pasada de vocabulario y detector gestual
en el mismo proceso. Ninguna transcripción ni intención ejecuta acciones.
Registra tiempos efectivos de reproducción para no aprobar una síntesis
fallida como «cero eco». No guarda audio ni imágenes.

Condiciones: altavoces confirmados por el usuario, volumen habitual,
micrófono predeterminado de Windows, umbral manual 500, voz
`es-MX-DaliaNeural` a volumen +0, Whisper small int8, segunda pasada activa
con 22 palabras, palabra clave inactiva. Cada toma contiene tres respuestas.

| Toma | Carga | Puerta mientras habla | Textos durante/después | Autocortes | Reproducción efectiva | Inferencias con permiso durante audio |
|---|---|---:|---:|---:|---:|---:|
| 17 | Gestos y cámara | 1000 (×2) | 2/0 | 2/3 | 27,26 s | 332 |
| 18 | Sin cámara ni MediaPipe, otro proceso | 1000 (×2) | 2/0 | 1/3 | 37,62 s | — |
| 19 | Gestos y cámara | 1500 (×3 temporal) | 0/0 | 0/3 | 45,16 s | 555 |

Informes en `kalix_backups/medidas_gestos/`:
`eco_gestos_2026-10-04_17.json`, `eco_control_2026-10-04_18.json`,
`eco_puerta3_2026-10-04_19.json`.

El usuario confirmó silencio en las tomas 17 y 18 y que escuchó los tres
comienzos de respuesta en la 17. Las cuatro transcripciones de esas dos
tomas se clasifican como eco. La comparación demuestra que el problema
existe también sin MediaPipe; tres respuestas por condición no permiten
atribuirle una diferencia de tasa o latencia.

FC del banco de voz: 3,60 / 2,82 / 0,00 comandos por minuto respectivamente.
Su denominador histórico es tiempo de `speak_blocking`, que incluye generar
audio: 33,36 / 42,63 / 50,14 s. Se conserva esa definición y se informa aparte
la reproducción efectiva; no se intercambian esos denominadores.

La toma 19 tuvo una transcripción de preparación anterior al primer audio,
fuera de las ventanas de eco; no se afirma cero capturas en toda la sesión.
Ninguna de las tres tomas emitió intenciones gestuales. Al finalizar las
tres, cámara, bucle gestual e hilos de medición/escucha estaban detenidos,
con cero suscriptores. El multiplicador 3 se aplicó solo a esa instancia:
no modificó preferencias ni el valor del producto.

### Interrumpir con la puerta temporal de 1500

La sonda añadió instrucciones visuales y espera de reproducción real antes
de «DI AHORA». Se verificó por regresión que generar el MP3 no adelanta ese
aviso y que una síntesis sin audio no aprueba la toma. El banco conserva
su modo interactivo por defecto; la sonda usa sus mismos cálculos y cortes.

Toma 20: `kalix_backups/medidas_gestos/interrupcion_puerta3_2026-10-04_20.json`.
104,16 s completos, 76,63 s de reproducción efectiva. Seis cortes de seis:
3/3 frases de corte y 3/3 órdenes normales. Cinco transcripciones correctas
de seis; «para» y «cállate» requirieron la segunda pasada de vocabulario.
El primer intento produjo «día hora. abre spotify». El usuario confirmó
que también pronunció «DI AHORA»; se mantiene el resultado automático 5/6
sin clasificar ese texto extra como fallo de reconocimiento de la frase.

Latencias desde el aviso: 17,0 / 17,2 / 8,1 / 4,6 / 5,3 / 6,1 s;
media 9,7 s, incluyendo reacción y posibles repeticiones. No equivalen a
latencia pura del detector de voz ni de gestos. Hubo 925 inferencias mientras
sonaba audio, 494 con permiso y ninguna intención gestual. Cámara, detector
e hilos de escucha/medición apagados al finalizar, sin suscriptores ni error.
El usuario corrigió su respuesta inicial: **tuvo que repetir y acercarse al
micrófono**. Esa corrección prevalece sobre «volumen habitual, sin repetir».
Los seis cortes no aprueban comodidad: se descarta 1500 como ajuste
definitivo y se continúa con una puerta temporal intermedia de 1250.

### Puerta intermedia: 1250

Toma 21: `kalix_backups/medidas_gestos/eco_puerta25_2026-10-04_21.json`.
Mismas condiciones, multiplicador temporal 2,5 y tres respuestas.
45,20 s de reproducción efectiva; 50,17 s en el denominador histórico
de FC. Cero textos devueltos durante el habla, uno en la ventana posterior,
cero autocortes. El usuario confirmó silencio también durante las pausas:
se clasifica como eco y FC es 1,20/min. **1250 no aprueba** esa condición.

Texto devuelto: «incluida la mesa». El guion de la segunda respuesta termina
«incluida la nuestra». La telemetría registra que el filtro sí evaluó ese
texto contra ese guion con contención mínima 0,75 y lo dejó pasar. Aunque
se entregó en la pausa, la captura se solapó con la voz propia. No es un
fallo de guardar la ventana de eco ni de cargar el guion; con dos palabras
comunes de tres, la contención 0,67 queda por debajo de 0,75.

556 inferencias con permiso mientras sonaba audio, cero intenciones
gestuales. Al final: cámara, bucle e hilos de voz/escucha detenidos, cero
suscriptores, toma válida y sin error. Se conserva multiplicador 2 en el
producto y umbral manual 500. No se cambia el filtro textual solo para
descartar esta frase: bajar su contención también puede descartar órdenes
y preguntas reales. La próxima solución tiene que preservar interrupción
cómoda además de reducir eco, según el contrato de `PLAN_ANTIECO.md`.

Verificación de herramientas y contratos afectados: **104 tests aprobados**
(banco de eco, sonda con gestos, fusible, cámara compartida y bucle gestual).
Son regresiones automatizadas; no sustituyen las tomas físicas anteriores.

## Próximas comprobaciones con la configuración final de esta sesión

### Toma 49: ampliación de deslizamiento y regreso

`deslizamiento_regreso_2026-10-04_49.json`: 722 fotogramas, seis golpes,
tres por lado. 6/6 intenciones correctas, coberturas 93–98 %, avance mínimo
0,37 frente a umbral 0,25. Cero intenciones en los seis regresos solicitados.
Dos extra al recolocar en pasos 1 y 2: 22,075 s anterior, 30,204 s siguiente.
En ambas, LLAVE reconocida Open_Palm y permiso activo; no atribuirlas a
los golpes correctos. Usuario: cerró la llave menos en una recolocación;
no asignar con certeza los dos eventos a ese único descuido. Preparación
NO aprobada en conjunto. Reproducción exacta: ocho eventos, cero diferencias.
No se cambiaron parámetros del intérprete. No hubo acciones externas.
Toma 50, pellizco/inputs: 1404 fotogramas, tres cierres de 3 s con 100 %
de permiso y una intención de clic cada uno (43,868/60,109/75,982 s).
Cero en mano quieta, movimiento sin pellizco, apertura y liberación.
Reproducción: tres eventos y cero diferencias. En teclado hubo 209 teclas,
en ratón 250 movimientos y 7 pulsaciones, cero intenciones gestuales.
Permiso de pareja: 14 % teclado, 0 % ratón; LLAVE detectada en 176/284 y
201/206 lecturas respectivamente. ACTORA salió de detección al usar ratón:
prueba pérdida segura de permiso, no inputs con ambas manos visibles.
Respuesta 'ai' a pregunta compuesta conservada como ambigua; no convertirla
en confirmación inequívoca de todos sus detalles. Cierre normal.
Toma 51 terminó: 300 s, 3175 fotogramas (~11 fps), cero intenciones.
Mano visible solo 21 %: 63 s estimados por cobertura. No aprueba el silencio
prolongado con exposición suficiente ni una tasa general de falsos.
Encadre de manos al teclado/ratón pendiente de ajuste físico sin mover al
usuario de su micrófono. La preparación de la toma también tardó porque
los avisos de stdout estaban almacenados: CLI ahora usa line_buffering para
mostrar inicio/cobertura en vivo incluso con pipe; `--help` comprobado.
Suite afectada 325 tests aprobados. Palabra pareada de laboratorio pendiente
física. No hay sonda activa; consultar respuesta sobre cámara antes de repetir.

51 tuvo permiso solo en 5/3175 lecturas, dos manos en 116: no interpretar
los 300 s como exposición continua a acciones habilitadas. Reproducción:
cero eventos y diferencias. Usuario confirmó poder ajustar cámara.
Preview de 60 s: 96,9 % con mano y 1282/1796 con dos manos (30 fps,
solo encuadre). 52 --solo-inputs: 195 teclas, 534 movimientos/30 pulsaciones
de ratón, cero intenciones y diferencias offline; dos manos en 35/315
lecturas teclado y 0/213 ratón. Usuario confirmó ACTORA fuera/cortada.
Preview adicional 40 s para ratón: 816/1181 con dos manos, sin validar
actividad real. 53 terminó por error interno de MediaPipe antes de armar,
sin JSON porque close también falló; no es validación ni fallo humano.
Se corrigió limpieza para guardar diagnóstico aunque close falle y
preservar el error original. --inputs-con-pareja: pausa sin permiso,
separa actividad durante permiso y pausa. Tabla ahora 'permiso activo',
no 'pareja visible'. 50 tests de sondas/postura aprobados tras cambio,
incluidos tiempo fuera de cuadro no contado y teclas de pausa no atribuidas.

**Corrección de criterio por el usuario:** no seguir insistiendo con manos
apoyadas en escritorio; no se consigue asignación desde ese ángulo y la
cadena de tomas se volvió repetitiva. Tanda detenida, sin nuevas pruebas
físicas ahora. Conservar evidencia de gestos deliberados con manos
levantadas y convivencia segura al teclado/ratón con permiso cerrado.
No exigir permiso abierto mientras trabaja naturalmente como si fuera el
mismo modo de uso. Próximo trabajo autónomo: consolidación y regresiones,
palabra pareada aún experimental; no declarar cerrado anti-eco por esto.
Tras el arreglo de limpieza: 51 tests de sondas/postura aprobados, sin
cámara. No hubo nuevas pruebas físicas después de la corrección del usuario.

Actualización posterior a la pausa: toma 42 valida convivencia real de
escucha/cola/worker con voz, cancelación de turno y resultado tardío,
karaoke y orbe; usuario confirma comodidad. Toma 43 valida puño/freno
con voz y motor real de macro con controladores aislados: puño conserva
voz/macro, freno cancela ambos, entradas liberadas, sin pulsaciones tardías,
reactivación y cierre correctos; usuario confirma. No son acciones externas.
Ver PRUEBAS_ANTIECO_CONTINUO_2026-10-04.md para tomas posteriores y límites.
Palabra clave pendiente; 44–47 no cortaron cómodamente. AEC opcional, no
activado por defecto. Pendientes ampliación de ciclos, condiciones e inputs.

- Cerrar el anti-eco preservando interrupciones cómodas: 1500 falló comodidad
  y 1250 dejó pasar eco confirmado. Preparar una corrección que separe voz
  propia y voz del usuario sin aumentar la exigencia de volumen/distancia;
  repetir FC e interrupciones con cámara antes de aceptarla.
- Convivencia con tareas activas y voz al apagar por puño/freno. La captura
  compartida con reconocimiento facial y ambos órdenes de arranque ya se midió.
- Ampliar ciclos completos y condiciones de luz/distancia/orientación,
  repitiendo silencio con todos los cambios actuales.
- Teclado/ratón con llave y actora visibles, comodidad y convivencia de
  cámara con centinela y anti-eco dentro de KALIX.
- Mantener cerrado el permiso al reposicionar. Ninguna sonda de esta sesión
  ejecutó clics ni atajos gestuales sobre otras aplicaciones.
