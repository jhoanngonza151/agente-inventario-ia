"""
costos.py
---------
Cálculo y registro del gasto de cada llamada a la API.

Regla de oro: el costo se calcula con los tokens que DEVUELVE la API en la
respuesta (el "uso real"), nunca con estimaciones. Contar caracteres o
palabras da números aproximados; la factura se basa en los tokens que el
proveedor reporta, así que esos son los que guardamos.

Cada llamada se añade como una línea JSON a consumo.jsonl. Formato JSONL:
un objeto JSON por línea. Ventaja: para registrar solo se agrega una línea
al final del archivo, sin tener que leer ni reescribir lo anterior.
"""

import json
from datetime import datetime

ARCHIVO_CONSUMO = "consumo.jsonl"

# Precios en dólares por MILLÓN de tokens.
# - Claude Haiku 5.5: 0.10 entrada / 0.50 salida, pero SOLO mientras el
#   prompt (tokens de entrada) no pase de 100.000 tokens. Por encima de ese
#   umbral la llamada completa se cobra a 0.50 / 2.50.
# - Gemini: 0.00 porque usamos el nivel gratuito. Si activas facturación en
#   Google AI Studio deja de ser gratis y hay que poner aquí el precio real.
PRECIOS = {
    "claude-haiku-5-5": {
        "entrada": 0.10,
        "salida": 0.50,
        "umbral_contexto_largo": 100_000,
        "entrada_largo": 0.50,
        "salida_largo": 2.50,
    },
    "gemini-3.5-flash-lite": {
        "entrada": 0.00,
        "salida": 0.00,
    },
}


def calcular_costo(modelo: str, tokens_entrada: int, tokens_salida: int) -> float:
    """Devuelve el costo exacto en dólares de una llamada."""
    if modelo not in PRECIOS:
        # Mejor fallar fuerte que registrar un costo de 0 por error.
        raise KeyError(f"No hay precio para el modelo {modelo}. Añádelo a PRECIOS en costos.py.")

    precio = PRECIOS[modelo]
    precio_entrada = precio["entrada"]
    precio_salida = precio["salida"]

    # Tramo de contexto largo (solo existe para algunos modelos).
    umbral = precio.get("umbral_contexto_largo")
    if umbral is not None and tokens_entrada > umbral:
        precio_entrada = precio["entrada_largo"]
        precio_salida = precio["salida_largo"]

    # El precio es por millón de tokens, por eso se divide entre 1.000.000.
    costo = (tokens_entrada * precio_entrada + tokens_salida * precio_salida) / 1_000_000
    return costo


def registrar_llamada(corrida: str, proveedor: str, modelo: str,
                      tokens_entrada: int, tokens_salida: int) -> float:
    """Calcula el costo de una llamada, la añade a consumo.jsonl y devuelve el costo.

    'corrida' identifica la ejecución de agente.py a la que pertenece la
    llamada (una corrida hace varias llamadas, una por iteración del bucle).
    saldo.py lo usa para calcular el costo promedio por corrida.
    """
    costo = calcular_costo(modelo, tokens_entrada, tokens_salida)

    registro = {
        "fecha": datetime.now().isoformat(timespec="seconds"),
        "corrida": corrida,
        "proveedor": proveedor,
        "modelo": modelo,
        "tokens_entrada": tokens_entrada,
        "tokens_salida": tokens_salida,
        # Redondeo a 10 decimales solo para no guardar ruido de punto flotante
        # (ej. 0.30000000000000004). Una llamada pequeña cuesta fracciones de
        # centavo, así que 10 decimales conservan el valor exacto.
        "costo": round(costo, 10),
    }

    # Modo "a" (append): agrega al final sin borrar lo anterior.
    with open(ARCHIVO_CONSUMO, "a", encoding="utf-8") as f:
        f.write(json.dumps(registro, ensure_ascii=False) + "\n")

    return costo
