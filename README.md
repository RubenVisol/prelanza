# Panel de compradores

Nueve skills de Claude, en español, para evaluar una oferta antes de gastar dinero
en ella. Gratis, licencia MIT, sin registro, sin claves, sin conectar nada.

Le cuentas qué vendes, a quién y a cuánto. Busca de qué se queja la gente de
verdad, pone tu oferta delante de un panel de compradores simulados, comprueba el
precio, hace los números de un servicio de cuota mensual y termina con un
veredicto calculado y el test barato con gente real que lo confirma o lo tumba.

**Lo que no hace: decirte si tu negocio es rentable.** Ningún panel simulado puede.
Te dice por qué te dirían que no, si las cuentas se sostienen sobre el papel y qué
comprobar con gente real antes de gastar. Lo máximo que dice el veredicto es
«Listo para un test real».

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

Instaladas como plugin aparecen como `/panel-de-compradores:panel-evaluar` y así
con las demás. Si prefieres `/panel-evaluar` a secas, copia las carpetas:

```bash
git clone https://github.com/RubenVisol/panel-de-compradores.git
cp -r panel-de-compradores/skills/panel-* ~/.claude/skills/
```

Las herramientas piden Python 3.8 o posterior. No hay nada que instalar con pip.

El panel lanza un subagente por comprador, así que donde mejor funciona es en
Claude Code. Sin subagentes puedes pegar un `SKILL.md` al principio de un chat y
seguir el método, pero un solo modelo contestando por cien compradores a la vez
pierde lo que hace útil al panel: que cada uno responda sin ver a los demás.

## Las nueve

| orden | qué hace |
| --- | --- |
| `/panel-evaluar` | La puerta de entrada. Recorre todo lo demás en orden, de la oferta al veredicto. |
| `/panel-objeciones` | Saca las objeciones de reseñas públicas y de lo que ya te dicen tus clientes, cada una con su enlace y cuántas veces aparece, y las separa de las suposiciones. |
| `/panel-compradores` | El panel: 100 compradores (20 con `--rapido`), cada uno con sus ingresos, su forma de comprar y su duda. Cuenta quién pagaría hoy, quién no y por qué. |
| `/panel-precio` | Convierte las respuestas de precio en un rango aceptable: suelo, óptimo y techo. |
| `/panel-cfo` | Los números de un servicio mensual: lo que deja un cliente, cuánto se queda, lo que cuesta conseguirlo, cuántos te caben y la caja del primer año. |
| `/panel-calibrar` | Compara lo que dijo el panel con lo que pasó de verdad y corrige el panel con eso. |
| `/panel-veredicto` | Lo junta todo con un veredicto calculado y el test con gente real. |
| `/panel-embudo` | Para listas de espera y captación de leads: los mismos compradores recorren anuncio, página, mensaje del equipo, llamada y pago. Dice en qué paso se rompe, cuántos leads salen fríos, templados o calientes y si el objetivo cabe en el presupuesto. |
| `/panel-informe` | El dashboard interactivo y el PDF, con semáforo, gráficas y cada afirmación etiquetada como dato, cálculo, simulado, supuesto o sin verificar. |

## Cómo se usa

Lo normal es una sola orden:

```
/panel-evaluar Pack mensual de 12 vídeos con avatar para clínicas dentales, 490 € al mes
```

Cada skill escribe en una carpeta `panel/` de tu proyecto y lee lo que dejaron las
demás:

```
objeciones -> compradores -> precio -> cfo -> veredicto          (y calibrar, cuando haya un dato real)
                    \-> embudo (si no se vende nada hoy) ------> informe (dashboard y PDF)
```

Si tu oferta todavía no vende nada (una lista de espera, una preventa sin precio),
el panel de compra dará cero porque no hay nada que pagar. Para eso está
`/panel-embudo`.

También puedes usar una suelta. `/panel-compradores --rapido` sobre una idea a
medio pensar es una buena forma de saber si merece seguir pensándola.

En [`ejemplos/`](ejemplos/) hay un caso pasado por todo el proceso con un panel de
verdad: Guisos del Jueves, un negocio inventado de comida casera para personas
mayores. Con el primer pitch, 0 de 20 compradores pagarían hoy. Con el pitch
rehecho a partir de sus objeciones, siguen siendo 0 los que pagarían la cuota, pero
16 comprarían la semana de prueba de 29 €. Veredicto: «Todavía no».

Además hay una plantilla en los archivos `*.ejemplo.*` de cada skill: Estudio Norte,
un negocio inventado que vende vídeos a clínicas dentales. Con sus datos, cada
cliente deja 335,20 € al mes, se queda 12,5 meses de media y deja 9,3 veces lo que
cuesta conseguirlo. Y aun así el veredicto del ejemplo es «Todavía no», porque
tres cuartas partes de las objeciones de su panel son suposiciones. Está hecho así
a propósito.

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

Ocho scripts, todos con la librería estándar de Python. Ninguno toca la red. El PDF es lo único que pide algo más: Chrome o Chromium instalado.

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
