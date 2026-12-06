"""Vista local del mismo fotograma y las mismas manos que gobiernan los gestos."""
import math


CONEXIONES = ((0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8),
              (5, 9), (9, 10), (10, 11), (11, 12), (9, 13), (13, 14),
              (14, 15), (15, 16), (13, 17), (0, 17), (17, 18), (18, 19), (19, 20))
NOMBRES = {"Open_Palm": "Palma abierta", "Pointing_Up": "Índice arriba",
           "Victory": "V de victoria", "Closed_Fist": "Puño cerrado",
           "Thumb_Up": "Pulgar arriba", "Thumb_Down": "Pulgar abajo",
           "ILoveYou": "Otra postura", "None": "Sin pose reconocida"}


def preparar_vista(marco, manos, diagnostico, salida):
    import cv2
    imagen = cv2.flip(marco, 1)
    alto, ancho = imagen.shape[:2]
    escala = min(1., 640 / ancho)
    if escala < 1:
        imagen = cv2.resize(imagen, (round(ancho * escala), round(alto * escala)))
    alto, ancho = imagen.shape[:2]
    leyendas = []
    for n, mano in enumerate(manos):
        rol = "LLAVE" if n == diagnostico.get("llave") else (
            "ACTORA" if n == diagnostico.get("actor") else "MANO")
        color = (190, 220, 45) if rol == "LLAVE" else (120, 230, 130)
        if not diagnostico.get("habilitado"):
            color = (75, 180, 240)
        puntos = [(round(x * ancho), round(y * alto))
                  if math.isfinite(x) and math.isfinite(y) else None for x, y in mano.puntos]
        for a, b in CONEXIONES:
            if max(a, b) < len(puntos) and puntos[a] is not None and puntos[b] is not None:
                cv2.line(imagen, puntos[a], puntos[b], color, 2, cv2.LINE_AA)
        for punto in puntos:
            if punto is not None:
                cv2.circle(imagen, punto, 3, color, -1, cv2.LINE_AA)
        if puntos and puntos[0] is not None:
            x, y = puntos[0]
            cv2.putText(imagen, rol, (max(4, min(x, ancho - 90)), max(20, min(y + 24, alto - 8))),
                        cv2.FONT_HERSHEY_SIMPLEX, .55, color, 2, cv2.LINE_AA)
        leyendas.append(f"{rol.capitalize()}: {NOMBRES.get(mano.gesto, mano.gesto)} · {mano.confianza:.0%}")
    centro = diagnostico.get("puntero_centro")
    if centro is not None:
        x, y = round(centro[0] * ancho), round(centro[1] * alto)
        cv2.drawMarker(imagen, (x, y), (235, 235, 235), cv2.MARKER_CROSS, 14, 1)
    return {"rgb": cv2.cvtColor(imagen, cv2.COLOR_BGR2RGB), "manos": leyendas,
            "diagnostico": diagnostico, "intenciones": tuple(salida)}
