"""
Servidor MCP de TiendaBIZ (SDK oficial de MCP para Python 2.x).

Expone la lógica de tienda/db.py como tools MCP, más un resource y un prompt:

    SERVIDOR   -> mcp = MCPServer(...)       : nombre, instructions y versión
    TOOLS      -> @mcp.tool()                : docstring = description, tipos = inputSchema
    ERRORES    -> @errores_como_tool_error   : ErrorTienda -> ToolError (isError: true)
    CHECKOUT   -> clave_idempotencia()       : la calcula el SERVIDOR, no el modelo
    RESOURCE   -> tienda://politicas/envios
    PROMPT     -> compra_guiada(presupuesto)
    TRANSPORTE -> stdio (por defecto) o Streamable HTTP con --http

Stateless: el servidor no guarda nada en memoria. El estado vive en la BD y el
carrito_id viaja como argumento en cada llamada.

IMPORTANTE: nunca print() a stdout. En stdio, stdout es el canal JSON-RPC del
protocolo y cualquier print lo rompe. Los logs van a stderr con logging.

Ejecutar desde la raíz del proyecto:
    python -m modulo3_mcp.server          (stdio)
    python -m modulo3_mcp.server --http   (http://0.0.0.0:$PORT/mcp, PORT=8000 por defecto)
Instalado como paquete (tiendabiz-mcp):
    tiendabiz-mcp          (stdio)
    tiendabiz-mcp --http   (Streamable HTTP)
"""

import functools
import hashlib
import logging
import os
import sys
from typing import Annotated

from pydantic import Field

# Permite también "python modulo3_mcp/server.py" (añade la raíz al path)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mcp.server import MCPServer  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402

from tienda import db  # noqa: E402

# Logs SIEMPRE a stderr (stdout es del protocolo en stdio)
logging.basicConfig(stream=sys.stderr, level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("tiendabiz.mcp")


# ---------------------------------------------------------------------------
# SERVIDOR
# ---------------------------------------------------------------------------

mcp = MCPServer(
    "tiendabiz",
    instructions="Tienda online TiendaBIZ. Precios en EUR con IVA. Nunca cobres: "
                 "tras crear_checkout, detente y pide confirmación al usuario.",
    version="0.1.0",
)

# BD: igual que en modulo2_tools/agente_tools.py (TIENDA_DB del .env o "tienda.db")
db.conectar()


# ---------------------------------------------------------------------------
# ERRORES: ErrorTienda -> ToolError (el cliente recibe isError: true + el mensaje)
# ---------------------------------------------------------------------------

def errores_como_tool_error(funcion):
    """Convierte cualquier ErrorTienda de db.py en ToolError con el mismo mensaje.

    Un único decorador en lugar de repetir try/except en cada tool. Los fallos de
    negocio no son errores HTTP: son un resultado con isError: true.
    """
    @functools.wraps(funcion)  # conserva nombre, docstring y firma (-> inputSchema)
    async def envoltura(*args, **kwargs):
        try:
            return await funcion(*args, **kwargs)
        except db.ErrorTienda as e:
            log.info("ErrorTienda en %s: %s", funcion.__name__, e)
            raise ToolError(str(e)) from e
    return envoltura


# ---------------------------------------------------------------------------
# TOOLS (el docstring ES la description; los tipos SON el inputSchema)
# ---------------------------------------------------------------------------
# Son "async def" a propósito: el SDK ejecuta las tools síncronas en hilos de
# trabajo, y la conexión SQLite de tienda/db.py solo puede usarse en el hilo que
# la creó. Las async corren en el hilo del bucle de eventos (el mismo de
# db.conectar()). Las consultas son locales y rápidas, así que no bloquean.

@mcp.tool()
@errores_como_tool_error
async def buscar_productos(query: Annotated[str, Field(min_length=1)],
                           precio_max: Annotated[float | None, Field(gt=0)] = None) -> list[dict]:
    """Busca productos del catálogo por texto y, opcionalmente, por precio máximo.
    Úsala cuando el usuario pida un producto o su precio. NO la uses para ver lo
    que hay en el carrito: para eso usa ver_carrito."""
    productos = db.buscar_productos(query, precio_max)
    if not productos:
        # Lista vacía = el modelo no sabe qué hacer. Mejor un error útil con siguiente paso.
        raise ToolError(f'No hay productos para "{query}"; prueba otro término.')
    return productos


@mcp.tool()
@errores_como_tool_error
async def ver_producto(sku: str) -> dict:
    """Muestra la ficha de un producto (sku, nombre, precio y stock) a partir de su
    SKU. Úsala cuando ya conoces el SKU y necesitas confirmar el precio o el stock.
    NO la uses para buscar por nombre: para eso usa buscar_productos."""
    return db.ver_producto(sku)


@mcp.tool()
@errores_como_tool_error
async def ver_carrito(carrito_id: str) -> dict:
    """Muestra los productos, precios, cantidades y total del carrito del usuario.
    NO la uses para consultar productos o precios del catálogo: para eso usa
    buscar_productos."""
    return db.ver_carrito(carrito_id)


@mcp.tool()
@errores_como_tool_error
async def anadir_al_carrito(carrito_id: str, sku: str,
                      cantidad: Annotated[int, Field(ge=1, le=10)]) -> dict:
    """Añade un producto al carrito del usuario indicando su SKU y la cantidad (de 1
    a 10). Úsala solo cuando el usuario haya dicho qué producto quiere y cuántas
    unidades. NO la uses para consultar precios ni stock: para eso usa
    buscar_productos."""
    return db.anadir_al_carrito(carrito_id, sku, cantidad)


@mcp.tool()
@errores_como_tool_error
async def quitar_del_carrito(carrito_id: str, sku: str,
                       cantidad_final: Annotated[int, Field(ge=0, le=10)]) -> dict:
    """Cambia la cantidad de un producto que ya está en el carrito a cantidad_final
    (0 = eliminarlo del carrito). La cantidad se fija, no se resta: repetir la
    llamada da el mismo resultado. Úsala cuando el usuario quiera reducir la
    cantidad o eliminar un producto del carrito. NO la uses para buscar productos
    (usa buscar_productos) ni para ver qué hay en el carrito (usa ver_carrito)."""
    return db.quitar_del_carrito(carrito_id, sku, cantidad_final)


# ---------------------------------------------------------------------------
# CHECKOUT: la idempotency_key la calcula el SERVIDOR (no es un parámetro)
# ---------------------------------------------------------------------------

def clave_idempotencia(carrito):
    """Clave determinista a partir del carrito_id y su contenido.

    Mismo carrito -> misma clave -> un solo checkout aunque se repita la llamada.
    Si el carrito cambia -> clave nueva. NUNCA uuid ni la hora: cada reintento
    crearía otro pedido.
    """
    lineas = sorted(carrito["lineas"], key=lambda l: l["sku"])
    texto = carrito["carrito_id"] + "".join(f"|{l['sku']}:{l['cantidad']}" for l in lineas)
    return "ck-" + hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16]


