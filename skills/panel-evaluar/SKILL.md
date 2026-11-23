---
name: panel-evaluar
description: >-
  Evalúa una oferta o una idea de negocio de principio a fin antes de gastar
  dinero: saca objeciones reales de reseñas, la pone delante de un panel de
  compradores simulados, comprueba el precio, hace los números de un servicio
  recurrente y termina con un veredicto calculado y el test con gente real que
  hay que hacer. Es la puerta de entrada: llama a las demás skills del pack en
  orden. Úsala cuando el usuario diga «evalúa mi oferta», «¿esto se vendería?»,
  «¿voy por buen camino?», «simula clientes», «pásale el panel» o «¿es viable?».
argument-hint: "<la oferta, o en blanco para sacarla de la conversación> [--rapido]"
---

# panel-evaluar

Una oferta entra, sale un veredicto y un test barato para confirmarlo. Tú diriges;
las otras seis skills hacen cada parte y se leen entre ellas en la carpeta `panel/`
del proyecto.

Lo que escribió el usuario después de `/panel-evaluar`: `$ARGUMENTS`

## Antes de empezar: la oferta

Escribe `panel/oferta.md` con lo que te haya contado:

```markdown
# <nombre del negocio o de la oferta>

- Qué es: una frase.
- Para quién: el cliente, lo más concreto posible.
- Qué vende y a cuánto: el producto y su precio (y si es al mes o de una vez).
- Dónde y cómo: ciudad u online, cómo le llega al cliente, cómo se entrega.
- Dinero y límites: presupuesto, horas disponibles, lo que ya está decidido.
```

Si falta el cliente, el producto o el precio, pregúntalo (como mucho tres preguntas
en un mensaje). No inventes un presupuesto, un tamaño de mercado ni un competidor.

## El recorrido

```
objeciones -> compradores -> precio -> cfo -> veredicto          (y calibrar, cuando haya un dato real)
```

1. **`/panel-objeciones`**: qué dice la gente de verdad sobre lo que ya existe. Sin
   esto el panel solo repite lo que el usuario ya cree.
2. **`/panel-compradores`**: el panel. Con `--rapido`, 20 compradores; sin él, avisa
   de que son 100 subagentes y ofrece empezar por 20.
3. **`/panel-precio`**: el rango de precio que sale de las respuestas.
4. **`/panel-cfo`**: los números. Aquí hacen falta datos que solo tiene el usuario
   (costes, horas, cuánto le cuesta conseguir un cliente): pídeselos juntos, una vez.
5. **`/panel-veredicto`**: el veredicto y el test real.

Entre paso y paso, dile al usuario en una línea qué ha salido y sigue. Párate solo
si un paso necesita un dato suyo o si un resultado cambia el plan (por ejemplo: el
panel dice que nadie compra; entonces propón rehacer la oferta antes de hacer
números).

## Si el panel sale mal

No sigas adelante como si nada. Con las objeciones más repetidas, reescribe el
pitch (guarda el anterior como `panel/pitch-v1.md`), abre otra ronda con
`/panel-compradores` y enseña el antes y el después con `panel.py comparar`. Si la
compra no se mueve, dilo: el problema puede ser el mercado o el precio, no la
redacción.

## Reglas

- Nunca escribas «rentable», «validado» ni «funciona» por tu cuenta. El veredicto
  lo calcula `veredicto.py` y como mucho dice «Listo para un test real».
- Di una vez, claro: son compradores simulados y números proyectados. Los
  confirman clientes reales y presupuestos reales.
- Las citas del panel son investigación. Nunca se usan como testimonios.
- No es asesoramiento financiero, legal ni fiscal.

## Salida

Todo en `panel/`. Al terminar: el veredicto en una línea, las tres cosas que más
pesan y lo único que hay que hacer esta semana.
