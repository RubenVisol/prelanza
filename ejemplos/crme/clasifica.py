import json, re, unicodedata
from lee import cargar
TEMAS = {
 "soporte": r"atenci[oó]n al cliente|soporte|servicio t[eé]cnico|no contestan|no responden|nadie (me )?(responde|contesta|ayuda)|chat ?bot|\bbot\b|asistencia|customer (service|support)|support|reply|replies|radio silence|persona real|real person|human",
 "fallos": r"fall|error|bug|cuelg|bloque|no funciona|no va\b|no abre|no se abre|pantalla en blanco|lent|ca[ií]d|crash|doesn.t work|not work|slow|se queda|reinici|no carga|actualizaci[oó]n|cierra|no (me )?abre|no chuta|deform|se pierde|no aparece|arregl",
 "acceso": r"no (me )?deja (entrar|acceder|registr|iniciar)|iniciar sesi[oó]n|contrase|login|log in|registr|c[oó]digo|acceder|entrar",
 "precio": r"caro|gratuit|gratis|precio|cuota|pagar|premium|plan |subida|expensive|overpriced|price|pricing|tier|cobran|€|euros?",
 "cobros": r"cobr(o|aron|an|ado)|cargo|renovaci|devoluci|darse de baja|dar de baja|eliminar la ?cuenta|\bbaja\b|prueba gratis|se acab[oó] la prueba|refund|charged|cancel|trabas",
 "funciones": r"limitad|no permite|no puedes|no se puede|falta|faltan|no tiene|carenc|incomplet|b[aá]sic|app .*web|que la web|limited|missing|can.t|cannot",
 "fiscal": r"iva|irpf|impuesto|hacienda|aeat|modelo \d|verifactu|factura electr[oó]nica|e-?factura|trimestr",
 "datos": r"banco|bancari|sincroniz|import|export|migr|excel|bank|sync",
 "comerciales": r"te llaman|llamadas|acoso|comercial|insisten|spam|publicidad",
 "confianza": r"estafa|enga[nñ]|timo|kit digital|scam|misleading|mentir|fraude",
}
def norm(s): return (s or "").lower()
def temas(t):
    t = norm(t)
    r = sorted(k for k, rx in TEMAS.items() if re.search(rx, t))
    return r or ["general"]
def de_archivo(ruta, producto, fuente):
    d = cargar(ruta); out = []
    for r in d["body"]["reviews"]:
        if r["rating"] <= 3 and len(r.get("snippet") or "") >= 12:
            out.append({"producto": producto, "fuente": fuente, "estrellas": r["rating"], "fecha": r["date"][:10],
                        "texto": r["snippet"], "temas": temas(r["snippet"]), "id": r["id"]})
    return out
