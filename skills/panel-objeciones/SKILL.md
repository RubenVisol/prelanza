---
name: panel-objeciones
description: >-
  Saca las objeciones reales de los compradores a partir de fuentes públicas
  (reseñas de competidores, foros, comentarios) y de lo que el usuario ya sabe
  de sus clientes, cada una con su enlace y cuántas veces aparece, y las separa
  de las suposiciones. Alimenta al panel de compradores para que no repita solo
  lo que el usuario ya cree. Úsala cuando el usuario diga «¿de qué se queja la
  gente?», «busca objeciones», «lee las reseñas de la competencia», «¿por qué no
  compran?» o antes de lanzar el panel.
argument-hint: "[sector, ciudad o competidores]"
---

# panel-objeciones

El panel solo puede dudar de lo que tú le des para dudar. Si las dudas te las
inventas, el panel te devuelve tus propias ideas con otra voz. Esta skill trae las
dudas de fuera.

Herramienta, en esta carpeta:

```bash
python3 "${CLAUDE_SKILL_DIR}/objeciones.py" validar panel/objeciones.json
python3 "${CLAUDE_SKILL_DIR}/objeciones.py" volcar panel/objeciones.json --cliente panel/cliente.json
```

## Las reglas

- **Solo fuentes públicas y cada dato con su enlace.** Webs, páginas de precios,
  fichas de Google Maps, tiendas de apps, sitios de reseñas, foros, noticias. Si no
  puedes abrir una fuente, dilo. Nunca inventes un competidor, un precio, una nota
  ni una reseña.
- **Lee como leería una persona.** Respeta las condiciones de cada sitio.
- **Las citas van literales**, cortas (menos de 15 palabras) y con su enlace.
- **Lo que no sale de una fuente es una suposición** y se marca como tal. Una
  suposición no es mala; lo malo es no saber que lo es.

## Paso 1: lo que el usuario ya sabe

Pregúntale qué le dicen los clientes cuando no compran. Si lo ha oído varias veces,
es `dato-propio` (pon en `origen` de dónde sale: «llamadas de venta», «DMs de
octubre»). Si son entrevistas, `entrevista`. Si es lo que él cree, `suposicion`.

## Paso 2: quién más vende esto

De `panel/oferta.md`, busca de 5 a 10 alternativas: competidores directos, otra
forma de resolver lo mismo y lo que hace la gente sin contratar a nadie (hacerlo
uno mismo, no hacerlo). Para un negocio local, busca en el mapa de esa zona; para
uno online, busca como buscaría el comprador.

## Paso 3: lee las reseñas malas

De los 3 a 5 con más reseñas, lee primero las de 1 a 3 estrellas y luego las de 4
que dicen «me gusta, pero...». Agrupa las quejas por tema, cuenta cuántas veces
aparece cada una y quédate con una o dos citas literales con su enlace.

## Paso 4: escribe y valida

`panel/objeciones.json` (forma: `objeciones.ejemplo.json` en esta carpeta):

```json
{"objeciones": [
  {"texto": "la duda, como la diría el comprador", "fuente": "reseña",
   "url": "https://...", "cita": "frase literal corta", "veces": 7}
]}
```

`fuente`: `reseña`, `entrevista`, `encuesta`, `dato-propio` o `suposicion`.
`veces` es cuántas veces la has visto: el panel reparte las dudas con ese peso.

Pasa `validar`. Descarta lo que marque. Si más de la mitad son suposiciones, dilo
al usuario antes de seguir: el panel valdrá poco.

Escribe también `panel/objeciones.md` para leer: las quejas ordenadas por
frecuencia con sus enlaces, qué hace mal todo el mundo (el hueco) y qué parte de la
lista es real y qué parte supuesta.

## Paso 5: vuélcalas en el cliente

Si ya existe `panel/cliente.json`, pasa `volcar`. Si no, `/panel-compradores` las
recoge al crear el perfil.

## Salida

`panel/objeciones.json`, `panel/objeciones.md`. Siguiente: `/panel-compradores`.
