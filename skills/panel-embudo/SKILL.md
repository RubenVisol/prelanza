---
name: panel-embudo
description: >-
  El embudo de una campaña con lista de espera, preventa o captación de leads:
  los mismos compradores del panel recorren el anuncio, la página, el mensaje del
  equipo comercial, la llamada y el pago, y dicen en cada paso si siguen. Cuenta
  en qué paso se rompe, clasifica los leads en fríos, templados y calientes, y
  cruza el presupuesto con el objetivo. Úsala cuando la oferta no vende nada hoy
  («apúntate a la lista de espera», «reserva una llamada», «déjanos tu email»),
  o cuando el usuario diga «embudo», «lista de espera», «leads fríos», «closers»,
  «CPL» o «¿cuántos se apuntarían?».
argument-hint: "[--cpl N]"
---

# panel-embudo

`/panel-compradores` pregunta «¿pagarías hoy?». Una lista de espera no vende nada
hoy, así que esa pregunta da cero y no enseña nada. Aquí la pregunta es otra:
**¿hasta dónde llegas?**

Herramienta, en esta carpeta:

```bash
python3 "${CLAUDE_SKILL_DIR}/embudo.py" <orden>
```

Abajo, `EMBUDO` significa eso. Necesita una ronda del panel ya repartida
(`/panel-compradores`): usa las mismas fichas, así que son los mismos compradores.

## Paso 1: la campaña

Escribe `panel/campana.json` con lo que vería el comprador en cada momento:

```json
{
  "anuncio": "el anuncio tal como sale: formato, texto en pantalla, copy, botón",
  "pagina": "la página a la que llega: promesa, qué se le pide, qué recibe",
  "opciones": ["Arranca", "Impulsa"],
  "seguimiento": "qué pasa después: emails, quién le escribe, por dónde, qué le propone",
  "oferta_final": "",
  "precio": null,
  "moneda": "€",
  "periodo": "al mes",
  "presupuesto": {"anuncios": 2400, "objetivo_registros": 1500, "cpl_objetivo": 4}
}
```

- Copia los textos de la campaña. Si falta una pieza (la página no existe todavía,
  no hay guion del equipo comercial), escríbela a partir de la oferta, **díselo al
  usuario y apúntalo como supuesto** en `panel/hallazgos.json`.
- `precio: null` significa que el comprador nunca ve un precio. No pongas uno que
  la campaña no enseña.
- `opciones` es lo que se elige en el formulario, si hay algo que elegir.

## Paso 2: repartir y lanzar

```bash
EMBUDO iniciar --campana panel/campana.json
EMBUDO encargos
```

Igual que en el panel: por cada tanda, un mensaje con una llamada a Agent por
comprador (`subagent_type: general-purpose`, `description: embudo <id>`,
`prompt: Lee <ruta del encargo> y síguelo al pie de la letra. Es todo tu encargo.`).
Después de la última tanda:

```bash
EMBUDO comprobar
EMBUDO recuento
EMBUDO economia        # añade --cpl 6,5 por cada coste por registro que quieras probar
```

Nunca escribas tú una respuesta. `EMBUDO guardar <id>` archiva la de un comprador
que la imprimió en vez de escribirla.

## Paso 3: cómo leerlo

Cada paso se pregunta **por separado y en condicional**: «supón que has llegado
hasta aquí; ¿sigues?». En la vida real quien lee la página ya tocó el anuncio.
Preguntarlo en frío a todo el panel da cero en todos los pasos (está probado: fue
la primera versión de esta skill).

Dale al usuario:

1. En qué paso se pierde más gente, y la frase que más se repite en ese paso.
2. Fríos, templados y calientes: cómo llegarían al equipo comercial.
3. Por dónde prefieren que les hablen, comparado con el canal que piensa usar.
4. Si el objetivo cabe en el presupuesto (`economia` lo calcula y lo dice).
5. Lo máximo que pagarían, si la campaña no enseña precio.

## Paso 4: corregir y volver a probar

`/panel-informe` deja un prompt para que el dueño corrija la campaña con su IA.
Cuando vuelva con la campaña corregida:

```bash
python3 "<carpeta de panel-compradores>/panel.py" iniciar --cliente panel/cliente.json --pitch panel/pitch.md --n <los mismos>
EMBUDO iniciar --campana panel/campana.json      # guarda antes la anterior como campana-v1.json
EMBUDO encargos                                  # y lanza las tandas
EMBUDO recuento
EMBUDO comparar
```

La ronda nueva hereda la semilla: son los mismos compradores con otra campaña.
`comparar` dice, paso a paso, cuántos suben y cuántos bajan de nota y si eso «se
nota» o puede ser azar (prueba de los signos). Dos cosas que no hay que confundir:
que la nota suba de 2 a 3 es que el freno se ha movido, no que ahora digan que sí.
Y si la campaña corregida la has escrito tú para probar, es hipotética: dilo.

## Lo que no mide

- **El clic.** En frío toca un anuncio del orden de 1 de cada 100 personas. Eso no
  se ve con 20 ni con 100 compradores. La fila del anuncio sirve para leer los
  motivos, no la tasa.
- **El coste por registro.** No sale del panel. Es un supuesto del usuario, un
  dato suyo o un rango de mercado con su fuente. `economia` lo trata así.
- **Las ventas.** Las tasas son un techo. Sirven para comparar dos versiones de
  la misma campaña, no para prever cuántos pagarán.

Si todos los pasos salen a cero, no lo maquilles: dilo, enseña los motivos y
propón cambiar la campaña y repetir con una ronda nueva del panel.

## Salida

`panel/rondas/Rnn/embudo/` (`resultados.json`, `resultados.md`, `economia.json`).
Siguiente: `/panel-informe`.
