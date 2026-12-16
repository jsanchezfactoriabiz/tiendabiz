"""
Lógica de negocio de TiendaBIZ sobre SQLite.

Este módulo NO sabe nada de Gemini: son funciones Python normales que se pueden
probar con pytest sin gastar cuota. El agente (modulo2_tools/agente_tools.py) solo
las "envuelve" como tools.

Reglas de diseño de tools que aplica cada bloque:
  - Salida compacta: cada función devuelve solo los campos que el modelo necesita.
  - Error útil: ErrorTienda con 3 partes (qué falló + dato concreto + qué hacer ahora).
  - Lectura/escritura: buscar_productos, ver_producto y ver_carrito solo leen;
    anadir_al_carrito, quitar_del_carrito y crear_checkout escriben.
  - Idempotencia: crear_checkout con la misma idempotency_key devuelve el mismo pedido;
    quitar_del_carrito lo es por diseño (fija la cantidad final, no resta).
  - Las reglas de seguridad (límite por pedido, stock) viven AQUÍ, en el código,
    no en el prompt del modelo.
"""

import os
import sqlite3
import uuid

from dotenv import load_dotenv

# Sin override: mandan las variables que pasa el host (Claude Desktop, Docker,
# Render); el .env solo rellena las que falten.
load_dotenv(override=False)

# Límite por pedido: es un control de código, no una instrucción al modelo.
LIMITE_POR_PEDIDO_EUR = float(os.getenv("LIMITE_POR_PEDIDO_EUR", "100"))

CATALOGO_INICIAL = [
    # (sku, nombre, precio € con IVA, stock)
    ("TAZA-01", "Taza blanca FactoriaBIZ", 9.50, 40),
    ("TAZA-02", "Taza térmica acero", 14.90, 15),
    ("CAMI-01", "Camiseta algodón orgánico", 19.90, 25),
    ("LIBR-01", "Libreta A5 punteada", 6.75, 60),
    ("BOTE-01", "Botella reutilizable 750 ml", 12.00, 0),
]

# Conexión activa del módulo. Las funciones de tienda no la reciben como argumento
# para que su firma coincida exactamente con el esquema de la tool que ve el modelo.
_conexion = None


class ErrorTienda(Exception):
    """Error de negocio. El mensaje siempre dice: qué falló + dato concreto + qué hacer ahora.

    El agente se lo devuelve al modelo como function_result con is_error: true,
    para que el modelo pueda corregirse en la siguiente vuelta.
    """


# ---------------------------------------------------------------------------
# CONEXIÓN Y ESQUEMA
# ---------------------------------------------------------------------------

