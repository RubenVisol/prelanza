---
name: panel-analistas
description: >-
  Cinco analistas expertos (respuesta directa, ventas, finanzas, producto SaaS y
  auditor de cumplimiento) puntúan la campaña del 0 al 10 con una rúbrica fija,
  por separado y sin ver el panel, para contrastar sus conclusiones. Úsala al
  preparar un informe, o cuando el usuario diga «analistas», «expertos», «nota
  del 0 al 10» o «segunda opinión».
---

# panel-analistas

```bash
python3 "${CLAUDE_SKILL_DIR}/analistas.py" --dir panel --veces 3
```

Necesita la API (las mismas variables que `panel-embudo/motor_api.py`). Cada analista ve
solo la oferta, el público, los textos de la campaña, el presupuesto y los precios de
`mercado.json`; nunca los resultados del panel. Contesta 3 veces por separado: la nota es la
media y el rango dice cuánto varía. Escribe `panel/analistas.json`, que `/panel-informe`
añade al PDF y al dashboard. En CRMe costó 0,43 $.

Cómo leerlo: lo valioso no es la nota sino si los analistas llegan, por su cuenta, a lo
mismo que el panel. Si un analista señala algo que el panel no vio (en CRMe, el permiso
para escribir por WhatsApp), entra como aviso «sin verificar».

El sector y el país de los analistas salen de `cliente.json`: el campo `sector` (por ejemplo,
«cursos de fotografía para aficionados») y `mercado` (por defecto, España). Si no están, se usa
el de la plantilla de `nuevo.py`; sin plantilla, «software y servicios a pymes».
