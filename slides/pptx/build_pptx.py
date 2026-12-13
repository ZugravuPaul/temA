"""
Generează prezentarea PowerPoint „Securitatea testării API-urilor web”.

    python build_pptx.py iesire.pptx

Design simplu: text negru pe fundal alb, Calibri pentru text și Courier New pentru cod.
Notițele pentru vorbitor sunt incluse la fiecare slide (Presenter View în PowerPoint).
"""

import sys

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

BLACK = "000000"
GRAY = "595959"
CODE_BG = "F2F2F2"
LINE = "A6A6A6"
FONT = "Calibri"
MONO = "Courier New"

W, H = 13.333, 7.5
M = 0.75
CW = W - 2 * M
BODY_TOP = 1.55

prs = Presentation()
prs.slide_width = Inches(W)
prs.slide_height = Inches(H)
BLANK = prs.slide_layouts[6]
COUNT = [0]


def rgb(h):
    return RGBColor.from_string(h)


def run(par, txt, size, color=BLACK, bold=False, font=FONT, italic=False):
    r = par.add_run()
    r.text = txt
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.italic = italic
    r.font.name = font
    r.font.color.rgb = rgb(color)
    return r


def text(s, x, y, w, h, paras, size=20, color=BLACK, bold=False, font=FONT, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, after=0, line=None):
    """paras: str | listă; paragraf: str | listă de run-uri | dict(runs=..., level=0|1, bullet=True);
    run: str | (text, {bold, color, font, size, italic})."""
    box = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    if isinstance(paras, str):
        paras = [paras]
    for i, p in enumerate(paras):
        par = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        par.alignment = align
        par.space_after = Pt(after)
        if line:
            par.line_spacing = line
        level, bullet, psize = 0, False, size
        if isinstance(p, dict):
            level, bullet = p.get("level", 0), p.get("bullet", True)
            psize = p.get("size", size - 2 * level)
            p = p["runs"]
        if isinstance(p, str):
            p = [p]
        if bullet:
            pPr = par._p.get_or_add_pPr()
            indent = 0.3 + 0.4 * level
            pPr.set("marL", str(Emu(Inches(indent))))
            pPr.set("indent", str(-Emu(Inches(0.28))))
            etree.SubElement(pPr, qn("a:buChar")).set("char", "•" if level == 0 else "–")
        for r in p:
            t, o = (r, {}) if isinstance(r, str) else r
            run(par, t, o.get("size", psize), o.get("color", color), o.get("bold", bold), o.get("font", font),
                o.get("italic", False))
    return box


def B(*runs, level=0, size=None):
    """Paragraf cu buline."""
    d = {"runs": list(runs), "level": level}
    if size:
        d["size"] = size
    return d


def code(s, x, y, w, h, lines, size=15):
    rect = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    rect.fill.solid()
    rect.fill.fore_color.rgb = rgb(CODE_BG)
    rect.line.fill.background()
    style = rect._element.find(qn("p:style"))       # fără stilul temei => fără umbră
    if style is not None:
        rect._element.remove(style)
    rect.name = "Cod"
    text(s, x + 0.2, y + 0.12, w - 0.4, h - 0.24, lines, size=size, font=MONO, line=1.1)


def slide(title, notes, part=None):
    s = prs.slides.add_slide(BLANK)
    COUNT[0] += 1
    if title:
        text(s, M, 0.5, CW, 0.8, title, size=34, bold=True)
    if part:
        text(s, M, 7.0, CW - 1, 0.3, part, size=11, color=GRAY)
        text(s, W - M - 1, 7.0, 1, 0.3, str(COUNT[0]), size=11, color=GRAY, align=PP_ALIGN.RIGHT)
    s.notes_slide.notes_text_frame.text = notes
    return s


def _ln(tag, color, width):
    el = etree.Element(qn(tag), w=str(width))
    if color:
        fill = etree.SubElement(el, qn("a:solidFill"))
        etree.SubElement(fill, qn("a:srgbClr"), val=color)
    else:
        etree.SubElement(el, qn("a:noFill"))
    return el


