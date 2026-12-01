"""
saldo.py
--------
Muestra cuánto se ha gastado y cuánto queda del saldo, leyendo
consumo.jsonl. NO llama a ninguna API: solo lee el archivo local que va
llenando agente.py en cada llamada.

Uso:
    python saldo.py
"""

import json
import os

from costos import ARCHIVO_CONSUMO

# Saldo con el que empezaste (lo que cargaste en la consola de Anthropic).
# Cámbialo a tu valor real.
SALDO_INICIAL = 5.00

ANCHO_BARRA = 30  # caracteres de la barra de progreso


def leer_registros() -> list:
    """Lee consumo.jsonl y devuelve una lista de diccionarios, uno por llamada."""
    if not os.path.exists(ARCHIVO_CONSUMO):
        return []

    registros = []
    with open(ARCHIVO_CONSUMO, "r", encoding="utf-8") as f:
        for linea in f:
            linea = linea.strip()
            if linea:  # ignora líneas vacías
                registros.append(json.loads(linea))
    return registros


def dibujar_barra(porcentaje: float) -> str:
    """Devuelve una barra de texto como [######--------] 20.00%."""
    # min() evita que la barra se desborde si se gastó más del saldo inicial.
    llenos = int(min(porcentaje, 100) / 100 * ANCHO_BARRA)
    vacios = ANCHO_BARRA - llenos
    return "[" + "#" * llenos + "-" * vacios + f"] {porcentaje:.2f}%"


def main() -> None:
    registros = leer_registros()

    total_gastado = 0.0
    corridas = set()  # un set guarda cada id de corrida una sola vez
    for registro in registros:
        total_gastado += registro["costo"]
        corridas.add(registro["corrida"])

    saldo_restante = SALDO_INICIAL - total_gastado
    numero_llamadas = len(registros)
    numero_corridas = len(corridas)

    if numero_corridas > 0:
        promedio_por_corrida = total_gastado / numero_corridas
    else:
        promedio_por_corrida = 0.0

    if SALDO_INICIAL > 0:
        porcentaje = total_gastado / SALDO_INICIAL * 100
    else:
        porcentaje = 0.0

    print(f"Saldo inicial:          ${SALDO_INICIAL:.4f}")
    print(f"Total gastado:          ${total_gastado:.4f}")
    print(f"Saldo restante:         ${saldo_restante:.4f}")
    print(f"Llamadas registradas:   {numero_llamadas}")
    print(f"Corridas registradas:   {numero_corridas}")
    print(f"Costo promedio/corrida: ${promedio_por_corrida:.4f}")
    print(f"Consumido:              {dibujar_barra(porcentaje)}")


if __name__ == "__main__":
    main()
