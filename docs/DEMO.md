# Scenariu de demo (≈ 5 minute)

## Pregătire (înainte de prezentare)

```bash
docker compose up -d --build
docker compose run --rm attacker      # verificare: 22/22 și 22/22 -> OK
```

1. **Burp Suite Community** → Proxy → Proxy settings: listener pe `127.0.0.1:8080` (implicit).
2. **Postman** → Settings → Proxy → *Use custom proxy configuration*: `127.0.0.1`, port `8080`,
   bifat HTTP. (Fără HTTPS — laboratorul e pe HTTP, deci nu e nevoie de certificatul Burp.)
3. Importați `postman/API-Security-Lab.postman_collection.json`.
   Variabile: `baseUrl = http://localhost:8000`, `secureUrl = http://localhost:8001`.
4. În Burp, Proxy → Intercept **off** (îl pornim doar la demo 2).

> Dacă traficul către `localhost` nu apare în Burp, folosiți `http://127.0.0.1:8000` sau
> numele `http://localtest.me:8000` în variabila `baseUrl`.

---

## Demo 1 — BOLA (API1) cu Repeater

1. Postman: rulați **„1. Login alice”**. Script-ul de test salvează token-ul în `{{token}}`.
2. Rulați **„2. Comenzile mele (users/1/orders)”** → 2 comenzi (Laptop, Mouse).
3. Burp → Proxy → HTTP history → click dreapta pe `GET /api/v2/users/1/orders` → **Send to Repeater**.
4. În Repeater schimbați `1` în `2` → **Send**.
   Răspuns `200 OK` cu comenzile lui Bob: „Telefon”, adresa „Bd. Testării 2, Cluj”, `card_last4`.
5. (Opțional) **Send to Intruder** → poziție pe ID → payload Numbers 1–20 → Start attack:
   toate ID-urile existente răspund `200` → toate comenzile sunt expuse.
6. Contrast: în Repeater schimbați host-ul în `localhost:8001`, refaceți login-ul pe `secureUrl`
   (request-ul **„1b. Login alice (secure)”**), apoi aceeași cerere → `403 You can only access your own orders`.

Mesaj de reținut: token-ul este valid (autentificare OK), dar serverul nu verifică
proprietarul obiectului (autorizare lipsă).

## Demo 2 — Mass assignment (API3) cu Intercept

1. Burp → Proxy → **Intercept on**.
2. Postman: rulați **„3. Register”** (body: `username`, `password`).
3. În Burp, în request-ul interceptat, adăugați în JSON: `"role": "admin"` → **Forward**. Intercept off.
4. Postman: **„4. Login user nou”** → apoi **„5. Admin: lista utilizatori”** → `200` cu toate conturile
   (inclusiv `password_hash`).
5. Contrast: același register pe `secureUrl` → `422 extra_forbidden` pe câmpul `role`.

## Demo 3 (rapid, din terminal) — toate atacurile

```bash
docker compose run --rm attacker
```

Arătați tabelul colorat: roșu pe `vulnerable`, verde pe `secure`, apoi `reports/results.md`.

## Plan B (fără Burp / fără rețea)

- Demo 1 și 2 sunt testele `[01]` și `[08]` din `docker compose run --rm attacker`.
- Swagger UI (`http://localhost:8000/docs`) → *Authorize* cu token-ul lui alice →
  `GET /api/v2/users/{user_id}/orders` cu `user_id = 2`.

## Întrebări probabile

- **De ce nu Juice Shop / crAPI / VAmPI?** Le-am putea folosi la fel (BOLA există în toate);
  am ales un laborator propriu ca să arătăm codul vulnerabil și reparația una lângă alta și ca
  rezultatul să fie verificabil automat.
- **De ce nu a găsit scanerul BOLA?** Răspunsul e `200 OK` cu JSON valid; scanerul nu știe că
  datele nu aparțin utilizatorului. Trebuie două conturi și comparație.
- **De ce Injection nu e în OWASP API Top 10 2023?** A fost comasat (API8 / API10);
  rămâne categoria A03 din OWASP Top 10 pentru aplicații web.
