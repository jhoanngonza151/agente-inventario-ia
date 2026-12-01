"""
agente.py
---------
Agente con cuatro herramientas que funciona con dos proveedores: Gemini
(google-genai) o Claude (anthropic), usando function calling manual.

La idea de un agente es simple: el modelo no ejecuta nada por sí mismo.
Nosotros le DESCRIBIMOS qué funciones existen; él decide cuál llamar y con
qué argumentos; nosotros la ejecutamos y le devolvemos el resultado.
Eso se repite en bucle hasta que el modelo responde con texto en vez de
pedir otra herramienta.

Uso:
    python agente.py "Dime qué productos están por agotarse y escribe un reporte"

El proveedor se elige con la variable de entorno PROVEEDOR ("gemini" por
defecto, o "claude"). Gemini necesita GEMINI_API_KEY y Claude necesita
ANTHROPIC_API_KEY.
"""

import os
import sqlite3
import sys
from datetime import datetime

import anthropic
from google import genai
from google.genai import types

import costos

MODELO_GEMINI = "gemini-3.5-flash-lite"
MODELO_CLAUDE = "claude-haiku-5-5"
MAX_TOKENS_CLAUDE = 16000  # tope de tokens de salida por respuesta (Claude lo exige)
BASE_DATOS = "inventario.db"
CARPETA_DATOS = "datos"
MAX_ITERACIONES = 10  # cortafuegos: evita que el bucle se vaya al infinito


# ---------------------------------------------------------------------------
# 1. LAS HERRAMIENTAS (funciones normales de Python)
# ---------------------------------------------------------------------------

def consultar_inventario(categoria: str = "") -> str:
    """Consulta la base SQLite y devuelve los productos como texto."""
    if not os.path.exists(BASE_DATOS):
        return f"Error: no existe la base de datos {BASE_DATOS}. Ejecuta crear_db.py primero."

    conexion = sqlite3.connect(BASE_DATOS)
    cursor = conexion.cursor()

    if categoria:
        # Parámetro ligado (?) en vez de concatenar texto: así se evita
        # inyección SQL. El modelo nos pasa texto que no controlamos.
        cursor.execute(
            "SELECT nombre, categoria, cantidad, precio FROM productos WHERE categoria = ?",
            (categoria,),
        )
    else:
        cursor.execute("SELECT nombre, categoria, cantidad, precio FROM productos")

    filas = cursor.fetchall()
    conexion.close()

    if not filas:
        return "No se encontraron productos."

    lineas = ["nombre | categoria | cantidad | precio"]
    for nombre, cat, cantidad, precio in filas:
        lineas.append(f"{nombre} | {cat} | {cantidad} | {precio:.2f}")
    return "\n".join(lineas)


def leer_archivo(nombre_archivo: str) -> str:
    """Lee un archivo de texto de la carpeta de datos."""
    ruta = os.path.join(CARPETA_DATOS, os.path.basename(nombre_archivo))

    if not os.path.exists(ruta):
        disponibles = os.listdir(CARPETA_DATOS) if os.path.isdir(CARPETA_DATOS) else []
        return f"No existe {nombre_archivo}. Disponibles: {disponibles}"

    with open(ruta, "r", encoding="utf-8") as f:
        return f.read()


def escribir_reporte(nombre_archivo: str, contenido: str) -> str:
    """Escribe un reporte en la carpeta de salida."""
    os.makedirs("reportes", exist_ok=True)
    # basename() evita que el modelo escriba fuera de la carpeta usando
    # rutas como ../../algo
    ruta = os.path.join("reportes", os.path.basename(nombre_archivo))

    with open(ruta, "w", encoding="utf-8") as f:
        f.write(contenido)

    return f"Reporte guardado en {ruta} ({len(contenido)} caracteres)."


