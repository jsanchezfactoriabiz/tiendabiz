Objetivo: convertir las tools de TiendaBIZ en un servidor MCP con el SDK oficial
de MCP para Python 2.x, que se pueda probar con el MCP Inspector.
No cambiar nada de lo que ya funciona: tienda/db.py no se toca y
pytest tests/test_tools.py debe seguir con 8 passed.

Instalación (en el .venv del proyecto):
  pip install "mcp[cli]>=2,<3"
  y añadir esa línea a requirements.txt

Archivos nuevos:
- modulo3_mcp/__init__.py   (vacío)
- modulo3_mcp/server.py

PARTE A · Servidor
- from mcp.server import MCPServer      (SDK 2.x; NO usar FastMCP ni mcp.server.fastmcp)
- mcp = MCPServer("tiendabiz",
    instructions="Tienda online TiendaBIZ. Precios en EUR con IVA. Nunca cobres: "
                 "tras crear_checkout, detente y pide confirmación al usuario.")
  Si el constructor admite version, poner version="0.1.0" (comprobarlo en el SDK instalado).
- Inicializar la BD igual que en modulo2_tools/agente_tools.py.
- Stateless (spec MCP 2026-07-28): nada de initialize, sesiones ni Mcp-Session-Id;
  ningún estado en variables globales del servidor. El estado vive en la BD y
  el carrito_id viaja como argumento en cada llamada.
- Los logs van a stderr. NUNCA print() a stdout: en stdio, stdout es el canal
  del protocolo JSON-RPC y un print lo rompe.

PARTE B · Tools (H1: el docstring de cada función ES la description de tools/list,
y los tipos de los parámetros SON el inputSchema; no escribir esquemas a mano)
Cada tool es una función decorada con @mcp.tool() que llama a la función de db.py.
Docstrings exactos:
- buscar_productos(query: str, precio_max: float | None = None)
    "Busca productos del catálogo por texto y, opcionalmente, por precio máximo.
    Úsala cuando el usuario pida un producto o su precio. NO la uses para ver lo
    que hay en el carrito: para eso usa ver_carrito."
- ver_producto(sku: str)
    "Muestra la ficha de un producto (sku, nombre, precio y stock) a partir de su
    SKU. Úsala cuando ya conoces el SKU y necesitas confirmar el precio o el stock.
    NO la uses para buscar por nombre: para eso usa buscar_productos."
- ver_carrito(carrito_id: str)
    "Muestra los productos, precios, cantidades y total del carrito del usuario.
    NO la uses para consultar productos o precios del catálogo: para eso usa
    buscar_productos."
- anadir_al_carrito(carrito_id: str, sku: str, cantidad: int)  -> cantidad de 1 a 10
    (usar Annotated[int, Field(ge=1, le=10)] para que el límite salga en el inputSchema)
    "Añade un producto al carrito del usuario indicando su SKU y la cantidad (de 1
    a 10). Úsala solo cuando el usuario haya dicho qué producto quiere y cuántas
    unidades. NO la uses para consultar precios ni stock: para eso usa
    buscar_productos."
- quitar_del_carrito(carrito_id: str, sku: str, cantidad_final: int) -> de 0 a 10
    (Annotated[int, Field(ge=0, le=10)])
    "Cambia la cantidad de un producto que ya está en el carrito a cantidad_final
    (0 = eliminarlo del carrito). La cantidad se fija, no se resta: repetir la
    llamada da el mismo resultado. Úsala cuando el usuario quiera reducir la
    cantidad o eliminar un producto del carrito. NO la uses para buscar productos
    (usa buscar_productos) ni para ver qué hay en el carrito (usa ver_carrito)."
- crear_checkout(carrito_id: str)        <- SOLO carrito_id (ver H2)
    "Prepara el pedido con el contenido del carrito y devuelve el checkout_id y el
    total. NO cobra. Úsala solo cuando el usuario haya terminado de añadir
    productos. Después, detente y pide confirmación al usuario."

PARTE C · idempotency_key (H2: la calcula el SERVIDOR, no es un parámetro)
- crear_checkout NO tiene parámetro idempotency_key: no aparece en el inputSchema
  y el modelo no la ve.
- Dentro de la tool: leer el carrito con db.ver_carrito(carrito_id) y calcular
    clave = "ck-" + primeros 16 caracteres hex de sha256(carrito_id + líneas
            ordenadas por sku con su cantidad)
  y llamar a db.crear_checkout(carrito_id, clave).
- Resultado: mismo carrito -> misma clave -> un solo checkout aunque se repita la
  llamada; si el carrito cambia -> clave nueva.
- NUNCA usar uuid ni la hora para la clave (cada reintento crearía otro pedido).

PARTE D · Errores (H3)
- Toda ErrorTienda que lance db.py se captura y se relanza como
    from mcp.server.mcpserver.exceptions import ToolError
    raise ToolError(<mismo mensaje>)
  para que el cliente reciba result con isError: true y el texto útil.
  Hacerlo con un único decorador o helper, no repitiendo try/except en cada tool.
- No devolver códigos HTTP de error por fallos de negocio.

PARTE E · Resource y prompt (H4)
- Resource "tienda://politicas/envios" (solo lectura, texto, datos ficticios):
    "Envío gratis en pedidos desde 30 €. Por debajo, 4,95 €. Entrega en 48–72 h
    laborables en península. Baleares, Canarias, Ceuta y Melilla: consultar."
- Prompt "compra_guiada" con un argumento presupuesto: float. Devuelve el texto:
    "Quiero comprar algo con un presupuesto máximo de {presupuesto} €. Busca primero
    con buscar_productos y propónme como mucho 3 opciones dentro del presupuesto.
    Cuando elija, añádelo al carrito y crea el checkout. No cobres nunca: al crear
    el checkout, detente y pídeme confirmación."

PARTE F · Transporte
- python -m modulo3_mcp.server          -> stdio (por defecto)
- python -m modulo3_mcp.server --http   -> Streamable HTTP en http://localhost:8000/mcp
  (usar la forma documentada del SDK 2.x para elegir el transporte; HTTP+SSE no)
- Al final del archivo, en un comentario, el comando del Inspector:
    npx @modelcontextprotocol/inspector python -m modulo3_mcp.server