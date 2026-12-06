# Puntero continuo y menú de manos · 18/10/2026

**Estado actual:** puntero, clic y cambio de pestañas funcionan en una misma
sesión, según la postura de la mano actora. El panel ya no ofrece selector
de modos. El puntero acompaña directamente el desplazamiento del índice.
Ver la última revisión al final de este documento.

Disponible al iniciar el código actual con `INICIAR_KALIX.cmd`. Esta entrega
no recompila la distribución anterior de `dist/KALIX`.

Al activar los gestos desde el HUD o por voz, se abre una guía con las
combinaciones y sus funciones. «Comandos de manos» permite volver a abrirla.
Ocultar la guía mantiene el control activo; apagar los gestos la oculta.

El modo inicial es **Puntero continuo**. Con una palma quieta como llave,
la otra mano dirige el cursor mediante el índice como un joystick: la
posición inicial es el centro, alejarlo mueve y volver al centro detiene.
El movimiento tiene suavizado, zona de reposo y velocidad independiente
de la cadencia de cámara. Abarca el escritorio de varios monitores,
incluidas coordenadas negativas, y evita colocar el cursor en huecos entre
pantallas. Los ajustes iniciales de sensibilidad requieren prueba de uso.

El pellizco conserva la postura existente: medio, anular y meñique
extendidos, apertura confirmada y cierre de pulgar e índice. El cursor
se frena antes de cerrar para mantener el objetivo del clic. Retirar
la llave pausa inmediatamente y permite recentrar sin saltar.

Para cambiar pestañas, el selector de la guía ofrece **Deslizar pestañas**.
En ese modo se conservan los desplazamientos horizontales existentes y
se suspende el movimiento del cursor. El cambio de modo reinicia las trazas
y exige preparar de nuevo el pellizco. Victoria traslada la ventana activa;
el puño de la mano actora apaga los gestos en ambos modos.

La señal de movimiento pasa al hilo de Qt con sesión, tiempo y revisión
del modo. El receptor descarta muestras antiguas, sesiones anteriores y
movimientos sin permiso actual. No se mantienen botones del ratón pulsados.

Implementación: `gestos_puntero.py`, `gestos_engine.py`, `gestos_camara.py`,
`kalix_neural.py`, `gestos_menu.py`, `kalix_overlay.py` y `kalix_window.py`.
Pruebas específicas: `tests/test_gestos_puntero.py` y guía en
`tests/test_interfaz.py`. Captura de la guía en
`kalix_backups/menu_gestos_puntero_2026-10-18.png`.

Resultado: **236 pruebas aprobadas** de puntero, gestos, cámara, integración,
seguridad, registro, sondas e interfaz. Informe JUnit:
`kalix_backups/pruebas_puntero_2026-10-18.xml`. Los siete módulos de ejecución
afectados compilan y la comprobación de formato del diff no presenta errores.

La verificación de software usa manos sintéticas, cámara falsa, widgets Qt
y un cursor sustituido. No acredita precisión, comodidad ni clics reales
con la cámara física. La siguiente prueba de uso debe comprobar movimiento,
reposo, pellizco, pausa por llave, cambio de modo y puño.

## Ajuste tras la primera prueba de uso

El usuario confirmó clic, puntero y apagado por puño; pidió menor
sensibilidad, vista de cámara y otros diseños. La V y las pestañas requieren
revisar la forma de probarlos: la V traslada la ventana activa a otro monitor,
y el desplazamiento de pestañas necesita seleccionar ese modo en el panel.

Se redujo el máximo inicial de 55% a 18% del escritorio por segundo,
se amplió la zona de reposo de 2,5% a 4% de la imagen y el suavizado
pasó de 80 a 120 ms. El deslizador de 10 a 100 guarda su valor y se aplica
en la sesión actual, con 30 como ajuste inicial.

La vista muestra el mismo fotograma de inferencia, en espejo, con esqueleto,
rol de cada mano, pose y confianza. Añade el centro de reposo del puntero y
confirmación de puño/V. La última acción indica que se envió el clic/atajo;
no certifica el efecto de ese atajo en otra aplicación. La vista no graba
fotogramas en disco: conserva solo el último y deja de dibujar al ocultar
el panel. Los errores de dibujo no detienen los comandos.

Tres diseños disponibles en el selector: Estudio, Claro y Panel lateral.
Capturas con manos ilustrativas, sin cámara real, en
`kalix_backups/disenos_gestos_2026-10-18/`. La herramienta
`herramientas/previsualizar_panel_gestos.py` permite regenerarlas.

Cierre de software de esta revisión: **244 pruebas aprobadas**. Informe:
`kalix_backups/pruebas_panel_camara_2026-10-18.xml`. Incluye espejo sin
alterar el fotograma compartido, pausa del dibujo al ocultar la vista,
fallo de vista aislado de los comandos, velocidad ajustable y los tres
diseños sin solapamiento del diagnóstico. KALIX se relanzó desde el código
para probar esta revisión; la distribución EXE sigue pendiente de compilar.

