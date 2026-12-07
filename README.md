# Prelanza

Prelanza (antes «Panel de compradores») es una máquina en español para evaluar una oferta, un lanzamiento, un curso o una lista de espera
antes de gastar dinero en anuncios. Diez skills de Claude y sus scripts, licencia MIT.

Le das la oferta, el público y los textos de la campaña. Te devuelve una **radiografía de
lanzamiento**: un PDF y un dashboard con semáforo, el paso exacto en el que se rompe el
embudo, lo que la gente odia de la competencia, la nota de cinco analistas independientes, las
cuentas del presupuesto, los cambios por orden de importancia, un prompt listo para pegar en la
IA con la que se hizo la campaña y, si se quiere, el antes y después de la campaña corregida.

**Lo que no hace: decirte si vas a vender.** Ningún panel simulado puede. Te dice dónde se
rompe, por qué te dirían que no y qué probar primero con poco dinero real. Lo máximo que dice
es «listo para un test real».

## Qué lleva una radiografía

| Pieza | De dónde sale | Por qué fiarse |
| --- | --- | --- |
| Embudo paso a paso (anuncio, registro, contacto, llamada, pago) | 100 compradores simulados que contestan con sus palabras, cada uno sin ver a los demás | Dos evaluadores ciegos puntúan con rúbrica (kappa medido); se compara con una oferta buena y una mala de control y con la misma campaña repetida (ruido) |
| Índice 0–100 y semáforo | La campaña entre la oferta mala (0) y la buena (100) | Un cambio solo cuenta si supera el ruido y la prueba de los signos |
| Lo que sale solo | Temas que los compradores sacan sin que estén en su ficha | Se separa lo espontáneo de lo sembrado |
| El mercado | Reseñas reales de la competencia (Trustpilot, Google Play), clasificadas | Cada cita lleva su enlace; precios con fuente |
| Los analistas | Cinco perfiles expertos (marketing, ventas, finanzas, producto, cumplimiento), tres veces cada uno | No ven a los compradores: sirven para contrastar |
| Las cuentas | El presupuesto de la campaña con medias publicadas; mesa de mezclas para moverlo todo | Cada media con su fuente; lo que no tiene fuente se marca «supuesto» |
| Antes y después | La campaña corregida ante los mismos compradores | Anclas para comprobar que el evaluador no se desvía; aviso de circularidad |
| Calibración | Los números reales del test con anuncios | Sustituyen a las medias en un cuarto escenario |

Cada afirmación lleva su etiqueta: dato, cálculo, simulado, supuesto o sin verificar.

## Cuánto cuesta y cuánto tarda

Con la API de Claude (Sonnet 5.5), medido en el piloto:

| Qué | Coste | Tiempo |
| --- | --- | --- |
| 100 compradores (una ronda) | ~1,3–5 $ | 1–2 min |
| Clasificación ciega de una ronda | ~0,9–1,1 $ | ~1 min |
| Informe completo (campaña, repetición, dos controles) | ~8,4 $ | ~10 min |
| Cinco analistas, tres veces cada uno | ~0,43 $ | ~1 min |
| Antes y después (una ronda más) | ~2,5 $ | ~3 min |
| Con `--lotes` (Message Batches API) | la mitad | de minutos a 1 h |

Sin API también funciona, con un subagente por comprador en Claude Code, pero cada uno
arranca con decenas de miles de tokens: para 100 compradores, la API sale mucho más barata.

## Instalar

Pega el enlace del repositorio en Claude y di `instala la skill`:

```
https://github.com/RubenVisol/panel-de-compradores

instala la skill
```

O como plugin, en Claude Code:

```
/plugin marketplace add RubenVisol/panel-de-compradores
/plugin install panel-de-compradores@panel-de-compradores
```

O copiando las carpetas:

```bash
git clone https://github.com/RubenVisol/panel-de-compradores.git
cp -r panel-de-compradores/skills/panel-* ~/.claude/skills/
```

Para la API, la clave va en una variable de entorno o en un archivo fuera del repositorio,
nunca en el chat ni en el código:

```bash
export ANTHROPIC_KEY_FILE=/ruta/a/la/clave.txt
export ANTHROPIC_WORKSPACE_ID=wrkspc_...   # solo si la clave no está atada a un espacio de trabajo
```

## Un cliente nuevo, de principio a fin

