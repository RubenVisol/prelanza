---
name: panel-calibrar
description: >-
  Calibra el panel de compradores simulados con resultados reales. Registra, por
  cada oferta que se pasó por el panel y también se vendió de verdad, la compra
  que dijo el panel y la que hubo en la realidad, y calcula cuánto exagera el
  panel en el sector del usuario. Con tres casos o más, el panel aplica ese
  factor a sus resultados. Úsala cuando el usuario diga «el panel se equivocó»,
  «tengo los resultados reales», «calibra el panel», «¿cuánto me fío?» o
  «pásale el panel a una oferta que ya probé».
argument-hint: "[nombre del caso]"
---

# panel-calibrar

Un panel simulado dice que compra más gente de la que compra. Cuánto más no lo
sabe nadie de antemano: depende del sector, del precio y de cómo se vende. La única
forma de saberlo es comparar. Esta skill guarda esas comparaciones.

Herramienta, en esta carpeta:

```bash
python3 "${CLAUDE_SKILL_DIR}/calibrar.py" anadir --nombre "..." --simulada 0.30 --personas 120 --ventas 0
python3 "${CLAUDE_SKILL_DIR}/calibrar.py" ver
```

## Lo mejor que se puede calibrar: un fracaso

Una oferta que el usuario ya probó y no se vendió es el mejor caso de todos. Pásale
el panel tal como se ofreció entonces (mismo pitch, mismo precio, mismo cliente):

1. Reconstruye el pitch de entonces en `panel/pitch.md` y el cliente de entonces
   en `panel/cliente.json`. No lo mejores: tiene que ser el que se usó.
2. Lanza `/panel-compradores` (20 bastan para empezar).
3. Pregunta al usuario cuántas personas reales vieron esa oferta y cuántas pagaron.
   No lo estimes tú. Si no lo sabe con exactitud, que dé su mejor número y apúntalo
   en `--nota`.
4. Regístralo: `--simulada` es la compra ESTRICTA del panel (solo «pagaría hoy»).

Si el panel dijo 30 % y en la realidad fue 0 de 120, ya sabes algo que no sabías:
con ese tipo de cliente, el panel se equivoca por mucho.

## Qué hace con los casos

- El factor es (suma de tasas reales) / (suma de tasas del panel).
- Con 1 o 2 casos se enseña, pero **no se aplica**. Un solo caso no calibra nada.
- Con 3 o más, `panel.py recuento` añade a cada resultado la estimación calibrada
  y su horquilla (del caso que menos exageró al que más).

Escribe `panel/calibracion.md` con la salida de `ver` y dos líneas tuyas: hacia
dónde se equivoca el panel con este usuario y qué caso falta por registrar.

## Lo que la calibración no arregla

- El caso real y el panel tienen que ser la misma oferta a un público parecido. Si
  en la realidad se llegó en frío, sin confianza previa, parte de la diferencia es
  del canal y no de la oferta. Dilo cuando lo registres.
- Con menos de 30 personas reales, el dato es muy ruidoso.
- Un factor sacado de un sector no vale para otro. Si el usuario cambia de cliente,
  empieza de cero y dilo.

## Salida

`panel/calibracion.json` (lo lee el panel) y `panel/calibracion.md`.