def table(s, x, y, widths, rows, size=16, row_h=0.42):
    shape = s.shapes.add_table(len(rows), len(widths), Inches(x), Inches(y), Inches(sum(widths)),
                               Inches(row_h * len(rows)))
    tbl = shape.table
    tblPr = tbl._tbl.tblPr
    tblPr.set("firstRow", "0")
    tblPr.set("bandRow", "0")
    style = tblPr.find(qn("a:tableStyleId"))
    if style is not None:
        style.text = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"   # „No Style, No Grid”
    for j, wd in enumerate(widths):
        tbl.columns[j].width = Inches(wd)
    for i, row in enumerate(rows):
        tbl.rows[i].height = Inches(row_h)
        for j, val in enumerate(row):
            c = tbl.cell(i, j)
            c.margin_left, c.margin_right = Inches(0.08), Inches(0.08)
            c.margin_top = c.margin_bottom = Inches(0.03)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            par = c.text_frame.paragraphs[0]
            t, o = (val, {}) if isinstance(val, str) else val
            run(par, t, o.get("size", size), BLACK, i == 0 or o.get("bold", False), o.get("font", FONT))
            tcPr = c._tc.get_or_add_tcPr()
            top = _ln("a:lnT", BLACK, 19050) if i == 0 else _ln("a:lnT", None, 0)
            bottom = _ln("a:lnB", BLACK if i in (0, len(rows) - 1) else LINE, 19050 if i in (0, len(rows) - 1) else 9525)
            for k, el in enumerate([_ln("a:lnL", None, 0), _ln("a:lnR", None, 0), top, bottom]):
                tcPr.insert(k, el)
    return shape


P1 = "Partea 1 · Contextul și controlul accesului"
P2 = "Partea 2 · Alte vulnerabilități frecvente"
P3 = "Partea 3 · Cum testăm în practică"
MONO_RUN = {"font": MONO, "size": 17}

# 1 ---------------------------------------------------------------- titlu
s = slide(None, "Bun venit. Vorbim despre securitatea API-urilor web și despre cum le testăm. Prezentarea are trei "
          "părți: contextul și controlul accesului, alte vulnerabilități frecvente, apoi testarea în practică, cu un "
          "demo pe care îl rulăm live.")
text(s, M, 2.3, CW, 1.2, "Securitatea testării API-urilor web", size=44, bold=True, align=PP_ALIGN.CENTER)
text(s, M, 3.5, CW, 0.6, "OWASP API Security Top 10 (2023) și testarea în practică", size=22, color=GRAY,
     align=PP_ALIGN.CENTER)
text(s, M, 5.3, CW, 1.0, ["[Nume membri echipă]", "[Materie · Grupă · 2026]"], size=18, color=GRAY,
     align=PP_ALIGN.CENTER, after=4)

# 2 ---------------------------------------------------------------- structură
s = slide("Structura prezentării",
          "Fiecare parte e prezentată de un alt membru al echipei. Folosim lista OWASP API Security Top 10 din 2023 "
          "ca reper pentru toată prezentarea.", part="Securitatea testării API-urilor web")
text(s, M, BODY_TOP, CW, 4.8, [
    {"runs": [("1. Contextul și controlul accesului", {"bold": True})], "bullet": False},
    B("Ce este un Web API, OWASP API Top 10, autentificare, BOLA și BFLA", level=1),
    {"runs": [("2. Alte vulnerabilități frecvente", {"bold": True})], "bullet": False},
    B("Injection, mass assignment, consum de resurse, SSRF, configurare și inventar", level=1),
    {"runs": [("3. Cum testăm în practică", {"bold": True})], "bullet": False},
    B("Metode și unelte, pe scurt, apoi demo live și rezultatele", level=1),
], size=24, after=10)

