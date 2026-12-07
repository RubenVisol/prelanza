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
  "nombre": "nombre de esta versión",
  "anuncio": "el anuncio tal como sale: formato, texto en pantalla, copy, botón",
  "pagina": "la página a la que llega: promesa, qué se le pide, qué recibe",
  "opciones": ["Arranca", "Impulsa"],
  "seguimiento": "qué pasa después: emails, quién le escribe, por dónde, qué le propone",
  "oferta_final": "",
  "precio": null,
  "moneda": "€",
  "periodo": "al mes",
  "supuestos": ["pagina", "contacto", "llamada"],
  "presupuesto": {"total": 3000, "anuncios": 2400, "objetivo_registros": 1500, "cpl_objetivo": 4,
                  "impresiones_objetivo": 300000, "ctr_objetivo": 0.015}
}
```

- Copia los textos de la campaña **literales**. Si falta una pieza (la página no
  existe todavía, no hay guion del equipo comercial), escríbela solo con frases de
  la oferta, **ponla en `supuestos`** y díselo al usuario. El informe la marca.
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
Después de la última tanda, `EMBUDO comprobar`. Nunca escribas tú una respuesta:
`EMBUDO guardar <id>` archiva la de un comprador que la imprimió en vez de escribirla.

El comprador **no puntúa**: escribe con sus palabras qué haría en cada paso,
suponiendo que ha llegado hasta ahí (cada paso por separado). Puntuarse a sí mismo
daba notas que no distinguían una oferta buena de una mala.

### Por la API (recomendado para 100 compradores)

Abrir un asistente por comprador cuesta unos 138.000 tokens de arranque cada uno. Con una
clave de la API, `motor_api.py` hace lo mismo con los mismos encargos por unos 0,012 $ por
comprador (medido con Sonnet 5.5):

```bash
export ANTHROPIC_KEY_FILE=/ruta/a/la/clave.txt     # nunca en el repositorio ni en el chat
export ANTHROPIC_WORKSPACE_ID=wrkspc_...           # solo si la clave no está atada a un espacio de trabajo
python3 "${CLAUDE_SKILL_DIR}/motor_api.py" compradores --dir panel --ronda R04
python3 "${CLAUDE_SKILL_DIR}/motor_api.py" clasificar --salida panel/clasificacion   # después de «clasificar preparar»
```

Validado en CRMe: los 20 compradores por la API frente a los mismos por asistentes,
clasificados juntos a ciegas, no difieren en ningún paso más que el ruido de la repetición.
Un informe de 100 compradores (campaña, repetición y dos controles: 400 respuestas y 2.000
evaluaciones) costó 8,4 $. Una ronda más sobre esos controles (por ejemplo, el antes y después
de una campaña corregida) cuesta unos 2,5 $.

**Por lotes, a mitad de precio.** Añade `--lotes` a cualquiera de las dos órdenes: las
peticiones van por la Message Batches API, cuestan la mitad y tardan de unos minutos a una hora
(como mucho 24 h). Lo que falle dentro del lote se repite por la vía normal. Probado en CRMe con
5 compradores: 142 segundos y 0,031 $. Úsalo cuando no haya prisa; con el cliente esperando,
la vía normal tarda 1–2 minutos por ronda de 100.

## Paso 3: los controles (obligatorio antes de entregar)

Sin controles no se sabe si el panel distingue algo. Con las **mismas fichas**
(misma semilla y mismo número):

- `panel/controles/positivo/`: una oferta buena a propósito (precio claro y bajo,
  prueba gratis, sin permanencia, soporte humano, se puede usar ya).
- `panel/controles/negativo/`: una mala a propósito (precio alto con alta y
  permanencia, jerga, no disponible hasta dentro de meses, formulario largo,
  llamadas insistentes).
- Una segunda ronda en `panel/` con la misma campaña (repetición A/A): mide el ruido.

Cada uno es un panel normal (`panel.py iniciar` + `EMBUDO iniciar` + encargos).

## Paso 4: clasificación ciega

Dos evaluadores puntúan todas las respuestas a la vez, barajadas y sin saber de
qué campaña ni de qué ronda son:

```bash
EMBUDO clasificar preparar --dirs panel panel/controles/positivo panel/controles/negativo
EMBUDO clasificar encargos --evaluadores 2      # un Agent por encargo, como los compradores
EMBUDO clasificar recoger                        # notas, kappa ponderado y acuerdo
EMBUDO recuento --ronda R01                      # en cada carpeta y cada ronda
EMBUDO comparar R01 R02                          # la repetición: no debería «notarse» nada
EMBUDO comparar R01 --con panel/controles/positivo
EMBUDO economia
```

Si la oferta buena no saca más nota que la mala en casi todos los pasos, o la
repetición «se nota», **no entregues**: el panel no está midiendo. Si el acuerdo
exacto entre evaluadores baja del 70 %, revisa la rúbrica.

## Paso 5: cómo leerlo

1. Dónde cae la campaña entre la mala (0) y la buena (100), paso a paso.
2. En qué paso se pierde más gente y por qué (el motivo que más se repite).
3. **Temas espontáneos.** `recuento` separa, para cada duda típica, a los que la
   traían en su ficha de los que no. Solo es hallazgo lo que nombran los que no
   la traían. Si solo la nombran los sembrados, la pusimos nosotros: dilo.
4. Los pasos que no estaban en la campaña y escribiste tú van en `supuestos`
   y se leen como «por probar».
5. Si el objetivo cabe en el presupuesto, y qué conversión de la página supone.

## Paso 6: corregir y volver a probar

`/panel-informe` deja un prompt para que el dueño corrija la campaña con su IA.
Con la campaña corregida, ronda nueva del panel con la misma semilla, `EMBUDO
iniciar`, encargos, clasificación (solo de lo nuevo) y `EMBUDO comparar`. Una
diferencia de menos de medio punto, o menor que la de la repetición, no cuenta.
Si la campaña corregida la has escrito tú para probar, es hipotética: dilo.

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

`panel/rondas/Rnn/embudo/` (`notas.json`, `acuerdo.json`, `resultados.json`, `resultados.md`, `economia.json`).
Siguiente: `/panel-informe`.
