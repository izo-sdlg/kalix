"""Simulaciones reproducibles sin red ni consumo de la API."""
import argparse
from decimal import Decimal

TARIFAS = {"gpt-6-luna": ("0.10", "0.50"),
           "gpt-6.1-sol": ("2.00", "10.00"), "gpt-6-astra": ("10.00", "50.00")}


def costo(entrada, salida, consultas, cambio="3.80", modelo="gpt-6-luna"):
    precio_in, precio_out = map(Decimal, TARIFAS[modelo])
    return ((Decimal(entrada)*precio_in + Decimal(salida)*precio_out)
            / 1_000_000 * Decimal(cambio) * consultas)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modelo", choices=TARIFAS, default="gpt-6-luna")
    parser.add_argument("--usd-pen", default="3.80", help="Supuesto editable, no cotización")
    args = parser.parse_args()
    cambio = Decimal(args.usd_pen)
    if not cambio.is_finite() or cambio <= 0:
        parser.error("El tipo de cambio debe ser positivo y finito")
    print(f"Modelo: {args.modelo}; 30 días; S/{cambio} por USD.")
    print("Entrada incluye instrucciones, memoria e historial; salida incluye razonamiento.")
    print("| Perfil | Tokens entrada/salida por consulta | Consultas/día | Base mensual S/ |")
    print("|---|---:|---:|---:|")
    for perfil, entrada, salida in (("Corto", 500, 150), ("Normal", 2000, 500), ("Intensivo", 20000, 1500)):
        for diarias in (20, 100, 300, 1000):
            base = costo(entrada, salida, diarias*30, cambio, args.modelo)
            print(f"| {perfil} | {entrada:,}/{salida:,} | {diarias:,} | {base:.2f} |")
    print("Simulación independiente: KALIX no lleva contador monetario local. Configura el límite en OpenAI Platform.")


if __name__ == "__main__":
    main()