# ================================================================== PARTEA 1
s = slide("Ce este un Web API și de ce e o țintă",
          "Un Web API e interfața prin care programele vorbesc între ele: aplicația mobilă, frontend-ul, partenerii. "
          "REST e cel mai răspândit; GraphQL dă clientului putere mare asupra interogării, ceea ce e și un risc; gRPC "
          "apare mai ales intern, între microservicii. Ideea cheie: interfața grafică nu e un control de securitate. "
          "Atacatorul vorbește direct cu API-ul, de exemplu din Postman sau Burp, și poate trimite orice.", part=P1)
text(s, M, BODY_TOP, CW, 5.2, [
    B("Web API: interfața prin care aplicațiile comunică prin HTTP (frontend, aplicații mobile, parteneri, "
      "microservicii)"),
    B(("REST", {"bold": True}), ": resurse și verbe HTTP, de obicei JSON (", ("GET /users/42/orders", MONO_RUN), ")",
      level=1),
    B(("GraphQL", {"bold": True}), ": un singur endpoint, clientul alege câmpurile și nivelurile", level=1),
    B(("gRPC", {"bold": True}), ": apeluri binare (Protobuf peste HTTP/2), mai ales între servicii interne",
      level=1),
    B("De ce e o țintă:"),
    B("expune direct logica aplicației și datele", level=1),
    B("fiecare endpoint, parametru și câmp JSON este un punct de intrare: suprafață de atac mare", level=1),
    B("interfața grafică nu protejează nimic, atacatorul trimite request-uri direct", level=1),
], size=22, after=8)

s = slide("OWASP API Security Top 10 (2023)",
          "Aceasta e lista după care ne ghidăm. Primele cinci categorii sunt despre cine are voie să facă ce: "
          "autentificare și autorizare. Injection nu mai e o categorie separată în ediția 2023 a listei pentru API-uri; "
          "apare în OWASP Top 10 general (A03) și e legată de API8 și API10. În restul prezentării trecem prin "
          "categoriile cele mai importante.", part=P1)
rows = [("Cod", "Categorie")] + [
    (("API1", {"bold": True}), "Broken Object Level Authorization (BOLA)"),
    (("API2", {"bold": True}), "Broken Authentication"),
    (("API3", {"bold": True}), "Broken Object Property Level Authorization (BOPLA)"),
    (("API4", {"bold": True}), "Unrestricted Resource Consumption"),
    (("API5", {"bold": True}), "Broken Function Level Authorization (BFLA)"),
    (("API6", {"bold": True}), "Unrestricted Access to Sensitive Business Flows"),
    (("API7", {"bold": True}), "Server Side Request Forgery (SSRF)"),
    (("API8", {"bold": True}), "Security Misconfiguration"),
    (("API9", {"bold": True}), "Improper Inventory Management"),
    (("API10", {"bold": True}), "Unsafe Consumption of APIs"),
]
table(s, M, BODY_TOP, [1.4, 8.6], rows, size=17, row_h=0.43)
text(s, M, 6.45, CW, 0.4, "Sursa: OWASP API Security Project, ediția 2023 (owasp.org/API-Security)", size=13,
     color=GRAY)

s = slide("Autentificare defectuoasă (API2)",
          "Autentificarea răspunde la întrebarea „cine ești”. Greșeli clasice: secret JWT slab, pe care îl spargem "
          "offline cu un dicționar și apoi ne semnăm singuri un token de admin; servere care acceptă token-uri cu "
          "algoritmul none, adică nesemnate; token-uri fără expirare; login fără limită de încercări; și chei de API "
          "puse în codul frontend sau urcate pe GitHub. Toate apar în laboratorul nostru.", part=P1)
