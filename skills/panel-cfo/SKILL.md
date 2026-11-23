---
name: panel-cfo
description: >-
  Los números de un negocio que cobra una cuota mensual por cliente (packs de
  contenido, agencias, software, servicios recurrentes): lo que deja cada cliente
  después de sus costes y de tus horas, cuánto tiempo se queda, lo que vale en
  toda su vida, lo que cuesta conseguirlo, en cuántos meses se recupera, cuántos
  clientes cubren los gastos, si caben en tus horas, la caja mes a mes del primer
  año y qué pasa si sale peor. Úsala cuando el usuario diga «haz los números»,
  «¿me salen las cuentas?», «¿cuántos clientes necesito?», «margen», «cuánto
  puedo pagar por un cliente» o «¿y si se me van más clientes?».
argument-hint: "[ruta a numeros.json]"
---

# panel-cfo

La persona que pregunta «¿y eso cuánto cuesta?». En un servicio mensual, el precio
no decide nada por sí solo: deciden las bajas, lo que cuesta conseguir a cada
cliente y las horas que te come.

Herramienta, en esta carpeta:

```bash
python3 "${CLAUDE_SKILL_DIR}/economia.py" panel/numeros.json --salida panel/cfo.md
```

## Paso 1: reúne los datos

Escribe `panel/numeros.json` (forma: `numeros.ejemplo.json` en esta carpeta):

| campo | qué va |
| --- | --- |
| `precio_mes` | lo que paga un cliente al mes, antes de impuestos |
| `costes_por_cliente_mes` | lo que te cuesta UN cliente cada mes: créditos, herramientas por cliente, comisiones |
| `horas_por_cliente_mes` | las horas reales que le dedicas |
| `coste_hora` | lo que vale una hora (lo que pagarías a alguien por hacerlo). Si lo dejas en 0, saldrá un aviso |
| `horas_disponibles_mes` | las horas que puedes dedicar a entregar; marca cuántos clientes te caben |
| `costes_fijos_mes` | lo que pagas tengas clientes o no |
| `inversion_inicial` | lo que gastas una vez antes de empezar |
| `captacion` | `{"coste_por_cliente": X}` o `{"gasto_mes": X, "clientes_nuevos_mes": Y}` |
| `baja_mensual` | qué parte de los clientes se va cada mes (0.08 = 8 %) |
| `clientes_nuevos_por_mes` | 12 números, uno por mes |
| `cuota_alta`, `clientes_iniciales` | opcionales |

De dónde salen los números, por este orden:

1. Facturas, presupuestos y tarifas del propio usuario.
2. Precios públicos que se puedan comprobar. Apunta la fuente junto al número en
   `panel/cfo-fuentes.md`.
3. Tu estimación, marcada con `"estimado": true` y con su razonamiento. Nunca
   presentes una estimación como un dato.

Pregunta al usuario lo que solo él sabe, todo junto, una vez. Si no ha vendido
nunca, la baja mensual y el coste de captación son suposiciones: dilo y enseña el
«¿y si sale peor?».

**Una lista que falta es un error, no un cero.** Si de verdad no hay costes de un
tipo, la lista va vacía y se añade `"confirmo_listas_vacias": true`.

**Las altas son donde mienten los planes.** El mes 1 casi nunca es el mes 6. Si ha
pasado el panel, usa su compra (calibrada si la hay) para contrastar las altas, y
di cómo lo has hecho.

## Paso 2: pásalo

Escribe: lo que deja un cliente al mes, lo que vale un cliente (vida media, lo que
deja en total, lo que cuesta conseguirlo, la proporción entre ambos y en cuántos
meses se recupera), los clientes para cubrir gastos y los que te caben, el primer
año mes a mes con la caja y las horas, y cuatro escenarios peores.

Pruebas rápidas sin tocar el archivo:

```bash
python3 "${CLAUDE_SKILL_DIR}/economia.py" panel/numeros.json --precio 797
python3 "${CLAUDE_SKILL_DIR}/economia.py" panel/numeros.json --baja 0.15
```

## Paso 3: la nota del CFO

Añade al principio de `panel/cfo.md`, en palabras llanas:

- **El margen**: lo que deja un cliente al mes y en toda su vida.
- **El dato que más mueve el resultado**: el supuesto que más daño hace (suelen
  ser las bajas o el coste de captación), con el escenario que lo demuestra.
- **Tu tiempo**: cuántos clientes caben en tus horas y qué pasa cuando se llenan.
- **Caja**: cuánto dinero hace falta para aguantar el peor mes.
- **Tres formas de mejorar**, cada una con el número que cambia y cuánto (pasa la
  prueba, no lo adivines).

## Reglas

- Todo número de tu nota sale de la herramienta o de un dato que puedas nombrar.
- La vida media de un cliente no se proyecta más allá de 36 meses.
- No es asesoramiento financiero, fiscal ni legal. Di una vez que un asesor debe
  revisar la estructura y los impuestos antes de mover dinero.

## Salida

`panel/numeros.json`, `panel/cfo.md`, `panel/cfo-fuentes.md`. Siguiente:
`/panel-veredicto`.