def calcular_valor_inmovilizado(umbral_general: int, umbral_redes: int) -> str:
    """Calcula en Python las cifras del inventario.

    Esta herramienta existe porque un modelo de lenguaje no debe hacer
    aritmética: acierta casi siempre, y ese 'casi' es inaceptable en un
    reporte. El modelo aporta lo que sabe hacer (leer la política en prosa
    y deducir los umbrales); el cálculo exacto lo hace este código.

    Devuelve las dos cifras por separado y etiquetadas, para que no se
    confunda el total con el subtotal.
    """
    if not os.path.exists(BASE_DATOS):
        return f"Error: no existe la base de datos {BASE_DATOS}."

    conexion = sqlite3.connect(BASE_DATOS)
    cursor = conexion.cursor()
    cursor.execute("SELECT nombre, categoria, cantidad, precio FROM productos")
    filas = cursor.fetchall()
    conexion.close()

    total_general = 0.0
    total_en_riesgo = 0.0
    detalle_riesgo = []

    for nombre, categoria, cantidad, precio in filas:
        valor = cantidad * precio
        total_general += valor

        umbral = umbral_redes if categoria == "redes" else umbral_general
        if cantidad <= umbral:
            total_en_riesgo += valor
            estado = "AGOTADO" if cantidad == 0 else "EN RIESGO"
            detalle_riesgo.append(
                f"  {nombre} | {categoria} | {cantidad} x {precio:.2f} = {valor:.2f} | {estado}"
            )

    lineas = [
        f"Umbrales aplicados: general <= {umbral_general}, redes <= {umbral_redes}",
        "",
        "Productos que cumplen el criterio de riesgo:",
        *detalle_riesgo,
        "",
        f"SUBTOTAL de los productos en riesgo: {total_en_riesgo:.2f}",
        f"VALOR TOTAL INMOVILIZADO (todos los productos del inventario): {total_general:.2f}",
    ]
    return "\n".join(lineas)


# Mapa nombre -> función real. El modelo devuelve el nombre como texto;
# aquí lo traducimos a la función de Python que toca ejecutar.
FUNCIONES = {
    "consultar_inventario": consultar_inventario,
    "leer_archivo": leer_archivo,
    "escribir_reporte": escribir_reporte,
    "calcular_valor_inmovilizado": calcular_valor_inmovilizado,
}


# ---------------------------------------------------------------------------
# 2. LAS DECLARACIONES (cómo le explicamos al modelo qué existe)
# ---------------------------------------------------------------------------
# El modelo nunca ve el código. Solo ve esta descripción. Si la descripción
# es mala, el modelo elige mal la herramienta. Escribir bien esto es la mitad
# del trabajo de un agente.

DECLARACIONES = [
    types.FunctionDeclaration(
        name="consultar_inventario",
        description=(
            "Consulta la base de datos de inventario y devuelve los productos "
            "con su categoría, cantidad disponible y precio."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "categoria": types.Schema(
                    type=types.Type.STRING,
                    description=(
                        "Categoría a filtrar, por ejemplo 'laptops'. "
                        "Deja vacío para traer todos los productos."
                    ),
                ),
            },
        ),
    ),
    types.FunctionDeclaration(
        name="leer_archivo",
        description=(
            "Lee un archivo de texto de la carpeta de datos, por ejemplo notas "
            "o políticas internas de la empresa."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "nombre_archivo": types.Schema(
                    type=types.Type.STRING,
                    description="Nombre del archivo, por ejemplo 'politica_stock.txt'.",
                ),
            },
            required=["nombre_archivo"],
        ),
    ),
    types.FunctionDeclaration(
        name="escribir_reporte",
        description=(
            "Escribe un reporte final en un archivo de texto. Úsala solo cuando "
            "ya tengas toda la información necesaria."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "nombre_archivo": types.Schema(
                    type=types.Type.STRING,
                    description="Nombre del archivo de salida, por ejemplo 'reporte.md'.",
                ),
                "contenido": types.Schema(
                    type=types.Type.STRING,
                    description="Texto completo del reporte.",
                ),
            },
            required=["nombre_archivo", "contenido"],
        ),
    ),
    types.FunctionDeclaration(
        name="calcular_valor_inmovilizado",
        description=(
            "Calcula con exactitud las cifras del inventario: el valor total "
            "inmovilizado de TODOS los productos, el subtotal de los productos "
            "en riesgo, y el detalle de cada uno. Úsala SIEMPRE para obtener "
            "cualquier cifra. Nunca calcules sumas ni multiplicaciones por tu "
            "cuenta. Antes de llamarla debes leer la política para saber qué "
            "umbrales aplicar."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "umbral_general": types.Schema(
                    type=types.Type.INTEGER,
                    description=(
                        "Cantidad máxima para considerar un producto en riesgo, "
                        "según la política interna."
                    ),
                ),
                "umbral_redes": types.Schema(
                    type=types.Type.INTEGER,
                    description=(
                        "Umbral especial para la categoría 'redes', según la "
                        "política interna."
                    ),
                ),
            },
            required=["umbral_general", "umbral_redes"],
        ),
    ),
]


