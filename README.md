# Agente de inventario con IA

Le haces una pregunta en español sobre tu inventario —"¿qué productos están
en riesgo?"— y el agente lee la política de la empresa, consulta la base de
datos, calcula las cifras exactas y te entrega un reporte escrito. La IA
decide qué pasos dar; los números los calcula el programa, no la IA, para
que nunca haya un error de cuenta en el reporte. Además, cada consulta
queda registrada con su costo exacto (una corrida completa cuesta menos de
un décimo de centavo de dólar).

![demo](demo.gif)

*La misma orden ejecutada sobre los dos proveedores, cambiando solo una
variable de entorno (`$env:PROVEEDOR="claude"`): el costo pasa de $0 con
Gemini a $0.001565 con Claude.*

```
PS C:\...\agente-herramientas> python agente.py "Revisa que productos estan en riesgo segun la politica interna y escribe un reporte"
Objetivo: Revisa que productos estan en riesgo segun la politica interna y escribe un reporte

  [1] el modelo llama: leer_archivo({'nombre_archivo': 'politica_stock.txt'})
  [2] el modelo llama: calcular_valor_inmovilizado({'umbral_general': 3, 'umbral_redes': 5})
  [3] el modelo llama: escribir_reporte({'nombre_archivo': 'reporte_riesgo.md', 'contenido': '...'})
He revisado la política interna de stock, calculado las cifras con la herramienta correspondiente y generado el reporte de inventario.

El reporte ha sido guardado exitosamente con el nombre `reporte_riesgo.md`.

**Resumen del reporte:**
- **Valor Total Inmovilizado (todos los productos):** 16310.55
- **Subtotal de los productos en riesgo:** 3174.50
- **Productos en riesgo y agotados detectados:** Laptop Lenovo ThinkPad E14, Monitor Samsung 24 pulgadas, Mouse Logitech M170, Router Mikrotik hAP ax2 y Disco SSD Kingston 480GB (agotado).

Costo de esta corrida: $0.000000

PS C:\...\agente-herramientas> $env:PROVEEDOR="claude"
PS C:\...\agente-herramientas> python agente.py "Revisa que productos estan en riesgo segun la politica interna y escribe un reporte"
Objetivo: Revisa que productos estan en riesgo segun la politica interna y escribe un reporte

  [1] el modelo llama: leer_archivo({'nombre_archivo': 'politica_stock.txt'})
  [2] el modelo llama: calcular_valor_inmovilizado({'umbral_general': 3, 'umbral_redes': 5})
  [3] el modelo llama: escribir_reporte({'nombre_archivo': 'reporte_riesgo_inventario.md', 'contenido': '...'})
Revisé la política interna de stock y generé el reporte en `reportes\reporte_riesgo_inventario.md`.

**Productos en riesgo (5):**

| Producto | Categoría | Cantidad | Estado |
|---|---|---|---|
| Laptop Lenovo ThinkPad E14 | laptops | 3 | En riesgo |
| Monitor Samsung 24 pulgadas | monitores | 2 | En riesgo |
| Mouse Logitech M170 | perifericos | 1 | En riesgo |
| Router Mikrotik hAP ax2 | redes | 4 | En riesgo (umbral de redes, 5) |
| Disco SSD Kingston 480GB | almacenamiento | 0 | **Agotado** |

**Acción urgente:** el Disco SSD Kingston 480GB está agotado. La política exige reportarlo de inmediato al área de compras.

**Cifras:**
- Subtotal de los productos en riesgo: 3174.50
- Valor total inmovilizado (todos los productos del inventario): 16310.55

Costo de esta corrida: $0.001565
```

Las dos corridas dieron cifras idénticas: 16310.55 de valor total
inmovilizado y 3174.50 de subtotal en riesgo. Coinciden porque el cálculo lo
hace `calcular_valor_inmovilizado` en Python, no el modelo. Que dos
proveedores distintos produzcan el mismo número es la evidencia de que sacar
la aritmética del modelo era la decisión correcta.

La presentación, en cambio, sí difiere: Claude escribió el reporte como
tabla Markdown y Gemini como lista con viñetas, porque en este proyecto el
formato de salida no está restringido por un esquema.

## Qué hace

La pregunta, en lenguaje natural:

