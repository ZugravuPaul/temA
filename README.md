# API Security Lab — Securitatea testării API-urilor web

Laborator reproductibil pentru prezentarea **„Securitatea testării API-urilor web”**.
Conține un API web scris în Python (FastAPI + SQLite + GraphQL) care rulează în **două moduri**:

| Serviciu     | Port (localhost) | Mod                         |
|--------------|------------------|-----------------------------|
| `api-vuln`   | `8000`           | intenționat **vulnerabil**  |
| `api-secure` | `8001`           | **reparat** (același cod, `SECURE_MODE=1`) |

Plus trei containere de testare: `attacker` (22 de PoC-uri Python), `fuzzer` (Schemathesis
din OpenAPI) și `zap` (scan OWASP ZAP, opțional).

> ⚠️ API-ul este vulnerabil intenționat (inclusiv command injection). Porturile sunt legate doar
> de `127.0.0.1`. Nu îl expuneți în rețea și nu îl rulați pe un server public.

**Prezentarea (slide-uri + notițe pentru vorbitor):**
- PowerPoint: [slides/Securitatea-testarii-API-urilor-web.pptx](slides/Securitatea-testarii-API-urilor-web.pptx)
  — regenerare: `docker compose run --rm slides-pptx` (scriptul e în `slides/pptx/build_pptx.py`;
  previzualizarea PDF/PNG apare în `slides/render/`). Închideți fișierul în PowerPoint înainte,
  altfel Windows nu permite suprascrierea; sau alegeți alt nume cu `-e PPTX_NAME=alt-nume`.
- Varianta web: https://claude.ai/artifact/47JT5B7Sy5pSA4DD8zCXgp (sursa în `slides/project/`)

---

## Cerințe

- Docker Desktop (sau Docker Engine) cu Docker Compose v2
- opțional, pentru demo manual: Postman și Burp Suite Community

## Pornire rapidă (2 comenzi)

```bash
docker compose up -d --build          # pornește api-vuln (:8000) și api-secure (:8001)
docker compose run --rm attacker      # rulează cele 22 de atacuri pe ambele
```

Rezultat așteptat (rezumat):

```
=== Sumar ===
 vulnerable   vulnerabil: 22  blocat:  0  erori: 0  -> OK
 secure       vulnerabil:  0  blocat: 22  erori: 0  -> OK
```

Raportul complet cu dovezi se scrie în `reports/results.md` și `reports/results.json`.
Codul de ieșire al containerului este `0` doar dacă API-ul vulnerabil e vulnerabil la tot
**și** cel securizat blochează tot, deci poate fi folosit și ca test de regresie.

## Testare automată

```bash
docker compose run --rm fuzzer                 # Schemathesis pe ambele API-uri (~4 min)
docker compose --profile zap run --rm zap      # OWASP ZAP pe api-vuln (descarcă ~1,5 GB prima dată)
docker compose down                            # oprește tot (baza de date se resetează la pornire)
```

| Unealtă      | Rezultat pe `api-vuln`                                        | Rezultat pe `api-secure`       |
|--------------|---------------------------------------------------------------|--------------------------------|
| attacker     | 22/22 vulnerabil                                               | 22/22 blocat                   |
| Schemathesis | 4 endpoint-uri cu 500 (SQLi cu `q='`, ID-uri / `limit` uriașe)  | 0 eșecuri din ~1.300 request-uri |
| OWASP ZAP    | SQL injection + 4 avertismente de header-e/erori               | —                              |

Observație importantă pentru prezentare: **niciun scanner automat nu a găsit BOLA, BFLA,
mass assignment sau SSRF**, pentru că acestea întorc `200 OK`. De aceea e nevoie și de testare
manuală, cu două conturi.

Rapoartele: `reports/fuzz-*.txt|xml`, `reports/zap-report.html`.

## Ce vulnerabilități conține

Fiecare linie vulnerabilă din [api/app/main.py](api/app/main.py) e marcată `# [VULN ...]`, iar
reparația `# [FIX]`.