# ---------------------------------------------------------------------------
# 3. LA CAPA DE PROVEEDORES
# ---------------------------------------------------------------------------
# Cada proveedor tiene UNA función con la misma firma:
#
#     llamar_xxx(historial, declaraciones) -> (llamadas, texto_final, uso)
#
#   - llamadas: lista de diccionarios {"id", "nombre", "argumentos"}.
#               Vacía si el modelo ya no pide herramientas.
#   - texto_final: el texto que devolvió el modelo ("" si solo pidió herramientas).
#   - uso: {"proveedor", "modelo", "tokens_entrada", "tokens_salida"},
#          leído de la respuesta REAL de la API.
#
# Así el bucle del agente no sabe ni le importa qué proveedor está usando.
#
# EL HISTORIAL NEUTRO
# Gemini y Claude guardan la conversación en formatos distintos. Para que el
# bucle no dependa de ninguno, el historial es una lista de diccionarios
# simples con tres tipos de entrada:
#
#   {"rol": "usuario",      "texto": "..."}
#   {"rol": "modelo",       "contenido": <respuesta original del proveedor>}
#   {"rol": "herramientas", "resultados": [{"id", "nombre", "resultado"}, ...]}
#
# Cada función de proveedor traduce este historial a su formato justo antes
# de llamar a la API.
#
# ¿Por qué el turno del modelo se guarda "tal cual" y no como texto? Porque
# ambos proveedores meten datos internos en su respuesta que hay que
# devolverles sin tocar en la siguiente llamada: Gemini añade "firmas de
# pensamiento" a las llamadas a funciones, y Claude Haiku 5.5 devuelve
# bloques de razonamiento (thinking). Si los reconstruimos a mano, se pierden.
# Por eso cada función de proveedor añade ella misma el turno del modelo al
# historial: es la única que conoce el formato original.

INSTRUCCION_SISTEMA = (
    "Eres un asistente de inventario. Usa las herramientas disponibles "
    "para obtener información real antes de responder. No inventes datos.\n\n"
    "REGLAS OBLIGATORIAS:\n"
    "1. Nunca calcules cifras tú mismo. Ninguna suma, resta ni "
    "multiplicación. Toda cifra sale de calcular_valor_inmovilizado.\n"
    "2. Lee la política antes de calcular, para saber qué umbrales pasarle "
    "a esa herramienta.\n"
    "3. Cuando reportes el 'valor total inmovilizado' que pide la política, "
    "usa el total de TODOS los productos. Si además muestras el subtotal de "
    "los productos en riesgo, etiquétalo explícitamente como subtotal para "
    "que no se confunda con el total.\n"
    "4. Escribe el reporte en Markdown plano. Prohibido usar LaTeX o "
    "notación matemática: nada de simbolos de dolar alrededor de formulas, "
    "ni \\le, ni \\times. Escribe 'menor o igual a 3' y 'x' en palabras y "
    "simbolos normales.\n"
    "5. Cuando el usuario pida un reporte, escríbelo con escribir_reporte."
)


