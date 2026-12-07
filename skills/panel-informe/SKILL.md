---
name: panel-informe
description: >-
  El informe visual de la evaluación: un PDF que se entiende en un segundo
  (semáforo general, nota de 0 a 100 entre una oferta mala y una buena de
  control, un semáforo por apartado con su solidez) seguido del desarrollo y del
  prompt de corrección, y un dashboard con mesa de mezclas (faders de presupuesto,
  CPM, CTR, conversión, cierre, precio y bajas con medias de mercado y fuentes).
  Úsala cuando el usuario diga «hazme el informe», «el PDF», «el dashboard»,
  «los faders», «algo que pueda enseñar al cliente» o al terminar una evaluación.
argument-hint: "[--pdf]"
---

# panel-informe

```bash
python3 "${CLAUDE_SKILL_DIR}/informe.py" --dir panel --pdf
```

Necesita lo que deja `/panel-embudo` con el instrumento `texto-rubrica-v1`: la
ronda principal, la repetición A/A (otra ronda con la misma campaña) y los
controles en `panel/controles/positivo` y `panel/controles/negativo`, ya
clasificados. Rechaza rondas del instrumento antiguo.

Escribe en `panel/informe/`: `datos.json` (la única fuente), `dashboard.html`,
`informe.html`, `informe.pdf` (con Chrome o Chromium) y `prompt-correccion.md`.

## Lo que calcula solo

- **La nota de 0 a 100** de cada paso: dónde cae la campaña entre la oferta mala
  (0) y la buena (100) de control. La global es la media. La repetición da la
  misma cuenta con la ronda A/A: es el margen de ruido, y se enseña.
- **Semáforos por apartado**: verde desde 66, ámbar desde 33, rojo por debajo.
  Más «El precio» (rojo si la campaña no lo enseña) y «Las cuentas» (rojo si el
  objetivo no cabe en el presupuesto o si el plan supone que se apunta más del
  12 % de quien llega a la página).
- **Solidez**: «firme» (cuentas y datos), «probable» (panel con textos literales),
  «por probar» (panel sobre un paso que escribimos nosotros, los `supuestos`).
- **Fiabilidad**: en cuántos pasos separa la buena de la mala, cuánto se mueve la
  repetición, el acuerdo entre evaluadores y la prueba de los signos.
- **Temas**: «sale solo», «reacción a la campaña» o «lo pusimos nosotros».
- **Escenarios**: lo que supone el plan, las medias del mercado y un objetivo
  corregido, con la misma fórmula que los faders.

## Las medias de mercado: `medias.json`

Cada fader tiene su media, su rango publicado, su tipo (`dato`, `supuesto`,
`simulado`) y sus fuentes. Donde no hay una media fiable (contestan al equipo,
aceptan la demo) es un supuesto y lo dice. Revísalas cada seis meses y cámbialas
por las del mercado del cliente (EE. UU. hispano, LatAm) cuando toque.

## Lo que escribes tú: `panel/hallazgos.json`

```json
{
  "titulo": "", "subtitulo": "", "para_quien": "", "en_una_frase": "",
  "firma": {"nombre": "quién firma el informe", "contacto": "web o email"},
  "cambios": [{"titulo": "", "paso": "clic|registro|contacto|llamada|pago|cuentas", "solidez": "firme|probable|por-probar",
               "tipo": "dato|calculo|simulado|supuesto|sin-verificar", "por_que": "", "evidencia": "", "gana": "",
               "pregunta": "decisión del dueño", "instruccion": "lo que hace la IA"}],
  "descartados": [{"tema": "", "por_que": "por qué no es hallazgo"}],
  "avisos": [{"titulo": "", "detalle": "", "tipo": "dato", "fuente": "https://...", "instruccion": ""}],
  "test_real": {"nombre": "", "como": "", "numero": "", "despues": ""},
  "siguiente": ""
}
```

- Como mucho cinco cambios, por orden de lo que más mueve. La evidencia son
  números contados en `datos.json`, no impresiones.
- Un tema que solo nombran los que lo traían en la ficha va en `descartados`,
  nunca en `cambios`.
- La fecha o norma que pueda cambiar (Verifactu, factura electrónica) se escribe
  con lo que está en vigor y lo anunciado, y con fuente.
- El número que decide el test se escribe antes de hacer el test.

## El prompt

Primero pregunta las decisiones del dueño (las `pregunta`), después aplica los
cambios y devuelve la campaña con títulos en texto llano (ANUNCIO, PÁGINA…), no
en JSON: lo pega alguien que no es técnico. Termina diciendo que se devuelva a
quien firma el informe para la segunda ronda.

## Antes de entregar

Mira el PDF página a página (`pdftoppm`): la primera página tiene que contarlo
todo; ninguna página medio vacía; ninguna etiqueta cortada. Comprueba que cada
cifra del texto de `hallazgos.json` coincide con `datos.json`. Publica
`dashboard.html` como artefacto y entrega el PDF.

## Reglas

- Nunca «rentable», «validado» ni «funciona». Lo máximo es «Listo para un test con dinero real».
- Las citas del panel son investigación. No se usan como testimonios.
- No es asesoramiento financiero, legal ni fiscal.

## Antes y después (opcional)

Si existe `panel/antes_despues.json`, el informe añade la página «5 · Antes y después» y la
misma sección en el dashboard. Se hace así: se escribe la campaña corregida con el prompt del
informe (marcando como supuestas las decisiones que no ha tomado el cliente), se abre una
ronda nueva con **las mismas fichas** (copiar `fichas.json` y `panel.json` de la ronda
original), se pasa por la API y se clasifica a ciegas junto con 20 compradores de la ronda
original como anclas, para comprobar que el evaluador no se ha desviado. Siempre se avisa de la
circularidad: el panel premia lo que él mismo pidió, así que confirma la dirección, no el tamaño.
Si la corrección añade una prueba gratis, el paso «paga el primer mes» cambia de sentido y se
cuenta aparte quién activaría la prueba. En CRMe costó 2,45 $.