text(s, M, BODY_TOP, CW, 3.6, [
    B(("Token-uri JWT slabe: ", {"bold": True}), "secretul „secret123” se sparge offline cu un dicționar, apoi "
      "atacatorul semnează singur un token de admin"),
    B(("Token-uri nevalidate: ", {"bold": True}), "serverul acceptă ", ('"alg": "none"', MONO_RUN),
      ", adică token-uri fără semnătură"),
    B(("Lipsa expirării: ", {"bold": True}), "un token furat rămâne valabil pentru totdeauna"),
    B(("Brute force pe login: ", {"bold": True}), "fără limită de încercări, parolele slabe cad repede"),
    B(("API keys expuse: ", {"bold": True}), "în codul JavaScript al frontend-ului sau în repository"),
], size=21, after=9)
text(s, M, 4.75, CW, 0.4, "Verificare corectă:", size=18, bold=True)
code(s, M, 5.2, CW, 0.6, ['jwt.decode(token, SECRET, algorithms=["HS256"], options={"require": ["exp"]})'], size=16)

s = slide("Autorizare: BOLA și BFLA (API1, API5)",
          "Autorizarea răspunde la „ce ai voie să faci”. BOLA: sunt logat ca utilizatorul 123, cer comenzile lui 124 "
          "și le primesc. Token-ul e valid, deci autentificarea e în regulă, dar nimeni nu verifică dacă obiectul e "
          "al meu. BFLA e același lucru la nivel de funcție: un endpoint de admin la care uită cineva verificarea de "
          "rol. Sunt cele mai frecvente vulnerabilități la API-uri și le vom arăta în demo.", part=P1)
half = (CW - 0.5) / 2
x2 = M + half + 0.5
text(s, M, BODY_TOP, half, 0.5, "BOLA: la nivel de obiect", size=22, bold=True)
text(s, M, BODY_TOP + 0.55, half, 0.9, "Schimbi ID-ul din URL și vezi datele altcuiva.", size=19)
code(s, M, BODY_TOP + 1.35, half, 1.0, ["GET /users/123/orders  → ale mele", "GET /users/124/orders  → ale altcuiva"],
     size=15)
text(s, x2, BODY_TOP, half, 0.5, "BFLA: la nivel de funcție", size=22, bold=True)
text(s, x2, BODY_TOP + 0.55, half, 0.9, "Un utilizator obișnuit apelează un endpoint de admin.", size=19)
code(s, x2, BODY_TOP + 1.35, half, 1.0, ["GET /admin/users         → 403", "GET /admin/users/export  → 200"],
     size=15)
text(s, M, 4.45, CW, 2.2, [
    B("Token-ul este valid, deci autentificarea e corectă; lipsește verificarea de autorizare"),
    B("Sunt cele mai frecvente vulnerabilități la API-uri; scanerele automate le ratează (răspunsul e 200 OK)"),
    B(("Soluție: ", {"bold": True}), "pe server, la fiecare request, verificăm proprietarul obiectului și rolul "
      "utilizatorului"),
], size=19, after=8)

# ================================================================== PARTEA 2
s = slide("Injection și validarea input-ului",
          "Injection apare când datele de la client sunt lipite direct într-o comandă interpretată: SQL, o interogare "
          "NoSQL sau o comandă de sistem. În SQL injection, un apostrof închide șirul și restul devine cod SQL. La "
          "NoSQL, de exemplu MongoDB, trimitem un operator în loc de valoare. La command injection, punct și virgulă "
          "ne lasă să rulăm altă comandă. Soluția: separăm codul de date și validăm strict input-ul.", part=P2)
items = [
    ("SQL injection (parametru):", ["GET /products/search?q=x' UNION SELECT username, password FROM users--"]),
    ("NoSQL injection (body JSON):", ['{"username": "admin", "password": {"$ne": ""}}']),
    ("Command injection:", ['{"host": "127.0.0.1; cat /etc/passwd"}']),
]
y = BODY_TOP
for label, ln in items:
    text(s, M, y, CW, 0.4, label, size=19, bold=True)
    code(s, M, y + 0.45, CW, 0.6, ln, size=15)
    y += 1.3
