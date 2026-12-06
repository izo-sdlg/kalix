"""Información de una orden pendiente que puede revisar la interfaz."""
from dataclasses import dataclass


@dataclass(frozen=True)
class RevisionOrden:
    clave: object
    tipo: str
    titulo: str
    detalle: str
    vence: float
