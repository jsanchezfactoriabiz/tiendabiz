Spec S6 · Tool quitar_del_carrito + tests (para Claude en VS Code)

Especificación entregada el lun 30 nov 2026 (S6, adelantada). Huecos rellenados con las respuestas del alumno (A/B): descripción (H1 → B), esquema (H2 → A), error útil (H3 → C), diseño idempotente (H4 → B «fijar la cantidad», tras corrección: había elegido una idempotency_key inventada por Gemini). Guárdala en specs/s06_quitar_del_carrito.md de tu repositorio y pídele a Claude en VS Code que la lea.

Objetivo: añadir a TiendaBIZ la tool quitar_del_carrito, idempotente por diseño
(FIJA la cantidad final de un producto, no resta), con 3 tests nuevos.
No cambiar nada más de lo que ya funciona: los 5 tests actuales deben seguir en verde.

Archivos que se modifican:
- tienda/db.py                  -> nueva función quitar_del_carrito
- modulo2_tools/agente_tools.py -> declarar la tool y añadirla al diccionario de tools
- tests/test_tools.py           -> 3 tests nuevos (6, 7 y 8)

PARTE A · tienda/db.py
- quitar_del_carrito(carrito_id, sku, cantidad_final):
  - cantidad_final entero entre 0 y 10; si no, ErrorTienda.
  - Si el sku no está en ese carrito -> ErrorTienda con el texto exacto:
    "{sku} no está en el carrito {carrito_id}. Usa ver_carrito para ver qué productos contiene."
  - Si cantidad_final es MAYOR que la cantidad actual -> ErrorTienda:
    "{sku} tiene {actual} unidades en el carrito y esta tool solo reduce. Para añadir
    unidades usa anadir_al_carrito."
  - Si cantidad_final == 0 -> borrar la línea del carrito.
  - Si no -> cantidad = cantidad_final (ASIGNAR, nunca restar). Así, repetir la misma
    llamada deja el mismo resultado (idempotente sin idempotency_key).
  - Devuelve ver_carrito(carrito_id).

PARTE B · modulo2_tools/agente_tools.py
- Declarar la tool (type "function") con esta descripción exacta:
    "Cambia la cantidad de un producto que ya está en el carrito a cantidad_final
    (0 = eliminarlo del carrito). La cantidad se fija, no se resta: repetir la llamada
    da el mismo resultado. Úsala cuando el usuario quiera reducir la cantidad o
    eliminar un producto del carrito. NO la uses para buscar productos (usa
    buscar_productos) ni para ver qué hay en el carrito (usa ver_carrito)."
- Esquema: carrito_id string, sku string, cantidad_final integer minimum 0 maximum 10;
  los tres en required.
- Añadirla al diccionario nombre -> función. Los errores ErrorTienda se devuelven igual
  que en las demás tools (function_result con is_error: true).
- En la traza, la vuelta 1 dirá ahora "…6 tools…".

PARTE C · tests/test_tools.py (no llaman a Gemini)
  6. Carrito con 5 x TAZA-01 -> quitar_del_carrito(..., "TAZA-01", 3) DOS veces
     -> quedan 3 unidades y total_eur == 28.5.   # regla 6: idempotencia
  7. quitar_del_carrito con un sku que no está en el carrito -> ErrorTienda y el
     mensaje contiene el sku Y "ver_carrito".     # regla 4: error útil (dato + qué hacer)
  8. Carrito con 2 x TAZA-01 -> quitar_del_carrito(..., "TAZA-01", 0) -> la línea
     desaparece (lineas == [] y total_eur == 0).  # escritura reversible
- Cada test con un comentario de una línea: qué regla de las 7 comprueba.
Decisiones del alumno (30 nov)
H1 · Descripción: qué hace · cuándo · cuándo NO + alternativa. Descartó «Quita productos» (vacía) y «quita otro parecido» (invita a inventar).
H2 · Esquema: tipos, minimum y los tres campos en required. Al pasar al diseño «fijar», cantidad → cantidad_final con mínimo 0.
H3 · Error: qué falló + dato (sku y carrito) + qué hacer (ver_carrito).
H4 · Idempotencia: ❌ eligió primero una idempotency_key inventada por Gemini (el mismo error de la P6 del quiz). Corregido: fijar la cantidad final es idempotente por diseño, sin clave. Comprobación con 5 tazas y dos llamadas cantidad_final=3 → 3 ✅.
Decisión del profesor: la tool solo reduce; para subir se usa anadir_al_carrito (separar las responsabilidades, regla 3).
Entregable
Esta spec en specs/s06_quitar_del_carrito.md del repositorio.
pytest tests/test_tools.py -v → 8 passed.
Saber explicar qué comprueba el test 6 y por qué llama dos veces.