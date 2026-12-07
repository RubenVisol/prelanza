---
name: panel-producto
description: >-
  Prueba un producto (no una campaña) con las personas simuladas: si lo probarían gratis,
  si pagarían, qué módulos contratarían, qué les sobra, qué les frena y a qué precio se cae
  la gente, con varias versiones de precio y varios públicos. Úsala cuando el usuario quiera
  evaluar el producto, el precio, los módulos o a qué público vender, o diga «analiza el
  producto», «¿a cuánto lo vendo?» o «¿para quién es mejor?».
---

# panel-producto

```bash
python3 "${CLAUDE_SKILL_DIR}/producto.py" probar --fichas panel/rondas/R01/fichas.json --producto panel/producto.json --salida panel/producto
python3 "${CLAUDE_SKILL_DIR}/producto.py" resumen --salida panel/producto --producto panel/producto.json
```

`producto.json` describe el producto **solo con lo que diga el cliente** (no se inventan
funciones), los precios por tamaño de cliente (`niveles`), qué segmento va a qué nivel
(`segmento_a_nivel`) y las versiones de precio (`variantes`, por ejemplo la mitad, el previsto
y un 50 % más). Si el cliente no tiene precio, los puntos de prueba se marcan como hipótesis.

Cada persona ve cada versión de precio en una llamada aparte. Que la intención de pago baje
al subir el precio (`baja_con_el_precio`) es la comprobación de que la prueba distingue algo.
Cuidado: lo máximo que dicen que pagarían se deja llevar por el precio que acaban de ver;
compara sobre todo cuántos pagarían a cada precio.

Para comparar públicos, crea otro grupo de fichas (`panel.py` con otro `cliente.json`) y pásale
la versión del producto que corresponda. Los resultados entran en el informe con
`panel/parte2.json` (grupos, hallazgos, recomendaciones y cautelas) como «Parte 2 · El producto».
En CRMe, 600 entrevistas (2 públicos × 100 personas × 3 precios) costaron 5,6 $.
