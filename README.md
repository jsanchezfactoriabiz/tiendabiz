<!-- mcp-name: io.github.jsanchezfactoriabiz/tiendabiz -->

# TiendaBIZ MCP

Servidor [MCP](https://modelcontextprotocol.io) de **TiendaBIZ**, una tienda online de prueba. Permite a un asistente de IA (Claude Desktop, el MCP Inspector o cualquier cliente MCP) buscar productos, llenar un carrito y preparar un pedido.

> **Aviso:** es una tienda de prueba con datos ficticios. **No cobra nunca**: `crear_checkout` solo prepara el pedido y devuelve el total.

## Tools

- `buscar_productos`: busca en el catálogo por texto y, opcionalmente, por precio máximo.
- `ver_producto`: muestra la ficha de un producto (nombre, precio y stock) a partir de su SKU.
- `ver_carrito`: muestra los productos, cantidades y total del carrito.
- `anadir_al_carrito`: añade de 1 a 10 unidades de un producto al carrito.
- `quitar_del_carrito`: fija la cantidad de un producto del carrito (0 lo elimina).
- `crear_checkout`: prepara el pedido con el contenido del carrito y devuelve el total, sin cobrar.

Además ofrece el resource `tienda://politicas/envios` y el prompt `compra_guiada`.

## Arrancarlo

Con [uv](https://docs.astral.sh/uv/) no hace falta instalar nada:

```bash
uvx tiendabiz-mcp           # stdio (para Claude Desktop y otros clientes locales)
uvx tiendabiz-mcp --http    # Streamable HTTP en http://0.0.0.0:8000/mcp
```

En modo `--http`, el puerto se toma de la variable `PORT` (8000 si no existe).

## Configuración

| Variable | Qué es | Por defecto |
| --- | --- | --- |
| `TIENDA_DB` | Ruta **absoluta** del fichero SQLite de la tienda. Si no existe, se crea con el catálogo de ejemplo. | `tienda.db` en la carpeta desde la que se arranca |
| `PORT` | Puerto del modo `--http`. | `8000` |

Usa siempre una ruta absoluta en `TIENDA_DB`: Claude Desktop y `uvx` arrancan el servidor desde una carpeta que no controlas, y una ruta relativa crearía la base de datos en un sitio inesperado.

Las variables que pasa el host (Claude Desktop, Docker, Render) mandan sobre las de un `.env`; el `.env` solo rellena las que falten.

### Claude Desktop

En `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "tiendabiz": {
      "command": "/opt/homebrew/bin/uvx",
      "args": ["tiendabiz-mcp"],
      "env": {
        "TIENDA_DB": "/Users/tu_usuario/tiendabiz/tienda.db"
      }
    }
  }
}
```

Claude Desktop no lee el PATH de tu terminal: pon la ruta absoluta de uvx (la que devuelve which uvx).

## Docker

```bash
docker build -t tiendabiz-mcp .
docker run -p 8000:8000 tiendabiz-mcp
```

El servidor queda en `http://localhost:8000/mcp`. La imagen no lleva ninguna base de datos: al arrancar, se crea en `/data/tienda.db` con el catálogo de ejemplo.

En el servidor remoto gratuito, carritos y pedidos se pierden al reiniciar (datos ficticios).