| #  | OWASP API 2023 | Vulnerabilitate | Endpoint | PoC |
|----|---------------|-----------------|----------|-----|
| 01 | API1 BOLA | comenzile altui utilizator | `GET /api/v2/users/{id}/orders` | `bola_orders` |
| 02 | API2 Auth | JWT `alg: none` acceptat | orice endpoint autentificat | `jwt_alg_none` |
| 03 | API2 Auth | secret JWT slab (`secret123`) | — (spart offline) | `jwt_weak_secret` |
| 04 | API2 Auth | token fără `exp` | `POST /api/v2/auth/login` | `jwt_no_exp` |
| 05 | API2 Auth | brute force, fără rate limiting | `POST /api/v2/auth/login` | `login_bruteforce` |
| 06 | API2 Auth | enumerare utilizatori | `POST /api/v2/auth/login` | `user_enumeration` |
| 07 | API2 Auth | API key de admin în frontend | `GET /static/config.js` | `leaked_api_key` |
| 08 | API3 BOPLA | mass assignment (`"role": "admin"`) | `POST /api/v2/auth/register` | `mass_assignment` |
| 09 | API3 BOPLA | expunere excesivă (`password_hash`, `api_key`) | `GET /api/v2/users/{id}` | `excessive_exposure` |
| 10 | API4 | paginare fără limită | `GET /api/v2/products?limit=` | `no_pagination_limit` |
| 11 | API4 | GraphQL fără limită de adâncime | `POST /graphql` | `graphql_depth` |
| 12 | API5 BFLA | endpoint de admin fără verificare de rol | `GET /api/v2/admin/users/export` | `bfla_export` |
| 13 | API6 | cupon folosit la infinit | `POST /api/v2/coupons/redeem` | `coupon_abuse` |
| 14 | API7 SSRF | serverul accesează orice URL | `POST /api/v2/tools/fetch-url` | `ssrf_internal` |
| 15 | Injection | SQL injection | `GET /api/v2/products/search?q=` | `sql_injection` |
| 16 | Injection | command injection | `POST /api/v2/tools/ping` | `command_injection` |
| 17 | API8 | CORS reflectat + credentials | toate | `cors_reflection` |
| 18 | API8 | erori detaliate (stack trace, SQL) | `search?q='` | `verbose_errors` |
| 19 | API8 | lipsă header-e de securitate, fingerprinting | toate | `security_headers` |
| 20 | API8 | introspecție GraphQL activă | `POST /graphql` | `graphql_introspection` |
| 21 | API9 | `/api/v1` uitat, fără autentificare | `GET /api/v1/users/{id}` | `legacy_v1` |
| 22 | API9 | endpoint nedocumentat (shadow) | `GET /api/v2/debug/env` | `shadow_endpoints` |

API10 (Unsafe Consumption of APIs) este discutat doar teoretic în prezentare.
Injection nu mai e categorie separată în OWASP API Top 10 2023 (apare la API8/API10 și ca A03
în OWASP Top 10 general), dar e cerut explicit în structura temei.

### Conturi de test (seed, recreate la fiecare pornire)

| Utilizator | Parolă       | Rol   | ID |
|------------|--------------|-------|----|
| alice      | `Alice!2026` | user  | 1  |
| bob        | `sunshine`   | user  | 2  |
| admin      | (doar în modul vulnerabil: `Adm1n-Lab-2026!`) | admin | 3 |

## Explorare manuală

- Swagger UI: http://localhost:8000/docs (vulnerabil) și http://localhost:8001/docs (securizat)
- GraphiQL: http://localhost:8000/graphql
- Colecție Postman: [postman/API-Security-Lab.postman_collection.json](postman/API-Security-Lab.postman_collection.json)
- Ghid pas cu pas pentru demo cu Burp Suite: [docs/DEMO.md](docs/DEMO.md)

Exemplu rapid BOLA cu curl (PowerShell: folosiți `curl.exe`):

```bash
TOKEN=$(curl -s localhost:8000/api/v2/auth/login -H 'Content-Type: application/json' \
  -d '{"username":"alice","password":"Alice!2026"}' | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
curl -s localhost:8000/api/v2/users/2/orders -H "Authorization: Bearer $TOKEN"   # comenzile lui bob
curl -s localhost:8001/api/v2/users/2/orders -H "Authorization: Bearer $TOKEN"   # 401: token-ul e de la alt server
```

## Rulare fără Docker (opțional)

```bash
cd api && pip install -r requirements.txt
SECURE_MODE=0 python -m app            # sau SECURE_MODE=1 PORT=8001 python -m app
cd ../attacks && pip install -r requirements.txt
python run_all.py --targets vulnerable=http://localhost:8000 secure=http://localhost:8001
```

(Endpoint-ul `/tools/ping` are nevoie de comanda `ping` din Linux; în Docker e instalată.)

## Structura proiectului

```
api/            API-ul FastAPI (un singur fișier: app/main.py) + Dockerfile
attacks/        PoC-uri (pocs.py), runner (run_all.py), wordlists
fuzz/           Schemathesis runner
postman/        colecție Postman
docs/DEMO.md    scenariul de demo (Burp Suite) + plan B
slides/         prezentarea: .pptx, generatorul Python (pptx/) și sursa variantei web (project/)
reports/        rezultate generate (results.md, fuzz-*, zap-*)
```

## Împărțirea pe membri

| Parte | Slide-uri | Conținut |
|-------|-----------|----------|
| Persoana 1 | 1–6   | Context, OWASP API Top 10, autentificare, BOLA/BFLA |
| Persoana 2 | 7–10  | Injection, BOPLA, resurse + SSRF, configurare + inventar |
| Persoana 3 | 11–15 | Metode și unelte (pe scurt), demo live, rezultate, concluzii |

(Numerotarea e cea din varianta PowerPoint, cu 15 slide-uri, negru pe alb. Varianta web are încă
structura veche, cu 21 de slide-uri.)