def conectar(ruta=None):
    """Abre la BD (por defecto TIENDA_DB del .env o "tienda.db"), crea tablas y catálogo.

    Los tests pasan ":memory:" para tener una BD nueva y aislada en cada test.
    """
    global _conexion
    if ruta is None:
        ruta = os.getenv("TIENDA_DB", "tienda.db")
    if _conexion is not None:
        _conexion.close()

    con = sqlite3.connect(ruta)
    con.row_factory = sqlite3.Row
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS productos (
            sku    TEXT PRIMARY KEY,
            nombre TEXT NOT NULL,
            precio REAL NOT NULL,
            stock  INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS carrito_lineas (
            carrito_id TEXT NOT NULL,
            sku        TEXT NOT NULL REFERENCES productos(sku),
            cantidad   INTEGER NOT NULL,
            PRIMARY KEY (carrito_id, sku)
        );
        -- idempotency_key UNIQUE: la BD garantiza que no haya dos pedidos con la misma clave
        CREATE TABLE IF NOT EXISTS checkouts (
            checkout_id     TEXT PRIMARY KEY,
            carrito_id      TEXT NOT NULL,
            idempotency_key TEXT NOT NULL UNIQUE,
            total           REAL NOT NULL,
            estado          TEXT NOT NULL
        );
        """
    )
    # Carga el catálogo solo si la tabla está vacía (no pisa datos existentes)
    if con.execute("SELECT COUNT(*) FROM productos").fetchone()[0] == 0:
        con.executemany("INSERT INTO productos VALUES (?, ?, ?, ?)", CATALOGO_INICIAL)
    con.commit()

    _conexion = con
    return con


def _con():
    """Devuelve la conexión activa (la abre con la ruta por defecto si hace falta)."""
    return _conexion if _conexion is not None else conectar()


def _producto(fila):
    """Salida compacta: solo los 4 campos que el modelo necesita."""
    return {"sku": fila["sku"], "nombre": fila["nombre"],
            "precio": fila["precio"], "stock": fila["stock"]}


# ---------------------------------------------------------------------------
# TOOLS DE LECTURA (no modifican nada: se pueden repetir sin riesgo)
# ---------------------------------------------------------------------------

def buscar_productos(query, precio_max=None):
    """Busca por texto (sin distinguir mayúsculas) y, opcionalmente, por precio máximo.

    Salida compacta: lista de {sku, nombre, precio, stock} ordenada por precio.
    """
    texto = str(query).casefold()
    filas = _con().execute("SELECT * FROM productos ORDER BY precio").fetchall()
    # El filtro de texto se hace en Python con casefold() porque LOWER() de SQLite
    # no convierte letras con tilde (p. ej. "Térmica").
    resultado = [
        _producto(f) for f in filas
        if texto in f["nombre"].casefold() or texto in f["sku"].casefold()
    ]
    if precio_max is not None:
        resultado = [p for p in resultado if p["precio"] <= precio_max]
    return resultado


def ver_producto(sku):
    """Ficha de un producto por SKU. Error útil si el SKU no existe."""
    fila = _con().execute("SELECT * FROM productos WHERE sku = ?", (sku,)).fetchone()
    if fila is None:
        raise ErrorTienda(
            f"No existe el producto {sku}. Usa buscar_productos para ver los SKU válidos."
        )
    return _producto(fila)


def ver_carrito(carrito_id):
    """Contenido del carrito con el total en € redondeado a 2 decimales."""
    filas = _con().execute(
        """
        SELECT l.sku, p.nombre, p.precio, l.cantidad
        FROM carrito_lineas l JOIN productos p ON p.sku = l.sku
        WHERE l.carrito_id = ?
        ORDER BY l.sku
        """,
        (carrito_id,),
    ).fetchall()
    lineas = [{"sku": f["sku"], "nombre": f["nombre"],
               "precio": f["precio"], "cantidad": f["cantidad"]} for f in filas]
    total = round(sum(l["precio"] * l["cantidad"] for l in lineas), 2)
    return {"carrito_id": carrito_id, "lineas": lineas, "total_eur": total}


# ---------------------------------------------------------------------------
# TOOLS DE ESCRITURA (modifican estado: validan todo antes de escribir)
# ---------------------------------------------------------------------------

def anadir_al_carrito(carrito_id, sku, cantidad):
    """Añade unidades de un producto al carrito y devuelve el carrito actualizado."""
    # El esquema ya dice "integer 1..10", pero el código no se fía del modelo: valida otra vez.
    # Se acepta 2.0 como 2 porque algunos modelos serializan los enteros como float.
    if isinstance(cantidad, float) and cantidad.is_integer():
        cantidad = int(cantidad)
    if isinstance(cantidad, bool) or not isinstance(cantidad, int) or not 1 <= cantidad <= 10:
        raise ErrorTienda(
            f"Cantidad no válida: {cantidad!r}. Indica un número entero entre 1 y 10."
        )

    producto = ver_producto(sku)  # lanza ErrorTienda útil si el SKU no existe
    con = _con()

    if producto["stock"] == 0:
        raise ErrorTienda(
            f"{sku} está agotado (stock 0). Usa buscar_productos para ofrecer "
            "otra alternativa o avisa al usuario."
        )

    fila = con.execute(
        "SELECT cantidad FROM carrito_lineas WHERE carrito_id = ? AND sku = ?",
        (carrito_id, sku),
    ).fetchone()
    ya_en_carrito = fila["cantidad"] if fila else 0
    if ya_en_carrito + cantidad > producto["stock"]:
        quedan = producto["stock"] - ya_en_carrito
        raise ErrorTienda(
            f"No hay stock suficiente de {sku}: pides {cantidad}, ya tienes "
            f"{ya_en_carrito} en el carrito y el stock es {producto['stock']} "
            f"(puedes añadir como máximo {quedan}). Pide al usuario que reduzca la cantidad."
        )

    con.execute(
        """
        INSERT INTO carrito_lineas (carrito_id, sku, cantidad) VALUES (?, ?, ?)
        ON CONFLICT(carrito_id, sku) DO UPDATE SET cantidad = cantidad + excluded.cantidad
        """,
        (carrito_id, sku, cantidad),
    )
    con.commit()
    return ver_carrito(carrito_id)


def quitar_del_carrito(carrito_id, sku, cantidad_final):
    """Fija la cantidad de un producto del carrito (0 = eliminarlo) y devuelve el carrito.

    Idempotente por diseño, sin idempotency_key: ASIGNA la cantidad final en lugar de
    restar, así que repetir la misma llamada deja el carrito igual.
    """
    # Igual que en anadir_al_carrito: el código valida aunque el esquema ya lo diga.
    if isinstance(cantidad_final, float) and cantidad_final.is_integer():
        cantidad_final = int(cantidad_final)
    if (isinstance(cantidad_final, bool) or not isinstance(cantidad_final, int)
            or not 0 <= cantidad_final <= 10):
        raise ErrorTienda(
            f"Cantidad final no válida: {cantidad_final!r}. Indica un número entero "
            "entre 0 y 10 (0 = eliminar el producto del carrito)."
        )

    con = _con()
    fila = con.execute(
        "SELECT cantidad FROM carrito_lineas WHERE carrito_id = ? AND sku = ?",
        (carrito_id, sku),
    ).fetchone()
    if fila is None:
        raise ErrorTienda(
            f"{sku} no está en el carrito {carrito_id}. "
            "Usa ver_carrito para ver qué productos contiene."
        )

    actual = fila["cantidad"]
    if cantidad_final > actual:
        raise ErrorTienda(
            f"{sku} tiene {actual} unidades en el carrito y esta tool solo reduce. "
            "Para añadir unidades usa anadir_al_carrito."
        )

    if cantidad_final == 0:
        con.execute(
            "DELETE FROM carrito_lineas WHERE carrito_id = ? AND sku = ?",
            (carrito_id, sku),
        )
    else:
        # ASIGNAR, nunca restar: es lo que hace la llamada idempotente
        con.execute(
            "UPDATE carrito_lineas SET cantidad = ? WHERE carrito_id = ? AND sku = ?",
            (cantidad_final, carrito_id, sku),
        )
    con.commit()
    return ver_carrito(carrito_id)


def _checkout(fila):
    return {"checkout_id": fila["checkout_id"], "carrito_id": fila["carrito_id"],
            "idempotency_key": fila["idempotency_key"], "total": fila["total"],
            "estado": fila["estado"]}


def crear_checkout(carrito_id, idempotency_key):
    """Prepara el pedido (estado "pendiente"). NO cobra: en este módulo no hay ninguna
    función de pago, así que el agente no tiene forma de pagar.
    """
    con = _con()

    # Idempotencia: si el modelo repite la llamada (reintento, bucle...), devolvemos el
    # MISMO checkout en lugar de crear un pedido duplicado.
    existente = con.execute(
        "SELECT * FROM checkouts WHERE idempotency_key = ?", (idempotency_key,)
    ).fetchone()
    if existente is not None:
        return _checkout(existente)

    carrito = ver_carrito(carrito_id)
    if not carrito["lineas"]:
        raise ErrorTienda(
            f"El carrito {carrito_id} está vacío. Usa anadir_al_carrito antes de crear el checkout."
        )

    # Límite por pedido: la garantía está en el código. Si se supera, no se crea nada.
    total = carrito["total_eur"]
    if total > LIMITE_POR_PEDIDO_EUR:
        raise ErrorTienda(
            f"El total {total:.2f} € supera el límite por pedido de "
            f"{LIMITE_POR_PEDIDO_EUR:g} €. Pide al usuario que reduzca el pedido."
        )

    checkout_id = "co_" + uuid.uuid4().hex[:12]
    con.execute(
        "INSERT INTO checkouts VALUES (?, ?, ?, ?, ?)",
        (checkout_id, carrito_id, idempotency_key, total, "pendiente"),
    )
    con.commit()
    return {"checkout_id": checkout_id, "carrito_id": carrito_id,
            "idempotency_key": idempotency_key, "total": total, "estado": "pendiente"}
