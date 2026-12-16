S14 · Publicar TiendaBIZ: paquete PyPI + Docker + remoto

Spec para Claude en VS Code · mié 16 dic 2026 · huecos rellenados por el alumno (H1 ✅ · H2 ✅ · H3 ✅ · H4 ❌ → bis ✅)

Contexto

Proyecto en ~/Sites/tiendabiz. Servidor MCP en modulo3_mcp/server.py (MCPServer, SDK de MCP para Python 2.x, from mcp.server import MCPServer), lógica de negocio en tienda/db.py. Hay 16 tests en tests/ que deben seguir en verde.

NO cambiar ninguna tool, docstring, esquema ni regla de negocio (límite por pedido, stock, idempotencia). Solo empaquetado, arranque y despliegue. Enséñame el diff de cada fichero antes de darlo por terminado.

1. Arranque en modo HTTP (Docker / Render)
H1: en modo --http, escuchar en host 0.0.0.0 y en el puerto de la variable de entorno PORT (8000 si no existe). Ruta /mcp, stateless_http=True como ahora. En modo stdio no cambia nada.
El log de arranque (a stderr, nunca print) debe decir host y puerto reales.
2. Paquete PyPI tiendabiz-mcp 0.1.0
pyproject.toml construible con uv build. Nombre tiendabiz-mcp, versión 0.1.0, requires-python = ">=3.12", licencia MIT, README como descripción larga.
Paquetes incluidos: solo tienda y modulo3_mcp (nada de modulo1_agente, modulo2_tools, modulo4_cliente, tests, apuntes, specs, ficheros sueltos de la raíz).
Dependencias explícitas: mcp>=2,<3, python-dotenv, pydantic.
H2: comando tiendabiz-mcp en [project.scripts] → modulo3_mcp.server:main. Mover el bloque de arranque actual a una función main(). Sin argumentos: stdio. Con --http: modo HTTP (H1). python -m modulo3_mcp.server debe seguir funcionando igual.
H3: en tienda/db.py, load_dotenv() sin override (o override=False): mandan las variables que pasa el host (Claude Desktop, Docker, Render); el .env solo rellena las que falten.
README.md en la raíz con:
la línea <!-- mcp-name: io.github.jsanchezfactoriabiz/tiendabiz --> (verificación de propiedad del MCP Registry),
qué es, las 6 tools en una línea cada una, cómo arrancarlo (uvx tiendabiz-mcp, --http),
variable TIENDA_DB (ruta ABSOLUTA del fichero SQLite) y ejemplo de config de Claude Desktop,
aviso: tienda de prueba con datos ficticios; no cobra nunca.
3. Dockerfile + .dockerignore
Base python:3.12-slim. Instalar el propio paquete (pip install --no-cache-dir .).
ENV TIENDA_DB=/data/tienda.db y crear /data.
LABEL io.modelcontextprotocol.server.name="io.github.jsanchezfactoriabiz/tiendabiz".
EXPOSE 8000. Arranca con tiendabiz-mcp --http.
Usuario no root.
.dockerignore: .venv, .env, *.db, __pycache__, .git, .github, tests, apuntes, specs, traza.txt, note.md, NOTES.md, prueba_key.py.
H4: no meter ninguna .db en la imagen. conectar() ya crea las tablas y siembra el catálogo al arrancar. Añadir al README: «En el servidor remoto gratuito, carritos y pedidos se pierden al reiniciar (datos ficticios)».
4. Comprobación (la ejecuto yo)
pytest tests/ -q → 16 passed
uv build → dist/tiendabiz_mcp-0.1.0-py3-none-any.whl y .tar.gz; el .whl no contiene .env, .db ni tests
docker build + docker run -p 8000:8000 → http://localhost:8000/mcp responde y el Inspector lista 6 tools
Por qué (decisiones del alumno)
Hueco	Decisión	Por qué
H1	0.0.0.0 + PORT	En un contenedor, localhost es el propio contenedor; el PaaS decide el puerto (app.listen(process.env.PORT || 8000, "0.0.0.0"))
H2	Comando tiendabiz-mcp	Como "bin" en package.json: uvx tiendabiz-mcp = npx mi-cli
H3	.env sin override	La TIENDA_DB de la ficha del Registry / config del host debe mandar (como dotenv en Node)
H4	La siembra conectar()	La imagen es una foto fija: una BD dentro se reinicia igual y filtra datos de prueba del Mac