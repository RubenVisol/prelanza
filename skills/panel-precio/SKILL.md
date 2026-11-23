---
name: panel-precio
description: >-
  Convierte las cuatro respuestas de precio de cada comprador del panel (o de
  una encuesta real en CSV) en un rango de precio aceptable con el método Van
  Westendorp: el suelo por debajo del cual desconfían, el precio óptimo, el
  precio «normal» y el techo por encima del cual lo rechazan. Compara el precio
  del usuario con ese rango. Úsala cuando el usuario diga «¿cuánto cobro?»,
  «¿es caro?», «¿está bien de precio?», «rango de precio» o «prueba otro precio».
argument-hint: "[precio a comprobar]"
---

# panel-precio

Cuatro preguntas a cada comprador (¿a qué precio desconfiarías?, ¿a cuál sería una
ganga?, ¿a cuál empieza a ser caro?, ¿a cuál ya no lo comprarías?) y el cruce de
sus respuestas dibuja el rango en el que el precio no es el problema.

Herramienta, en esta carpeta:

```bash
python3 "${CLAUDE_SKILL_DIR}/precio.py" panel/rondas/R01/respuestas --precio 490 --moneda "€" --salida panel/precio.md
```

## Paso 1: de dónde salen las respuestas

- Del panel: la carpeta `respuestas` de la última ronda (`panel/rondas/Rnn/respuestas`).
- De gente real: un CSV con las columnas `demasiado_barato`, `ganga`, `caro`,
  `demasiado_caro`, una fila por persona. Si el usuario tiene una encuesta real,
  úsala antes que el panel y dilo.

Los importes se leen como los escribe la gente: «12,50» son doce con cincuenta y
«1.250,00» son mil doscientos cincuenta.

## Paso 2: pásalo

Lee el resultado: suelo, óptimo, «normal» y techo, y dónde cae el precio del
usuario. Las respuestas incompletas o incoherentes (un «caro» por debajo de la
«ganga») se descartan y se cuentan.

## Paso 3: qué hacer con ello

Escribe al principio de `panel/precio.md` tres líneas:

- Si el precio está dentro del rango, por debajo del suelo o por encima del techo.
- Qué dos precios merece la pena probar (uno dentro del rango y uno más alto, si
  el margen lo necesita).
- Si el precio está por encima del techo, que hay dos salidas y no una: bajarlo, o
  subir lo que el comprador cree que recibe (prueba, garantía, resultado concreto).

Si `/panel-cfo` ya ha pasado, comprueba que el suelo del rango deja margen. Un
precio que la gente acepta y con el que pierdes dinero no es un precio.

## Reglas

- Son precios que dicen compradores simulados. Acotan qué probar; no fijan el
  precio. Se confirma con una página con precio o una preventa.
- Con menos de 5 respuestas completas, la herramienta no calcula nada. Con menos
  de 30, di que el rango es orientativo.

## Salida

`panel/precio.md`. Siguiente: `/panel-cfo`.