text(s, M, y + 0.05, CW, 0.9, [[("Soluție: ", {"bold": True}),
                                "interogări parametrizate, fără shell, validarea tipului și formatului fiecărui "
                                "câmp (allowlist), limite de lungime."]], size=19)

s = slide("Mass assignment și expunerea excesivă de date (API3)",
          "BOPLA are două fețe. La scriere: mass assignment, trimit un câmp pe care nu ar trebui să-l pot seta, ca "
          "isAdmin, iar serverul îl salvează. La citire: API-ul returnează mai multe câmpuri decât îi trebuie "
          "clientului și se bazează pe frontend să le ascundă. Soluția e o listă explicită de câmpuri acceptate și "
          "una de câmpuri returnate.", part=P2)
text(s, M, BODY_TOP, half, 0.5, "Mass assignment", size=22, bold=True)
text(s, M, BODY_TOP + 0.55, half, 0.9, "Clientul trimite un câmp în plus, iar serverul îl salvează.", size=19)
code(s, M, BODY_TOP + 1.4, half, 1.75,
     ["PUT /api/users/me", "{", '  "email": "eu@exemplu.ro",', '  "isAdmin": true', "}"], size=15)
text(s, x2, BODY_TOP, half, 0.5, "Expunere excesivă de date", size=22, bold=True)
text(s, x2, BODY_TOP + 0.55, half, 0.9, "API-ul returnează mai mult decât afișează aplicația.", size=19)
code(s, x2, BODY_TOP + 1.4, half, 1.75,
     ["GET /api/users/124", '{ "name": "Bob",', '  "password_hash": "0571...",', '  "api_key": "uk_..." }'], size=15)
text(s, M, 4.95, CW, 1.2, [[("Soluție: ", {"bold": True}),
                           "modele explicite pentru intrare (câmpurile necunoscute sunt respinse) și pentru ieșire "
                           "(doar câmpurile de care clientul are nevoie)."]], size=19)

s = slide("Consum nelimitat de resurse și SSRF (API4, API7)",
          "Orice parametru care controlează cât lucrează serverul trebuie limitat: numărul de request-uri, mărimea "
          "paginii, adâncimea unui query GraphQL. Altfel avem denial of service ieftin sau facturi mari în cloud. "
          "SSRF: serverul face un request la un URL primit de la utilizator, din interiorul rețelei, deci poate ajunge "
          "la servicii interne sau la metadatele cloud.", part=P2)
text(s, M, BODY_TOP, CW, 2.6, [
    B(("Consum nelimitat de resurse", {"bold": True})),
    B("lipsa rate limiting-ului: brute force, denial of service, costuri", level=1),
    B("paginare fără limită: ", ("?limit=1000000", MONO_RUN), " întoarce tot tabelul", level=1),
    B("query-uri GraphQL foarte adânci:", level=1),
], size=21, after=6)
code(s, M + 0.7, 3.4, CW - 0.7, 0.55, ["{ users { orders { owner { orders { owner { ... } } } } } }"], size=15)
text(s, M, 4.2, CW, 1.2, [
    B(("SSRF: serverul accesează un URL trimis de utilizator", {"bold": True})),
    B(('{"url": "http://169.254.169.254/latest/meta-data/"}', {"font": MONO, "size": 16}),
      "  → date interne / cloud", level=1),
], size=21, after=6)
text(s, M, 5.4, CW, 0.8, [[("Soluție: ", {"bold": True}),
                            "rate limiting, limită maximă de paginare și de adâncime; pentru SSRF, doar destinații "
                            "permise (fără IP-uri interne)."]], size=19)

s = slide("Configurare greșită și inventar (API8, API9)",
          "Configurarea greșită ține de setări: CORS deschis permite unui site străin să citească răspunsurile cu "
          "sesiunea victimei; erorile detaliate îi dau atacatorului harta internă a aplicației; fără HTTPS, token-urile "
          "circulă în clar. La inventar, problema e ce am uitat: o versiune veche a API-ului lăsată pornită, fără "
          "verificările noi, și endpoint-uri nedocumentate, de exemplu de debug.", part=P2)
