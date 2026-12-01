"""
probar_modelos.py
-----------------
Prueba varios modelos con una llamada mínima y reporta cuáles responden.

Uso:
    python probar_modelos.py

Requiere GEMINI_API_KEY en el entorno.
"""

import os
import sys

from google import genai

CANDIDATOS = [
    "gemini-3.8-flash",
    "gemini-3.7-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-4-neon",
    "gemini-4-argon",
    "gemini-4-carbon",
    "gemini-4-hydrogen",
]


def main() -> None:
    if not os.environ.get("GEMINI_API_KEY"):
        sys.exit("Falta la variable de entorno GEMINI_API_KEY.")

    cliente = genai.Client()
    funcionan = []

    for modelo in CANDIDATOS:
        try:
            respuesta = cliente.models.generate_content(
                model=modelo,
                contents="Responde unicamente con la palabra: listo",
            )
            texto = (respuesta.text or "").strip().replace("\n", " ")[:30]
            print(f"  OK      {modelo:<28} -> {texto}")
            funcionan.append(modelo)
        except Exception as error:
            # Nos quedamos solo con el código del error, no con el traceback.
            mensaje = str(error).replace("\n", " ")
            codigo = "503 saturado" if "503" in mensaje else (
                "404 no disponible" if "404" in mensaje else (
                    "429 sin cuota" if "429" in mensaje else mensaje[:60]
                )
            )
            print(f"  FALLA   {modelo:<28} -> {codigo}")

    print()
    if funcionan:
        print("Usa este en agente.py:")
        print(f'    MODELO = "{funcionan[0]}"')
    else:
        print("Ninguno respondio. Espera unos minutos y vuelve a correrlo.")


if __name__ == "__main__":
    main()
