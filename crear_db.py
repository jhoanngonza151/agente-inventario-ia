"""
crear_db.py
-----------
Crea la base de datos de ejemplo y los archivos de datos que usa el agente.
Ejecutar una sola vez antes de agente.py:

    python crear_db.py
"""

import os
import sqlite3

PRODUCTOS = [
    ("Laptop Lenovo ThinkPad E14", "laptops", 3, 820.00),
    ("Laptop HP ProBook 450", "laptops", 12, 740.50),
    ("Monitor Samsung 24 pulgadas", "monitores", 2, 155.00),
    ("Monitor LG UltraWide 29", "monitores", 7, 310.99),
    ("Teclado mecanico Redragon", "perifericos", 25, 42.90),
    ("Mouse Logitech M170", "perifericos", 1, 12.50),
    ("Router Mikrotik hAP ax2", "redes", 4, 98.00),
    ("Switch TP-Link 8 puertos", "redes", 18, 29.99),
    ("Disco SSD Kingston 480GB", "almacenamiento", 0, 38.75),
    ("Disco HDD Seagate 1TB", "almacenamiento", 9, 51.20),
]

POLITICA = """POLITICA INTERNA DE STOCK

1. Un producto se considera EN RIESGO cuando su cantidad disponible es
   menor o igual a 3 unidades.

2. Un producto se considera AGOTADO cuando su cantidad es 0. Los productos
   agotados deben reportarse de inmediato al area de compras.

3. Los productos de la categoria 'redes' son criticos para el negocio: su
   umbral de riesgo sube a 5 unidades en lugar de 3.

4. Todo reporte de inventario debe incluir el valor total inmovilizado,
   calculado como la suma de cantidad por precio de cada producto.
"""


def main() -> None:
    if os.path.exists("inventario.db"):
        os.remove("inventario.db")

    conexion = sqlite3.connect("inventario.db")
    cursor = conexion.cursor()

    cursor.execute(
        """
        CREATE TABLE productos (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre    TEXT    NOT NULL,
            categoria TEXT    NOT NULL,
            cantidad  INTEGER NOT NULL,
            precio    REAL    NOT NULL
        )
        """
    )

    cursor.executemany(
        "INSERT INTO productos (nombre, categoria, cantidad, precio) VALUES (?, ?, ?, ?)",
        PRODUCTOS,
    )

    conexion.commit()
    conexion.close()

    os.makedirs("datos", exist_ok=True)
    with open(os.path.join("datos", "politica_stock.txt"), "w", encoding="utf-8") as f:
        f.write(POLITICA)

    print(f"Base de datos creada con {len(PRODUCTOS)} productos.")
    print("Archivo datos/politica_stock.txt creado.")


if __name__ == "__main__":
    main()