@mcp.tool()
@errores_como_tool_error
async def crear_checkout(carrito_id: str) -> dict:
    """Prepara el pedido con el contenido del carrito y devuelve el checkout_id y el
    total. NO cobra. Úsala solo cuando el usuario haya terminado de añadir
    productos. Después, detente y pide confirmación al usuario."""
    clave = clave_idempotencia(db.ver_carrito(carrito_id))
    return db.crear_checkout(carrito_id, clave)


# ---------------------------------------------------------------------------
# RESOURCE Y PROMPT
# ---------------------------------------------------------------------------

@mcp.resource("tienda://politicas/envios", mime_type="text/plain")
def politica_envios() -> str:
    """Política de envíos de TiendaBIZ (solo lectura)."""
    return ("Envío gratis en pedidos desde 30 €. Por debajo, 4,95 €. Entrega en 48–72 h "
            "laborables en península. Baleares, Canarias, Ceuta y Melilla: consultar.")


@mcp.prompt()
def compra_guiada(presupuesto: float) -> str:
    """Guía una compra dentro de un presupuesto máximo en €."""
    return (f"Quiero comprar algo con un presupuesto máximo de {presupuesto} €. Busca primero "
            "con buscar_productos y propónme como mucho 3 opciones dentro del presupuesto. "
            "Cuando elija, añádelo al carrito y crea el checkout. No cobres nunca: al crear "
            "el checkout, detente y pídeme confirmación.")


# ---------------------------------------------------------------------------
# TRANSPORTE
# ---------------------------------------------------------------------------

def main():
    """Punto de entrada del comando tiendabiz-mcp (y de python -m modulo3_mcp.server).

    Sin argumentos: stdio. Con --http: Streamable HTTP en 0.0.0.0 y en el puerto de
    la variable PORT (8000 si no existe). En un contenedor, "localhost" es el propio
    contenedor y no se vería desde fuera; el PaaS (Render) decide el puerto con PORT.
    """
    if "--http" in sys.argv:
        host = "0.0.0.0"
        port = int(os.getenv("PORT", "8000"))
        log.info("TiendaBIZ MCP en http://%s:%d/mcp (Streamable HTTP, stateless)", host, port)
        mcp.run("streamable-http", host=host, port=port,
                streamable_http_path="/mcp", stateless_http=True)
    else:
        log.info("TiendaBIZ MCP por stdio")
        mcp.run()  # stdio por defecto


if __name__ == "__main__":
    main()

# Probar con el MCP Inspector:
#   npx @modelcontextprotocol/inspector "$(pwd)/.venv/bin/python" -m modulo3_mcp.server
