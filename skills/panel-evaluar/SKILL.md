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

## Cliente nuevo: arranca desde una plantilla

Si es un cliente nuevo, empieza aquí. Hay cuatro tipos (`python3 "${CLAUDE_SKILL_DIR}/nuevo.py" tipos`):
lista de espera de software, curso o infoproducto, negocio local y servicio B2B.

```bash
python3 "${CLAUDE_SKILL_DIR}/nuevo.py" crear --tipo infoproducto-curso --dir panel
# rellenar cada «RELLENAR» con lo que diga el cliente (plantillas/formulario.md es lo que se le pide)
python3 "${CLAUDE_SKILL_DIR}/nuevo.py" comprobar --dir panel
```

`comprobar` no deja empezar con huecos y **avisa si el público de la campaña no es el de quien
de verdad usa o compraría el producto**. Ese aviso se habla con el cliente antes de gastar nada:
el panel simula al público que le das, así que si el público está mal, todo el informe responde
a la pregunta equivocada (pasó en el piloto de CRMe). Si hay dos públicos posibles, se pasa la
oferta por los dos paneles y se comparan.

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

## Primero: ¿en qué fase está?

- **Vende algo hoy, con precio**: el recorrido de siempre.
- **No vende nada hoy** (lista de espera, preventa sin precio, «reserva una
  llamada», captación de leads para un equipo comercial): el panel de compra dará
  cero porque no hay nada que pagar. Pásalo igualmente, por las objeciones y el
  rango de precio, y añade **`/panel-embudo`**, que es lo que mide de verdad esa
  campaña. Sáltate `/panel-cfo` si todavía no hay precio ni costes.

## El recorrido

```
objeciones -> compradores -> precio -> cfo -> veredicto          (y calibrar, cuando haya un dato real)
                    \-> embudo (si no se vende nada hoy) ------> informe (dashboard y PDF)
```

1. **`/panel-objeciones`**: qué dice la gente de verdad sobre lo que ya existe. Sin
   esto el panel solo repite lo que el usuario ya cree.
2. **`/panel-compradores`**: el panel. Con `--rapido`, 20 compradores; sin él, avisa
   de que son 100 subagentes y ofrece empezar por 20.
3. **`/panel-precio`**: el rango de precio que sale de las respuestas.
4. **`/panel-cfo`**: los números. Aquí hacen falta datos que solo tiene el usuario
   (costes, horas, cuánto le cuesta conseguir un cliente): pídeselos juntos, una vez.
5. **`/panel-veredicto`**: el veredicto y el test real.
6. **`/panel-embudo`**, si la oferta es una lista de espera o capta leads.
7. **`/panel-informe`**: el dashboard y el PDF para enseñarlo.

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
