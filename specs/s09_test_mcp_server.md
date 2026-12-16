Objetivo: tests automáticos del servidor MCP de TiendaBIZ vistos desde un CLIENTE MCP
(lo mismo que se ve en el Inspector, pero comprobado solo).
Archivo nuevo: tests/test_mcp_server.py
No tocar tienda/db.py. pytest tests/test_tools.py debe seguir con 8 passed.

CONEXIÓN (H1): cliente MCP en memoria conectado al objeto mcp de modulo3_mcp/server.py
(usar la forma documentada del SDK 2.x instalado; comprobarla en el código del SDK,
no inventarla). Sin subprocesos ni red.

BASE DE DATOS (H3): una BD SQLite temporal nueva para cada test (tmp_path de pytest),
que se borra al terminar. Nunca la tienda.db real.
Ojo: server.py llama a db.conectar() al importarse. Resolverlo en una fixture
(p. ej. TIENDA_DB apuntando a la BD temporal antes de importar, o reconectar db a la
BD temporal) sin cambiar db.py. Si hace falta, cargar los mismos datos de ejemplo
que usa tests/test_tools.py.

Tests:
1. tools/list devuelve exactamente 6 tools: buscar_productos, ver_producto, ver_carrito,
   anadir_al_carrito, quitar_del_carrito, crear_checkout. Todas con description no vacía.
2. inputSchema de crear_checkout: solo la propiedad carrito_id. NO existe idempotency_key.
3. inputSchema de anadir_al_carrito: cantidad con minimum 1 y maximum 10.
4. Añadir TAZA-01 x2 y llamar dos veces a crear_checkout -> mismo checkout_id.
5. (H2) ver_producto("NOEXISTE") -> la llamada DEVUELVE un resultado (no lanza excepción)
   con isError true y un texto que contiene "NOEXISTE".
6. resources/read de tienda://politicas/envios contiene "30 €".
7. prompts/get de compra_guiada con presupuesto 20 -> el texto contiene "20".
8. buscar_productos("zzzz") -> isError true con un mensaje que sugiere otro término.

Arreglos en modulo3_mcp/server.py (code review S9):
- query: Annotated[str, Field(min_length=1)]
  precio_max: Annotated[float | None, Field(gt=0)] = None
- buscar_productos sin resultados -> ToolError('No hay productos para "<query>"; prueba otro término.')
- Comentario final del Inspector con la ruta del venv:
    npx @modelcontextprotocol/inspector "$(pwd)/.venv/bin/python" -m modulo3_mcp.server
- Transporte --http: comprobar en el SDK instalado si mcp.run() admite stateless_http
  y streamable_http_path. Si no, usar la forma documentada del SDK 2.x. Al acabar,
  decirme si `python -m modulo3_mcp.server --http` arranca sin errores.

Al terminar, ejecutar: pytest tests/ -v  -> esperado 16 passed (8 + 8).