```bash
# 1. Arranque: plantilla del tipo de proyecto + formulario para el cliente
python3 skills/panel-evaluar/nuevo.py tipos
python3 skills/panel-evaluar/nuevo.py crear --tipo infoproducto-curso --dir panel
#    (rellenar con plantillas/formulario.md)
python3 skills/panel-evaluar/nuevo.py comprobar --dir panel

# 2. Mercado: reseñas y precios de la competencia  -> /panel-objeciones (panel/mercado.json)
# 3. Panel, controles y repetición                  -> /panel-embudo (con motor_api.py)
# 4. Analistas                                      -> python3 skills/panel-analistas/analistas.py --dir panel
# 5. Informe                                        -> python3 skills/panel-informe/informe.py --dir panel --ronda R01 --repeticion R02 --pdf
# 6. (opcional) Antes y después                     -> ver skills/panel-informe/SKILL.md
# 7. (después del test con dinero real) Calibración -> python3 skills/panel-calibrar/calibrar.py --dir panel embudo ...
```

Hay cuatro plantillas: lista de espera de software, curso o infoproducto, negocio local y
servicio B2B de venta consultiva.

## Las diez

| orden | qué hace |
| --- | --- |
| `/panel-evaluar` | La puerta de entrada. Arranca un cliente nuevo (`nuevo.py`) y recorre lo demás en orden. |
| `/panel-objeciones` | Objeciones de reseñas públicas y de lo que ya dicen los clientes, cada una con su enlace, separadas de las suposiciones. |
| `/panel-compradores` | El panel: 100 compradores, cada uno con su negocio, sus ingresos, su forma de decidir y su duda. Cuenta quién pagaría hoy, quién no y por qué. |
| `/panel-embudo` | Para listas de espera y captación: los mismos compradores recorren anuncio, página, contacto, llamada y pago, con controles, repetición y clasificación ciega. Por subagentes o por la API (`motor_api.py`, con `--lotes`). |
| `/panel-analistas` | Cinco analistas expertos puntúan la campaña del 0 al 10 sin ver el panel. El sector sale de la plantilla o de `cliente.json`. |
| `/panel-precio` | Convierte las respuestas de precio en un rango: suelo, óptimo y techo. |
| `/panel-cfo` | Los números de un servicio mensual: lo que deja un cliente, cuánto dura, lo que cuesta conseguirlo y la caja del primer año. |
| `/panel-calibrar` | Compara lo que dijo el panel con lo que pasó de verdad: tasas de compra reales y números del test con anuncios. |
| `/panel-veredicto` | Lo junta todo con un veredicto calculado y el test con gente real. |
| `/panel-informe` | El PDF y el dashboard: semáforo, embudo, mercado, analistas, cuentas con mesa de mezclas, cambios, prompt de corrección, antes y después y método. |

## El piloto

CRMe, un programa de gestión con lista de espera (diciembre de 2026), pasado por todo el
proceso: 100 compradores, dos controles, repetición, 253 reseñas de 8 competidores, cinco
analistas y un antes y después. Resultado: índice 33 sobre 100 (repetición 31), semáforo rojo,
y 33 → 53 con la campaña corregida. En [`ejemplos/crme/`](ejemplos/crme/) están el mercado y los
scripts con los que se clasificaron las reseñas.

La lección más cara del piloto no la dio el panel: el documento de campaña apuntaba a autónomos
y pymes, y el producto real estaba pensado para directivos de grupos con muchos locales. De ahí
sale el aviso de público equivocado de `nuevo.py`.

En [`ejemplos/`](ejemplos/) también está Guisos del Jueves, un negocio inventado pasado por la
versión anterior del panel de compra.

## En qué se diferencia

