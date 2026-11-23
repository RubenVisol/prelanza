---
name: panel-veredicto
description: >-
  Junta todo lo que escribieron las otras skills del pack (objeciones, panel de
  compradores, precio, números y calibración) en una sola evaluación con un
  veredicto calculado con los números, nunca escrito a mano: Listo para un test
  real, Todavía no (con lo que falla) o Incompleto. Añade un resumen y el test
  barato con gente real que confirma o tumba el resultado. Úsala cuando el
  usuario diga «dame el veredicto», «¿sigo o lo dejo?», «júntalo todo», «¿es
  viable?» o al final de la evaluación.
argument-hint: "[--min-compra 0.10] [--min-ratio 3] [--max-recupero 12]"
---

# panel-veredicto

El último paso. Un documento sobre el que se puede decidir, hecho solo con lo que
ha salido del pack.

Herramienta, en esta carpeta:

```bash
python3 "${CLAUDE_SKILL_DIR}/veredicto.py" --dir panel
```

## Paso 1: mira lo que hay

```bash
python3 "${CLAUDE_SKILL_DIR}/veredicto.py" --dir panel --comprobar
```

Imprime el veredicto y cada comprobación, todas calculadas:

1. Cada cliente deja dinero.
2. Deja al menos 3 veces lo que cuesta conseguirlo.
3. Lo que cuesta conseguirlo se recupera en 12 meses o menos.
4. Los clientes para cubrir gastos caben en las horas disponibles.
5. El primer año no cierra en negativo.
6. Compra suficiente en el panel: la calibrada si hay 3 casos reales, la estricta
   si no (por defecto, 10 %).
7. Al menos la mitad del panel descansa en objeciones reales.

Los umbrales 2, 3 y 6 son reglas prácticas, no leyes. Si el usuario quiere otros,
cámbialos con las opciones y escribe en el resumen por qué.

Si faltan los números o el panel, el veredicto es Incompleto: ofrece pasar por la
skill que falta. No rellenes tú una sección con suposiciones.

## Paso 2: el test real

Escribe `panel/test-real.md`. Es lo más importante del documento: el test más
barato que confirma o tumba lo que dice el panel. Elige uno y concrétalo:

- **Preventa**: cobrar antes de entregar, con devolución si no se llega a un mínimo.
- **Página con precio**: una página con la oferta y el precio de verdad, y tráfico
  pagado pequeño. Cuenta clics en «comprar», no visitas.
- **Diez conversaciones**: el pitch literal a diez personas del público, y pedir
  el dinero al final. Un «me interesa» no cuenta.
- **Piloto de pago**: un cliente a precio completo o casi, con fecha de fin.

Para el que elijas: a cuánta gente, cuánto cuesta, cuántos días, y **el número que
decide**: «si pagan X o más de Y, sigo; si no, cambio la oferta o lo dejo». Ese
número se escribe antes de hacer el test, no después.

Cuando el test se haga, el resultado se registra con `/panel-calibrar`.

## Paso 3: el resumen

Escribe `panel/resumen.md`, media página, palabras llanas:

- Qué es la oferta y para quién, en dos frases.
- El veredicto y los tres números que lo sostienen.
- Dónde coinciden el panel y los números, y dónde no.
- El mayor riesgo y qué se va a hacer con él.
- Lo único que hay que hacer esta semana.

Si el veredicto es Todavía no, el resumen empieza por lo que tiene que cambiar y
qué skill lo cambia. Nunca suavices una comprobación que falla.

## Paso 4: compila

```bash
python3 "${CLAUDE_SKILL_DIR}/veredicto.py" --dir panel
```

Escribe `panel/evaluacion.md`: el veredicto con sus comprobaciones, la oferta y
cada sección que produjo el pack, y lo que falta.

## Reglas

- El veredicto sale de `veredicto.py`. Nunca escribas «rentable», «validado» ni
  «funciona», y nunca redondees un número que falla hasta que pase.
- «Listo para un test real» no es «rentable». Dilo con esas palabras.
- Di una vez, claro: el panel son compradores simulados y los números son
  proyecciones. No es asesoramiento financiero, legal ni fiscal.

## Salida

`panel/test-real.md`, `panel/resumen.md`, `panel/evaluacion.md`. Después, dale al
usuario el veredicto en una línea y lo único que tiene que hacer esta semana.
