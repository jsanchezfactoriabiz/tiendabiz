FROM python:3.12-slim

LABEL io.modelcontextprotocol.server.name="io.github.jsanchezfactoriabiz/tiendabiz"

WORKDIR /app

# Instala el propio paquete (tienda + modulo3_mcp y sus dependencias)
COPY pyproject.toml README.md ./
COPY tienda ./tienda
COPY modulo3_mcp ./modulo3_mcp
RUN pip install --no-cache-dir .

# Sin ninguna .db en la imagen: conectar() crea las tablas y siembra el catálogo
# en /data al arrancar. Usuario sin privilegios, dueño solo de /data.
ENV TIENDA_DB=/data/tienda.db
RUN useradd --create-home --uid 1000 tienda \
    && mkdir -p /data \
    && chown tienda:tienda /data
USER tienda

EXPOSE 8000

CMD ["tiendabiz-mcp", "--http"]