```
Revisa qué productos están en riesgo según la política interna y escribe un reporte
```

El modelo decide por sí solo qué herramientas usar y en qué orden. Esta es
la salida real de una corrida con **Claude (`claude-haiku-5-5`)**:

```
[1] el modelo llama: leer_archivo({'nombre_archivo': 'politica_stock.txt'})
[2] el modelo llama: calcular_valor_inmovilizado({'umbral_general': 3, 'umbral_redes': 5})
[3] el modelo llama: escribir_reporte({'nombre_archivo': 'reporte_riesgo_stock.md', 'contenido': '...'})
```

Primero lee la política escrita en prosa y deduce de ella los umbrales: 3
unidades en general y 5 para la categoría `redes`. Después le pide al
código las cifras exactas y al final escribe el reporte. Esa corrida hizo 4
llamadas a la API (las tres de arriba más la respuesta final) y costó
**$0.001532**.

Fragmento del reporte generado (`reportes/reporte_riesgo_stock.md`):

```markdown
| Producto | Categoria | Cantidad | Precio unitario | Valor (cantidad por precio) | Estado |
|---|---|---|---|---|---|
| Laptop Lenovo ThinkPad E14 | laptops | 3 | 820.00 | 2460.00 | EN RIESGO |
| Monitor Samsung 24 pulgadas | monitores | 2 | 155.00 | 310.00 | EN RIESGO |
| Mouse Logitech M170 | perifericos | 1 | 12.50 | 12.50 | EN RIESGO |
| Router Mikrotik hAP ax2 | redes | 4 | 98.00 | 392.00 | EN RIESGO |
| Disco SSD Kingston 480GB | almacenamiento | 0 | 38.75 | 0.00 | AGOTADO |

## Cifras

- Subtotal de los productos en riesgo (incluye el producto agotado, valor 0.00): 3174.50
- VALOR TOTAL INMOVILIZADO de todos los productos del inventario: 16310.55

Nota: el valor total inmovilizado corresponde a todos los productos del
inventario. El subtotal de 3174.50 corresponde solo a los productos en
riesgo y no debe confundirse con el total.
```

La nota final la escribió el modelo por su cuenta. Es justo el error que
cometía la primera versión del agente (ver *Decisiones de diseño*), y
muestra que la instrucción de sistema funciona.

## Control de costos

Cada llamada a la API se registra en `consumo.jsonl` con los tokens que
**la propia API reporta en su respuesta** (`response.usage` en Claude,
`usage_metadata` en Gemini). No se estima nada. `saldo.py` lee ese archivo,
sin llamar a ninguna API, y muestra el estado del saldo. Salida real
después de tres corridas:

```
Saldo inicial:          $5.0000
Total gastado:          $0.0031
Saldo restante:         $4.9969
Llamadas registradas:   12
Corridas registradas:   3
Costo promedio/corrida: $0.0010
Consumido:              [------------------------------] 0.06%
```

Precios en `costos.py` (dólares por millón de tokens):

| Modelo | Entrada | Salida |
|---|---|---|
| `claude-haiku-5-5` (prompt de hasta 100K tokens) | 0.10 | 0.50 |
| `claude-haiku-5-5` (prompt de más de 100K tokens) | 0.50 | 2.50 |
| `gemini-3.5-flash-lite` (nivel gratuito) | 0.00 | 0.00 |

## Cómo funciona

El modelo **no ejecuta nada**. El bucle de *tool use*, escrito a mano en
`agente.py`, es este:

1. Se le describen al modelo las herramientas disponibles: nombre, para qué
   sirven y qué parámetros reciben. Nunca ve el código, solo la descripción.
2. Se le envía la pregunta del usuario.
3. El modelo responde pidiendo una herramienta con ciertos argumentos.
4. El programa ejecuta esa función en Python y le devuelve el resultado.
5. Se repite hasta que el modelo responde con texto en vez de pedir otra
   herramienta.

La ejecución automática de funciones está desactivada a propósito para que
cada paso se vea en la consola.

| Herramienta | Qué hace |
|---|---|
| `consultar_inventario(categoria)` | Consulta SQLite y devuelve productos |
| `leer_archivo(nombre_archivo)` | Lee un archivo de la carpeta `datos/` |
| `calcular_valor_inmovilizado(umbrales)` | Hace las cuentas exactas en Python |
| `escribir_reporte(nombre, contenido)` | Escribe el reporte en `reportes/` |