text(s, M, BODY_TOP, half, 0.5, "Configurare greșită", size=22, bold=True)
text(s, M, BODY_TOP + 0.6, half, 3.6, [
    B("CORS permisiv: orice origine, cu credentials"),
    B("Mesaje de eroare prea detaliate: stack trace, interogarea SQL, versiuni"),
    B("Lipsa HTTPS"),
    B("Header-e de securitate lipsă"),
], size=19, after=8)
text(s, x2, BODY_TOP, half, 0.5, "Inventar", size=22, bold=True)
text(s, x2, BODY_TOP + 0.6, half, 3.6, [
    B("Versiuni vechi uitate active, de exemplu ", ("/api/v1/", {"font": MONO, "size": 16}),
      ", fără verificările noi"),
    B("Endpoint-uri nedocumentate (debug, intern) care nu apar în OpenAPI"),
    B("Documentația nu reflectă ce rulează în producție"),
], size=19, after=8)
text(s, M, 4.85, CW, 1.0, [[("Soluție: ", {"bold": True}),
                           "CORS doar pentru originile cunoscute, mesaje de eroare generice, HTTPS, inventar al "
                           "tuturor endpoint-urilor și retragerea versiunilor vechi."]], size=19)

# ================================================================== PARTEA 3
s = slide("Cum testăm, pe scurt",
          "Nicio metodă nu ajunge singură. Testarea automată e bună la acoperire și la regresii, dar BOLA arată ca un "
          "request perfect valid care întoarce 200, deci un scanner nu știe că datele nu sunt ale noastre. Pentru asta "
          "e nevoie de testare manuală cu cel puțin două conturi. Dacă avem specificația OpenAPI, avem lista completă "
          "de endpoint-uri, deci testele automate se pot genera din ea.", part=P3)
text(s, M, BODY_TOP, half, 0.5, "Metode", size=22, bold=True)
text(s, M, BODY_TOP + 0.6, half, 3.8, [
    B(("Manual (pentest): ", {"bold": True}), "logică de business, BOLA, BFLA"),
    B(("SAST: ", {"bold": True}), "analiza codului sursă"),
    B(("DAST: ", {"bold": True}), "atacuri pe aplicația pornită"),
    B(("Fuzzing: ", {"bold": True}), "mii de input-uri generate automat"),
], size=19, after=8)
text(s, x2, BODY_TOP, half, 0.5, "Unelte", size=22, bold=True)
text(s, x2, BODY_TOP + 0.6, half, 3.8, [
    B(("Postman: ", {"bold": True}), "explorarea API-ului"),
    B(("Burp Suite, OWASP ZAP: ", {"bold": True}), "interceptare și scanare"),
    B(("Schemathesis, RESTler: ", {"bold": True}), "fuzzing pornind de la specificația OpenAPI/Swagger"),
], size=19, after=8)
text(s, M, 4.75, CW, 1.0, "Specificația OpenAPI conține toate endpoint-urile și tipurile de date, deci din ea se pot "
     "genera teste automat. Ce nu e în specificație nu este testat.", size=19)

s = slide("Demo",
          "Aici rulăm demo-ul live. Pornim laboratorul cu docker compose up. Unu: în Burp, logați ca alice, cerem "
          "/api/v2/users/1/orders, trimitem request-ul în Repeater și schimbăm 1 în 2: primim comenzile lui bob. "
          "Același request pe portul 8001 dă 403. Doi: interceptăm înregistrarea unui cont nou și adăugăm "
          "\"role\": \"admin\"; contul devine admin, iar pe 8001 primim 422. Trei: rulăm docker compose run attacker, "
          "care face toate cele 22 de atacuri pe ambele variante. Pașii detaliați sunt în docs/DEMO.md.", part=P3)