## Revisión: gestos juntos y contraste del panel

Las capturas del usuario mostraron que el tema global de KALIX pintaba
fondos grises en los contenedores del panel, con texto oscuro sobre esos
fondos en el diseño Claro. Se aislaron fondo, texto, contenedores, scroll
y deslizador del tema global. La guía se compactó en seis filas y las
capturas de referencia se generan ahora con qdarktheme activo.

Se eliminó el selector Puntero/Pestañas. Con la palma llave visible:

- Índice arriba: movimiento relativo del cursor.
- Pellizco: clic con la postura y la apertura confirmada existentes.
- Palma actora abierta: recorrido horizontal para cambiar de pestaña.
- V: traslado de la ventana activa al otro monitor.
- Puño: apagado del control.

La palma actora necesita confianza suficiente, pulgar/índice separados,
confirmación de postura y recorrido horizontal. Mover el índice no cambia
pestañas, y deslizar la palma no mueve el cursor. El movimiento vertical
amplio, el pellizco y la pérdida de permiso cortan la traza de deslizamiento.
Tras un deslizamiento se exige preparar de nuevo el clic para evitar que
cerrar la mano al terminar también pulse sobre la pestaña nueva.

Los intérpretes sin puntero continuo conservan el comportamiento anterior
para reproducir las tomas históricas. KALIX inicia el control combinado.

**255 pruebas aprobadas**, incluidas secuencias de puntero, pestaña, clic y
puntero en la misma sesión, filtros de postura y confianza, pérdida de
permiso y contraste real del panel bajo qdarktheme. Informe:
`kalix_backups/pruebas_unificados_panel_2026-10-18.xml`.

## Revisión: respuesta del seguimiento

El usuario informó retardo al subir el índice y movimientos ignorados.
La evaluación encontró una zona central del 4% de la imagen, suavizado fijo
de 120 ms y reinicio de la referencia al perder brevemente la pose. Cámara
e inferencia también esperaban un período completo después de trabajar.

El puntero ahora sigue desplazamientos relativos del dedo y se detiene
cuando este se detiene. Usa filtrado adaptativo de 12 ms al mover y 45 ms
en reposo, más una histéresis del 0,15% respecto de lo ya transmitido.
Esto permite acumular movimientos lentos, en vez de descartarlos por no
salir de un centro fijo. La sensibilidad sigue ajustando la ganancia.
Las pausas largas, puntos inválidos y saltos grandes reinician la referencia.

La geometría de índice extendido y otros tres dedos recogidos puede
sostener el seguimiento cuando la pose Pointing_Up pierde confianza o pasa
a None. No sustituye palma, V ni puño. Para mover ya no se exige la gran
apertura de pulgar usada al preparar un clic; un pellizco cerrado sigue
frenando el cursor. Retirar la llave o perder la mano sigue quitando permiso.

La captura se mantiene reciente hasta 30 fps con el puntero habilitado;
la inferencia mantiene su límite de 15 fps. Ambos bucles descuentan el
trabajo y programan el siguiente ciclo para evitar acumular esperas de
Windows. Cada captura lleva sello monotónico, no se infiere varias veces
el mismo fotograma y una imagen vieja no mantiene permiso. El panel muestra
FPS procesados y tiempo de análisis, medidos en la sesión.

Evaluación reproducible, sin webcam ni Qt:

| Trayectoria a 15 fps | Antes | Después |
| --- | --- | --- |
| Primer píxel al subir el índice | 266,7 ms | 66,7 ms |
| Subida pequeña (2,5% de imagen) | 0 px | 15,23 px verticales |
| Temblor de amplitud 0,09% | 0 px | 0 px |

El eje evaluado mide 1080 px y la sensibilidad es 30%. La respuesta al
primer píxel incluye el intervalo de muestreo simulado. No mide exposición,
transporte de la webcam ni cola de la interfaz. La prueba del bucle real con
cámara falsa y detector de 30 ms obtuvo 15,0 fps; el ritmo anterior calculado
con la espera adicional era 10,3 fps. Informe y copia del filtro anterior:
`kalix_backups/evaluacion_puntero_2026-10-18/`. Herramienta:
`herramientas/evaluar_retardo_puntero.py`.

**285 pruebas aprobadas**, con movimientos pequeños, inversión de dirección,
deriva menor de 0,01 píxel tras detenerse, continuidad por geometría,
cadencia con inferencia lenta, rechazo de capturas repetidas, cámara
compartida, gestos combinados, clic y apagado. Informe:
`kalix_backups/pruebas_respuesta_final_2026-10-18.xml`. Falta evaluar la
sensación y el retardo completo con la mano del usuario y su cámara real.
