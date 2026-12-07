---
name: panel-informe
description: >-
  El informe visual de la evaluación: un dashboard interactivo y un PDF con
  semáforo, señales calculadas, embudo, rango de precio, objeciones del mercado,
  cambios por orden y el test con gente real, hechos los dos del mismo archivo de
  datos. Cada afirmación lleva una etiqueta que dice si es un dato, un cálculo,
  algo simulado, un supuesto o algo sin verificar. Úsala cuando el usuario diga
  «hazme el informe», «el PDF», «el dashboard», «enséñamelo con gráficas»,
  «algo que pueda enseñar al cliente» o al terminar una evaluación.
argument-hint: "[--pdf]"
---

# panel-informe

Todo lo que han dejado las otras skills en `panel/`, en dos formatos: uno para
mirar y tocar, otro para entregar.

```bash
python3 "${CLAUDE_SKILL_DIR}/informe.py" --dir panel --pdf
```

Escribe en `panel/informe/`:

- `datos.json`: todo junto. Es la única fuente del dashboard y del PDF.
- `dashboard.html`: una sola página, sin nada de fuera. Modo claro y oscuro,
  gráficas con detalle al tocar, y los compradores uno por uno con filtros.
- `informe.html` e `informe.pdf`: el documento, en A4. El PDF necesita Chrome o
  Chromium; si no hay, abre `informe.html` e imprime a PDF.

## Antes de generarlo: `panel/hallazgos.json`

Es lo único que escribes tú. El resto lo calculan los scripts.

```json
{
  "titulo": "nombre del proyecto",
  "subtitulo": "qué es este informe, en una línea",
  "para_quien": "el cliente del proyecto",
  "en_una_frase": "lo que ha salido, sin adjetivos",
  "cambios": [{"titulo": "", "por_que": "", "evidencia": "", "tipo": "simulado", "pregunta": "", "instruccion": ""}],
  "avisos": [{"titulo": "", "detalle": "", "tipo": "dato", "fuente": "https://...", "instruccion": ""}],
  "comparacion_texto": "si hay segunda ronda: qué se cambió y quién lo decidió",
  "test_real": {"nombre": "", "como": "", "numero": "", "despues": ""},
  "siguiente": "el siguiente paso del análisis"
}
```

Las reglas:

- **Cada cambio y cada aviso lleva su `tipo`**: `dato` (con `fuente`), `calculo`
  (aritmética con cifras del proyecto), `simulado` (lo dice el panel), `supuesto`
  (no estaba escrito y lo has supuesto) o `sin-verificar`. Si dudas entre dos,
  pon el más débil.
- **La evidencia de un cambio son números contados**, no impresiones: «14 de 20
  dicen…». Cuéntalos en `resultados.json` antes de escribirlos.
- Como mucho cinco cambios, por orden de lo que más mueve.
- **El número que decide** del test se escribe antes de hacer el test.
- Lo que hayas supuesto para poder probar (una página que no existía, un precio,
  un canal) va en un aviso de tipo `supuesto`. Siempre.

## El prompt de corrección

Si un cambio lleva `pregunta`, es una decisión del dueño (un precio, qué se puede
enseñar hoy, qué canal): el prompt se la pregunta antes de tocar nada y prohíbe
inventarla. Si lleva `instruccion`, es lo que tiene que hacer la IA. Los avisos
con `instruccion` entran como correcciones de texto. El informe escribe el
prompt en `prompt-correccion.md`, en el dashboard (con botón de copiar) y en el
PDF. El prompt pide de vuelta la campaña en el formato de `campana.json`, para
pasarla otra vez por `/panel-embudo` y comparar.

Si hay dos rondas de embudo comparadas, el informe añade la sección «Antes y
después». El diagnóstico (semáforo, señales) sigue siendo el de la ronda que
tiene el panel de compra.

## El semáforo

Lo calcula `informe.py`, no lo escribes tú. Cuenta cuántas señales no pasan:
ninguna, «Listo para un test real»; una o dos, «Ajustar antes de gastar»; tres o
más, «No lanzar así». Los listones son reglas prácticas y se cambian con
`--min-compra`, `--min-registro` y `--min-evidencia`; si los cambias, di por qué.

No hay nota del 0 al 10. Un número así sin una rúbrica fija y sin casos reales
detrás es precisión falsa.

## Después de generarlo

Ábrelo y míralo antes de entregarlo: que no se corte ninguna gráfica, que el PDF
no tenga páginas medio vacías y que cada cifra del texto coincida con
`datos.json`. Si el usuario quiere enseñarlo, publica `dashboard.html` como
artefacto y entrégale el PDF.

## Reglas

- Nunca «rentable», «validado» ni «funciona». Lo máximo es «Listo para un test real».
- Las citas del panel son investigación. No se usan como testimonios.
- No es asesoramiento financiero, legal ni fiscal.
