---
name: panel-compradores
description: >-
  El panel de compradores simulados. Lanza un subagente por comprador (100 por
  defecto, 20 con --rapido), cada uno con sus ingresos, su forma de comprar y su
  duda, les enseña el mismo pitch y cuenta quién pagaría hoy, quién no y por qué.
  Separa el «pagaría hoy» del «probablemente sí», dice qué parte del panel
  descansa en objeciones reales, deja una parte de compradores sin duda sembrada
  para que aparezcan objeciones nuevas, y compara rondas al cambiar la oferta.
  Úsala cuando el usuario diga «¿la gente compraría esto?», «pásale el panel»,
  «simula compradores», «100 clientes simulados», «prueba este pitch» o
  «compara las dos versiones».
argument-hint: "[--n 100 | --rapido] [--semilla S]"
---

# panel-compradores

En vez de adivinar si la gente compraría, se lo preguntas a cien, cada uno un
subagente que hace de un comprador concreto sacado de tu cliente. Tú moderas.
Nunca respondes por un comprador.

Lo que escribió el usuario después de `/panel-compradores`: `$ARGUMENTS`

## La herramienta

Toda la contabilidad pasa por `panel.py`, en esta carpeta:

```bash
python3 "${CLAUDE_SKILL_DIR}/panel.py" <orden>
```

Abajo, `PANEL` significa exactamente eso. Si la ruta no se expande, usa la carpeta
base que Claude Code haya impreso para esta skill. El estado vive en `panel/`.

## Paso 1: el cliente

Escribe `panel/cliente.json` (forma: `cliente.ejemplo.json` en esta carpeta):

- `negocio` y `objetivo`: quién es el cliente, en una línea concreta.
- `moneda` y `etiqueta_ingresos` («Ingresos», o «Factura el negocio» si vendes a
  empresas).
- `segmentos`: de 2 a 4 grupos con `peso` e `ingresos` [mínimo, máximo] al año.
- `comportamientos`: de 4 a 8 formas de comprar con `peso` y una línea `como`.
- `objeciones`: de 4 a 8 dudas, cada una con `texto`, `fuente` y `peso`. Si existe
  `panel/objeciones.json`, sal de ahí (o vuélcalo con `objeciones.py volcar`).
- `contexto` (opcional): líneas del día a día que hacen concreto al comprador.
- `compradores_libres` (por defecto 0.2): parte del panel que no recibe ninguna
  duda. Son los que encuentran objeciones que no estaban en la lista. No lo pongas
  a 0 salvo que el usuario lo pida.

Enseña el perfil al usuario en pocas líneas y deja que lo corrija antes de
repartir: un cliente equivocado estropea el panel entero.

## Paso 2: el pitch

Escribe `panel/pitch.md`: lo que vería de verdad un comprador. El producto, el
precio, dónde y cómo se consigue, la oferta de entrada si la hay. De tres a seis
líneas, sin superlativos, nada que el negocio no pueda cumplir. Todos ven
exactamente esto.

## Paso 3: repartir y lanzar

```bash
PANEL iniciar --cliente panel/cliente.json --pitch panel/pitch.md --n 100
PANEL encargos
```

`iniciar` abre una ronda nueva (`panel/rondas/R01`, `R02`...) y reparte las fichas.
`encargos` escribe un encargo por comprador y los lista en tandas de 10. Por cada
tanda, manda UN mensaje con una llamada a la herramienta Agent por comprador (en
versiones antiguas de Claude Code se llama Task):

- `subagent_type`: `general-purpose`
- `description`: `panel <id>`
- `prompt`: `Lee <ruta del encargo> y síguelo al pie de la letra. Es todo tu encargo.`

Espera a que acabe la tanda entera antes de la siguiente. Después de la última:

```bash
PANEL comprobar     # respuestas que faltan o están mal
PANEL encargos      # reescribe solo esos encargos; lánzalos una vez más
PANEL recuento
```

Si un comprador imprimió su JSON en vez de escribir el archivo, archiva SU
respuesta con `PANEL guardar <id>` y la respuesta por la entrada estándar;
`guardar` rechaza lo que no sea una respuesta válida. Un comprador que falla dos
veces se queda fuera y así consta en el resultado. Nunca escribas tú una respuesta.

Antes de 100 compradores, avisa de que son 100 llamadas a subagentes y propón
`--rapido` (20) para una primera mirada. Cada subagente escribe un archivo en
`panel/rondas/Rnn/respuestas/`; en el modo de permisos por defecto es una
aprobación por archivo, así que sugiere el modo de aceptar ediciones.

## Paso 4: cuéntaselo al usuario

`PANEL recuento` escribe `resultados.md` y `resultados.json` en la carpeta de la
ronda. Dale:

1. El titular: «12 pagarían hoy · 23 probablemente sí, pero no hoy · 65 no».
   **Solo los primeros cuentan como compra.**
2. Si hay calibración, la estimación calibrada. Si no, que es un techo.
3. De qué está hecho el panel: qué parte descansa en objeciones reales.
4. Quién compra y quién no: las filas de segmento y de forma de comprar que más
   se separan.
5. Por qué no compran: los tres motivos principales con una cita cada uno.
6. Las dudas nuevas que no estaban en la lista, si alguna se repite.
7. Una frase con lo que hay que cambiar antes de gastar dinero.

## Paso 5: cambiar la oferta y volver a probar

Guarda el pitch anterior (`panel/pitch-v1.md`), escribe el nuevo en
`panel/pitch.md` y:

```bash
PANEL iniciar --cliente panel/cliente.json --pitch panel/pitch.md --n 20
PANEL encargos      # y lanza las tandas
PANEL recuento
PANEL comparar
```

La ronda nueva empieza vacía: todos los compradores vuelven a responder. Hereda la
semilla de la anterior, así que son las mismas fichas con otro pitch. `comparar`
dice cuántos pasan a comprar, cuántos dejan de hacerlo y cuántos puntos de
diferencia hacen falta para que el cambio signifique algo con ese tamaño de panel.
Si la diferencia está por debajo, dilo tal cual.

## Los límites, dichos una vez

Son compradores simulados. Valen para sacar objeciones, segmentos y palabras en
las que no habías pensado, y valen poco para predecir ventas: los modelos de
lenguaje tienden a decir que sí. Por eso solo cuenta el «pagaría hoy», y por eso
existe `/panel-calibrar`. Confirma lo importante con gente real (lista de espera,
preventa, página con precio) antes de firmar nada. Las citas del panel no son
testimonios.

## El encargo de cada comprador

`panel.py` rellena una plantilla fija (`ENCARGO` en el script): quién es el
comprador, el pitch palabra por palabra, la instrucción de no ser complaciente y de
no inventar datos, y el JSON exacto que tiene que escribir. Nunca edites el encargo
de un solo comprador.

## Salida

`panel/cliente.json`, `panel/pitch.md`, `panel/rondas/Rnn/`. Siguiente:
`/panel-precio` lee las respuestas de precio y `/panel-cfo` hace los números.