# --- Gemini ----------------------------------------------------------------

def historial_a_gemini(historial: list) -> list:
    """Traduce el historial neutro a la lista de types.Content de Gemini."""
    contenidos = []
    for entrada in historial:
        if entrada["rol"] == "usuario":
            contenidos.append(
                types.Content(role="user", parts=[types.Part(text=entrada["texto"])])
            )
        elif entrada["rol"] == "modelo":
            # Ya es un types.Content original: se devuelve sin cambios.
            contenidos.append(entrada["contenido"])
        elif entrada["rol"] == "herramientas":
            # En Gemini los resultados van en un turno con role="user" y una
            # parte function_response por cada herramienta. Se asocian a la
            # llamada por el NOMBRE de la función.
            partes = []
            for r in entrada["resultados"]:
                partes.append(
                    types.Part(
                        function_response=types.FunctionResponse(
                            name=r["nombre"],
                            response={"resultado": r["resultado"]},
                        )
                    )
                )
            contenidos.append(types.Content(role="user", parts=partes))
    return contenidos


def llamar_gemini(historial: list, declaraciones: list):
    clave = os.environ.get("GEMINI_API_KEY")
    if not clave:
        sys.exit("Falta la variable de entorno GEMINI_API_KEY.")

    cliente = genai.Client(api_key=clave)

    configuracion = types.GenerateContentConfig(
        # Gemini recibe la instrucción de sistema DENTRO de la configuración.
        system_instruction=INSTRUCCION_SISTEMA,
        tools=[types.Tool(function_declarations=declaraciones)],
        # Desactivamos la ejecución automática para ver el bucle a mano.
        # Es lo que hay que entender para una entrevista.
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )

    respuesta = cliente.models.generate_content(
        model=MODELO_GEMINI,
        contents=historial_a_gemini(historial),
        config=configuracion,
    )

    candidato = respuesta.candidates[0]
    partes = candidato.content.parts or []

    # Guardamos en el historial la respuesta original del modelo.
    historial.append({"rol": "modelo", "contenido": candidato.content})

    # En Gemini las llamadas vienen como partes con .function_call.
    llamadas = []
    for parte in partes:
        if parte.function_call:
            llamadas.append({
                "id": parte.function_call.id,  # Gemini puede no mandar id; no lo usamos
                "nombre": parte.function_call.name,
                "argumentos": dict(parte.function_call.args or {}),
            })

    texto_final = ""
    if not llamadas:
        texto_final = respuesta.text or ""

    # Uso real: Gemini lo reporta en usage_metadata. Los tokens de
    # "pensamiento" (thoughts_token_count) se cobran como salida, así que se
    # suman a los de la respuesta visible (candidates_token_count).
    metadatos = respuesta.usage_metadata
    tokens_entrada = 0
    tokens_salida = 0
    if metadatos:
        tokens_entrada = metadatos.prompt_token_count or 0
        tokens_salida = (metadatos.candidates_token_count or 0) + (metadatos.thoughts_token_count or 0)

    uso = {
        "proveedor": "gemini",
        "modelo": MODELO_GEMINI,
        "tokens_entrada": tokens_entrada,
        "tokens_salida": tokens_salida,
    }
    return llamadas, texto_final, uso


# --- Claude ----------------------------------------------------------------

def esquema_a_json(esquema: types.Schema) -> dict:
    """Convierte un types.Schema de Gemini a JSON Schema (lo que pide Claude).

    Gemini usa objetos tipados (types.Schema, types.Type.STRING...).
    Claude usa JSON Schema estándar: diccionarios con tipos en minúscula
    ("string", "integer", "object"). Es la misma información con otra forma.
    Es recursiva porque un objeto puede tener propiedades que son objetos.
    """
    resultado = {}
    if esquema.type is not None:
        # types.Type.STRING.value es "STRING" -> JSON Schema quiere "string".
        resultado["type"] = esquema.type.value.lower()
    if esquema.description:
        resultado["description"] = esquema.description
    if esquema.properties:
        resultado["properties"] = {}
        for nombre, sub_esquema in esquema.properties.items():
            resultado["properties"][nombre] = esquema_a_json(sub_esquema)
    if esquema.required:
        resultado["required"] = list(esquema.required)
    return resultado