Este proyecto parte de [founder-skill](https://github.com/Jakeschincariol/founder-skill),
de Jake Schincariol: de ahí salen la idea del panel de compradores con un subagente
por comprador y la estructura de script que reparte fichas y hace el recuento. Es
un buen proyecto y merece que lo mires. Esta versión está reescrita en español y
cambia varias cosas:

| | founder-skill | este proyecto |
| --- | --- | --- |
| Idioma | inglés | español, con importes como se escriben aquí |
| Qué cuenta como compra | un sí o un no | una escala del 1 al 5; solo cuenta «pagaría hoy», el «probablemente sí» va aparte |
| De dónde salen las dudas | de una lista que escribes tú | cada duda lleva su procedencia, y el resultado dice qué parte del panel es real y cuál suposición |
| Dudas que no pensaste | no pueden aparecer | una quinta parte del panel no recibe ninguna duda, y las suyas se listan aparte |
| Reparto de dudas | al azar | según cuántas veces aparece cada una |
| Volver a probar la oferta | reutiliza las respuestas anteriores | cada prueba es una ronda nueva, con las mismas fichas, y un antes y después |
| Lo que dice el panel frente a la realidad | avisa de que es un techo | además guarda tus casos reales y corrige el panel con ellos |
| Los números | un negocio que vende unidades al día | un servicio de cuota mensual: bajas, coste de captación, horas |
| Veredicto | «Profitable» | «Listo para un test real», y nunca «rentable» |

Tres problemas del original, ya señalados públicamente y comprobados leyendo su
código (commit `fd9385b`), no existen aquí, y cada uno tiene su test:

- Una lista de costes que falta contaba como cero. Aquí es un error.
- Al volver a probar la oferta, los compradores que ya habían respondido no
  volvían a responder. Aquí cada ronda empieza vacía.
- «12,50» se leía como 1250. Aquí la coma decimal es una coma decimal.

Lo que founder-skill tiene y esto no: el consejo de tres miembros, el director de
marketing, la marca, las operaciones y el plan de lanzamiento. Si los necesitas,
usa el original.

## Las herramientas

Todos los scripts usan solo la librería estándar de Python. Los únicos que tocan la red son
`motor_api.py` y `analistas.py`, y solo si les das una clave de la API. El PDF pide Chrome o
Chromium instalado.

```bash
python3 skills/panel-objeciones/objeciones.py validar panel/objeciones.json
python3 skills/panel-compradores/panel.py iniciar --cliente panel/cliente.json --pitch panel/pitch.md --rapido
python3 skills/panel-compradores/panel.py comparar
python3 skills/panel-precio/precio.py panel/rondas/R01/respuestas --precio 490 --moneda "€"
python3 skills/panel-cfo/economia.py panel/numeros.json --salida panel/cfo.md
python3 skills/panel-calibrar/calibrar.py anadir --nombre "Mi oferta de marzo" --simulada 0.30 --personas 120 --ventas 2
python3 skills/panel-veredicto/veredicto.py --dir panel
python3 skills/panel-embudo/embudo.py iniciar --campana panel/campana.json
python3 skills/panel-embudo/embudo.py economia --cpl 6,5
python3 skills/panel-informe/informe.py --dir panel --pdf
python3 skills/panel-evaluar/nuevo.py crear --tipo servicio-b2b --dir panel
python3 skills/panel-embudo/motor_api.py compradores --dir panel --ronda R01 --lotes
python3 skills/panel-analistas/analistas.py --dir panel
python3 skills/panel-calibrar/calibrar.py --dir panel embudo --gasto 200 --impresiones 31000 --clics 410 --registros 17
```

`panel.py` nunca responde por un comprador: reparte las fichas, escribe los
encargos, valida las respuestas y cuenta. Con la misma semilla, las mismas fichas.

Los tests:

```bash
cd tests && python3 -m unittest discover -s .
```

## La letra pequeña

**El panel son compradores simulados, no clientes.** Vale para encontrar
objeciones, segmentos y palabras antes de gastar. No es una previsión de ventas:
los modelos de lenguaje tienden a decir que sí. Por eso solo cuenta el «pagaría
hoy», y aun así, sin calibrar, es un techo. Las respuestas del panel son
investigación; no las uses nunca como testimonios.

**La calibración ayuda, no hace magia.** Hacen falta al menos tres casos reales
para que se aplique, tienen que ser la misma oferta a un público parecido, y un
factor sacado de un sector no vale para otro.

**Los números valen lo que valgan tus datos.** Cada estimación va marcada como
estimación. Si no has vendido nunca, las bajas y el coste de captación son
suposiciones, y la tabla de «¿y si sale peor?» está para eso.

**Los umbrales del veredicto son reglas prácticas, no leyes.** Que un cliente deje
tres veces lo que cuesta conseguirlo o que se recupere en doce meses son
convenciones habituales en negocios de cuota. Se cambian con una opción.

**Las medias del mercado de la mesa de mezclas son de software (SaaS).** Están en
`skills/panel-informe/medias.json`, cada una con su fuente. Para otro sector (cursos, negocio
local) hay que buscar las suyas antes de entregar; mientras tanto, el informe las marca como
lo que son.

**El panel simula al público que le das.** Si el público de la campaña no es el cliente real,
el informe responde a la pregunta equivocada. Por eso `nuevo.py comprobar` lo pregunta antes
de empezar.

**La investigación usa fuentes públicas, con enlace.** Sin competidores, precios,
reseñas ni citas inventadas.

**No es asesoramiento financiero, legal ni fiscal.**

## Créditos

Hecho por Rubén Visol ([@rubenvisol](https://www.instagram.com/rubenvisol/)).

Basado en [founder-skill](https://github.com/Jakeschincariol/founder-skill) de Jake
Schincariol (licencia MIT), en el que se inspiran el panel de compradores y la
forma de trabajar con un script que lleva las cuentas y subagentes que responden.

## Licencia

MIT. Úsalo, cámbialo, publícalo.