text(s, M, BODY_TOP, CW, 2.0, [
    B("Laborator propriu: un API scris în Python (FastAPI), rulat în Docker"),
    B("Același API pornit de două ori: vulnerabil (", ("localhost:8000", MONO_RUN), ") și reparat (",
      ("localhost:8001", MONO_RUN), ")"),
], size=21, after=8)
text(s, M, 3.0, CW, 0.5, "Ce arătăm:", size=21, bold=True)
text(s, M, 3.5, CW, 1.6, [
    {"runs": ["1.  BOLA găsit cu Burp Suite: schimbăm ID-ul din URL"], "bullet": False},
    {"runs": ['2.  Mass assignment: adăugăm "role": "admin" la înregistrare'], "bullet": False},
    {"runs": ["3.  Cele 22 de atacuri automate, pe ambele variante"], "bullet": False},
], size=21, after=6)
code(s, M, 5.35, 7.0, 0.95, ["docker compose up -d --build", "docker compose run --rm attacker"], size=16)

s = slide("Rezultate",
          "Rezultatele laboratorului. Același script de atac, pe același cod: pe varianta vulnerabilă toate cele 22 de "
          "atacuri reușesc, pe cea reparată toate sunt blocate. Fuzzing-ul cu Schemathesis a găsit 4 endpoint-uri care "
          "dau erori 500, inclusiv SQL injection-ul, iar pe varianta reparată niciunul. Important: niciun scaner "
          "automat nu a găsit BOLA, BFLA, mass assignment sau SSRF, pentru că acestea răspund cu 200 OK.", part=P3)
table(s, M, BODY_TOP, [4.3, 3.7, 3.73], [
    ("Test", "API vulnerabil", "API reparat"),
    ("22 de atacuri (scripturi Python)", "22 reușite", "22 blocate"),
    ("Schemathesis (fuzzing din OpenAPI)", "4 endpoint-uri cu erori 500", "0 erori din 1.302 request-uri"),
    ("OWASP ZAP (scanare automată)", "SQL injection, header-e lipsă", "nu am rulat"),
], size=18, row_h=0.6)
text(s, M, 4.3, CW, 2.3, [
    B("Scanerele automate nu au găsit BOLA, BFLA, mass assignment sau SSRF: toate răspund cu 200 OK"),
    B("Testarea manuală, cu cel puțin două conturi, rămâne necesară"),
], size=20, after=10)

s = slide("Concluzii",
          "Patru idei de reținut: autorizarea se verifică pe server la fiecare request; tot ce intră și iese din API "
          "trece prin liste explicite de câmpuri; orice resursă are o limită; iar testarea automată se combină cu cea "
          "manuală.", part="Securitatea testării API-urilor web")
text(s, M, BODY_TOP, CW, 4.8, [
    B("Autorizarea se verifică pe server, pentru fiecare obiect și fiecare funcție"),
    B("Input și output validate cu liste explicite de câmpuri; fără concatenare în SQL sau shell"),
    B("Limite pentru tot ce consumă resurse: request-uri, paginare, adâncime GraphQL"),
    B("Testare automată (fuzzing, DAST) pentru acoperire, plus testare manuală pentru logică și autorizare"),
], size=23, after=14)

s = slide(None, "Mulțumim. Laboratorul pornește cu două comenzi Docker; README-ul explică fiecare vulnerabilitate.")
text(s, M, 2.6, CW, 1.0, "Întrebări?", size=48, bold=True, align=PP_ALIGN.CENTER)
text(s, M, 3.8, CW, 0.6, "Mulțumim!", size=24, color=GRAY, align=PP_ALIGN.CENTER)
text(s, M, 5.6, CW, 0.5, "Cod și laborator: [link repository]", size=16, color=GRAY, align=PP_ALIGN.CENTER)

prs.core_properties.title = "Securitatea testării API-urilor web"
out = sys.argv[1] if len(sys.argv) > 1 else "Securitatea-testarii-API-urilor-web.pptx"
prs.save(out)
print(f"Salvat: {out} ({len(prs.slides)} slide-uri)")