def declaracion_a_claude(declaracion: types.FunctionDeclaration) -> dict:
    """Convierte una FunctionDeclaration de Gemini a una herramienta de Claude.

    Diferencia de nombres: Gemini llama 'parameters' al esquema de entrada;
    Claude lo llama 'input_schema' y exige que sea de tipo "object".
    """
    if declaracion.parameters is not None:
        esquema = esquema_a_json(declaracion.parameters)
    else:
        esquema = {"type": "object", "properties": {}}

    return {
        "name": declaracion.name,
        "description": declaracion.description,
        "input_schema": esquema,
    }


def historial_a_claude(historial: list) -> list:
    """Traduce el historial neutro a la lista de mensajes de Claude."""
    mensajes = []
    for entrada in historial:
        if entrada["rol"] == "usuario":
            mensajes.append({"role": "user", "content": entrada["texto"]})
        elif entrada["rol"] == "modelo":
            # Claude llama "assistant" al modelo (Gemini lo llama "model").
            # El contenido es la lista original de bloques de la respuesta
            # (texto, thinking, tool_use) y se devuelve sin cambios.
            mensajes.append({"role": "assistant", "content": entrada["contenido"]})
        elif entrada["rol"] == "herramientas":
            # En Claude los resultados son bloques "tool_result" dentro de un
            # mensaje "user", y se asocian a la llamada por su ID (tool_use_id),
            # no por el nombre como en Gemini. Todos los resultados de un turno
            # van juntos en un solo mensaje.
            bloques = []
            for r in entrada["resultados"]:
                bloques.append({
                    "type": "tool_result",
                    "tool_use_id": r["id"],
                    "content": r["resultado"],
                })
            mensajes.append({"role": "user", "content": bloques})
    return mensajes


def llamar_claude(historial: list, declaraciones: list):
    clave = os.environ.get("ANTHROPIC_API_KEY")
    if not clave:
        sys.exit("Falta la variable de entorno ANTHROPIC_API_KEY.")

    cliente = anthropic.Anthropic(api_key=clave)

    herramientas = [declaracion_a_claude(d) for d in declaraciones]

    # Diferencias con Gemini:
    # - La instrucción de sistema va en el parámetro 'system', no en una config.
    # - max_tokens es obligatorio.
    # - No existe ejecución automática de funciones en messages.create():
    #   Claude solo DEVUELVE las llamadas y nosotros las ejecutamos. (El SDK
    #   tiene un "tool runner" que automatiza el bucle; no lo usamos a propósito.)
    respuesta = cliente.messages.create(
        model=MODELO_CLAUDE,
        max_tokens=MAX_TOKENS_CLAUDE,
        system=INSTRUCCION_SISTEMA,
        tools=herramientas,
        messages=historial_a_claude(historial),
    )

    # Guardamos en el historial la respuesta original (todos sus bloques).
    historial.append({"rol": "modelo", "contenido": respuesta.content})

    # En Claude la respuesta es una lista de bloques; cada uno tiene .type.
    # Los que piden herramienta son de tipo "tool_use" y traen su propio id.
    llamadas = []
    textos = []
    for bloque in respuesta.content:
        if bloque.type == "tool_use":
            llamadas.append({
                "id": bloque.id,
                "nombre": bloque.name,
                "argumentos": dict(bloque.input),
            })
        elif bloque.type == "text":
            textos.append(bloque.text)

    texto_final = ""
    if not llamadas:
        texto_final = "\n".join(textos)
        # stop_reason explica por qué paró el modelo. Si no fue un final
        # normal, lo avisamos en vez de devolver un texto incompleto en silencio.
        if respuesta.stop_reason == "refusal":
            texto_final = "(el modelo rechazó la solicitud)\n" + texto_final
        elif respuesta.stop_reason == "max_tokens":
            texto_final = "(respuesta cortada: se alcanzó max_tokens)\n" + texto_final

    # Uso real: Claude lo reporta en response.usage. output_tokens ya incluye
    # los tokens de razonamiento (thinking), que se cobran como salida.
    uso = {
        "proveedor": "claude",
        "modelo": MODELO_CLAUDE,
        "tokens_entrada": respuesta.usage.input_tokens,
        "tokens_salida": respuesta.usage.output_tokens,
    }
    return llamadas, texto_final, uso


