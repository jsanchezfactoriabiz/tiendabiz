Crea modulo1_agente/agente_basico.py: un agente mínimo en Python, sin frameworks.

Requisitos:
- SDK google-genai, Interactions API (client.interactions.create), modo sin estado (store=False).
- Modelo leído de .env (MODEL, por defecto gemini-3.8-flash); clave GEMINI_API_KEY con load_dotenv(override=True).
- Una tool "buscar_producto(nombre)" con enum ["camiseta","taza"] sobre un catálogo en memoria:
  camiseta 19.90 €, taza 9.50 €. Declaración con type "function", name, description y parameters (JSON Schema).
- Bucle con max_pasos=8: llamar al modelo → guardar en el historial todos los steps del modelo tal cual
  (model_dump, incluidos los thought) → si no hay steps function_call, devolver output_text →
  si los hay, ejecutar cada uno y añadir un step function_result con name, call_id = id del function_call
  y result = [{"type":"text","text": json.dumps(resultado)}].
- Traza: en cada vuelta imprime (1) el JSON que se envía al modelo, (2) los steps recibidos,
  (3) cada función ejecutada con sus argumentos y su resultado.
- Si llega un error 429, esperar 30 s y reintentar una vez.
- Objetivo de prueba: "¿Cuánto cuestan 2 camisetas y 3 tazas?"
Comenta cada bloque explicando qué paso del bucle ReAct es (pensar / actuar / observar).
importante los bloques deben de estar vien definidos con el concepto de arquitectura y en funciones aparte


Gestión de errores:
1. Si una tool falla (producto inexistente u otro error), no romper el programa:
   devolver en el function_result un JSON {"error": "..."} con un mensaje claro
   que el modelo pueda entender, por ejemplo los productos válidos.
2. Al arrancar, antes del bucle, comprobar que existe GEMINI_API_KEY.
   Si falta, mostrar "Falta GEMINI_API_KEY en el .env" y salir.
3. Para los errores de la API, capturar solo google.genai.errors.APIError
   (no except Exception), mostrando el código y el mensaje.
   Los demás errores no se capturan, para ver dónde está el fallo.
4. Si output_text llega vacío (None), no imprimir "None":
   mostrar "El modelo no devolvió respuesta de texto".
5. Si se llega a max_pasos sin respuesta final, mostrar:
   "Se alcanzó el límite de 8 vueltas (max_pasos) sin respuesta final del modelo".

   ## 7 reglas de las tools (S4 · 27 nov)

1. La descripción es el prompt
   Ejemplo: ver_carrito
   "Muestra los productos que hay en el carrito del usuario, con cantidades y precios.
    NO la uses para consultar precios del catálogo: para eso usa buscar_productos."

2. Esquema estricto
   Ejemplo: anadir_al_carrito
   "cantidad": { "type": "integer", "minimum": 1, "maximum": 10 }
   → Gemini no puede mandar "dos", 0, -3 ni 500.

3. Pocas tools y bien separadas
   Ejemplo: en vez de buscar_producto, buscar_articulo y encontrar_producto
   → una sola buscar_productos(query, precio_max?).
   Si hay varias que hacen lo mismo, Gemini no sabe cuál elegir:
   elige una al azar o pide las tres (más llamadas, más tokens).

4. Errores útiles
   Ejemplo: buscar_productos("gorra")
   → {"error": "El producto 'gorra' no existe. Productos válidos: camiseta, taza"}
   Gemini lee el error y puede corregirse solo. Un "Error 500" no le dice nada.

5. Separar lectura y escritura
   Ejemplo: en vez de buscar_y_comprar(query)
   → buscar_productos (lectura) + anadir_al_carrito / crear_checkout (escritura).
   Si van juntas, preguntar un precio puede acabar en una compra,
   y no hay un punto donde parar a pedir confirmación.

6. Idempotencia en las de escritura
   Ejemplo: crear_checkout(carrito_id, idempotency_key)
   Sin clave: un timeout + reintento = 2 pedidos (el servidor no sabe que es un reintento).
   Con la misma clave: el servidor devuelve el mismo pedido.

7. Salidas compactas
   Ejemplo: ver_producto("TAZA-01")
   → {"sku": "TAZA-01", "nombre": "Taza", "precio": 9.50, "stock": 12}
   Todo se reenvía en cada vuelta: más tokens (coste) y se llena la ventana de contexto.