## Dos proveedores

El mismo agente funciona con **Gemini** o con **Claude**, según la
variable de entorno `PROVEEDOR`. El bucle no sabe qué proveedor usa: llama
a una función `llamar_modelo(historial, declaraciones)` que siempre
devuelve `(llamadas, texto_final, uso)`. Cada proveedor traduce el
historial a su formato justo antes de llamar a su API.

| | Gemini | Claude |
|---|---|---|
| Instrucción de sistema | dentro de `GenerateContentConfig` | parámetro `system` |
| Esquema de herramientas | `types.FunctionDeclaration` / `parameters` | JSON Schema en `input_schema` |
| Rol del modelo | `"model"` | `"assistant"` |
| Pedido de herramienta | parte con `function_call` | bloque `tool_use` con `id` |
| Resultado de herramienta | `function_response`, se asocia por **nombre** | bloque `tool_result`, se asocia por **id** |
| Tokens usados | `usage_metadata` | `response.usage` |
| Ejecución automática | existe; aquí se desactiva | `messages.create` nunca ejecuta nada |

Las declaraciones de las herramientas se escriben una sola vez, en formato
Gemini, y `declaracion_a_claude()` las convierte a JSON Schema para Claude.
El turno del modelo se guarda en el historial tal cual lo devolvió la API,
porque los dos proveedores incluyen datos internos (firmas de pensamiento
en Gemini, bloques de razonamiento en Claude) que hay que devolverles sin
modificar.

## Decisiones de diseño

**El cálculo lo hace Python, no el modelo.** La primera versión dejaba que
el modelo sumara. El reporte se veía impecable y tenía dos fallas:

1. **Error de alcance.** Reportó como "valor total inmovilizado" el
   subtotal de los cinco productos en riesgo (3174.50), cuando la política
   pedía el total de *todos* los productos (16310.55). La aritmética estaba
   bien; lo que estaba mal era el **alcance**, y el reporte no daba ninguna
   señal de ello.
2. Escribió LaTeX dentro de un archivo Markdown, que no se renderiza.

Ninguna de las dos se corrigió tocando la lógica del agente. Se añadió
`calcular_valor_inmovilizado`, que hace la aritmética en Python y devuelve
el total y el subtotal **etiquetados por separado**, y se endurecieron las
reglas de la instrucción de sistema.

El reparto queda así: el modelo hace lo difuso, que es leer una política
escrita en prosa y deducir que el umbral de redes es 5 y el general es 3.
Le pasa esos números a la herramienta, y el cálculo exacto nunca pasa por
el modelo.

## Seguridad

Los argumentos los genera el modelo, así que se tratan como entrada no
confiable:

- Las consultas SQL usan **parámetros ligados** (`?`), nunca concatenación
  de texto, para evitar inyección SQL.
- Las rutas de archivo pasan por `os.path.basename()` para que el modelo no
  pueda salir de la carpeta con rutas como `../../`.
- Si una herramienta falla, el error se **devuelve al modelo** como texto en
  vez de romper el programa, para que pueda corregir e intentar otra vez.
- `MAX_ITERACIONES` (10) corta el bucle si el modelo se queda dando vueltas.
- Las claves de API se leen solo de variables de entorno; nunca están en el
  código.

## Instalación y uso

Requiere Python 3.10 o superior.

```bash
pip install -r requirements.txt
python crear_db.py          # crea inventario.db y datos/politica_stock.txt
```

**Con Gemini** (proveedor por defecto):

```bash
export GEMINI_API_KEY="tu_clave"
python agente.py "Revisa qué productos están en riesgo según la política interna y escribe un reporte"
```

**Con Claude:**

```bash
export ANTHROPIC_API_KEY="tu_clave"
export PROVEEDOR=claude
python agente.py "Revisa qué productos están en riesgo según la política interna y escribe un reporte"
```

En Windows (PowerShell): `$env:PROVEEDOR="claude"` y
`$env:ANTHROPIC_API_KEY="tu_clave"`.

**Ver el gasto acumulado:**

```bash
python saldo.py
```

Ajusta `SALDO_INICIAL` al principio de `saldo.py` con el saldo que cargaste.