def elegir_proveedor():
    """Lee PROVEEDOR y devuelve la función que hay que usar (sin llamarla)."""
    proveedor = os.environ.get("PROVEEDOR", "gemini").lower()
    if proveedor == "gemini":
        return llamar_gemini
    if proveedor == "claude":
        return llamar_claude
    sys.exit(f'PROVEEDOR inválido: "{proveedor}". Usa "gemini" o "claude".')


# ---------------------------------------------------------------------------
# 4. EL BUCLE DEL AGENTE
# ---------------------------------------------------------------------------

def ejecutar_agente(objetivo: str):
    """Corre el agente y devuelve (texto_final, costo_total_de_la_corrida)."""
    # En Python las funciones son valores: guardamos en una variable la
    # función del proveedor elegido y el bucle solo llama a 'llamar_modelo'.
    llamar_modelo = elegir_proveedor()

    # Identificador de esta corrida, para agrupar sus llamadas en consumo.jsonl.
    corrida = datetime.now().isoformat(timespec="seconds")
    costo_corrida = 0.0

    # El historial es la memoria del agente: cada turno se acumula aquí.
    historial = [{"rol": "usuario", "texto": objetivo}]

    for iteracion in range(1, MAX_ITERACIONES + 1):
        llamadas, texto_final, uso = llamar_modelo(historial, DECLARACIONES)

        # Cada llamada a la API se registra con los tokens que ella reportó.
        costo_corrida += costos.registrar_llamada(
            corrida,
            uso["proveedor"],
            uso["modelo"],
            uso["tokens_entrada"],
            uso["tokens_salida"],
        )

        if not llamadas:
            # No pidió herramientas: terminó y está respondiendo con texto.
            return texto_final or "(el modelo no devolvió texto)", costo_corrida

        resultados = []
        for llamada in llamadas:
            nombre = llamada["nombre"]
            argumentos = llamada["argumentos"]
            print(f"  [{iteracion}] el modelo llama: {nombre}({argumentos})")

            funcion = FUNCIONES.get(nombre)
            if funcion is None:
                resultado = f"Error: la herramienta {nombre} no existe."
            else:
                try:
                    resultado = funcion(**argumentos)
                except Exception as error:
                    # Le devolvemos el error al modelo para que pueda corregir
                    # e intentar de nuevo, en vez de reventar el programa.
                    resultado = f"Error ejecutando {nombre}: {error}"

            resultados.append({"id": llamada["id"], "nombre": nombre, "resultado": resultado})

        # Devolvemos los resultados al modelo y el bucle vuelve a empezar.
        historial.append({"rol": "herramientas", "resultados": resultados})

    return "Se alcanzó el máximo de iteraciones sin una respuesta final.", costo_corrida


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit('Uso: python agente.py "<lo que quieres que haga>"')

    objetivo = " ".join(sys.argv[1:])
    print(f"Objetivo: {objetivo}\n")
    texto, costo = ejecutar_agente(objetivo)
    print(texto)
    print(f"\nCosto de esta corrida: ${costo:.6f}")


if __name__ == "__main__":
    main()
