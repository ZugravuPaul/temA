import hashlib
import hmac
import ipaddress
import logging
import os
import re
import secrets
import socket
import sqlite3
import subprocess
import sys
import time
import traceback
import uuid
from typing import List, Optional
from urllib.parse import urlparse

import jwt
import requests
import strawberry
from fastapi import Depends, FastAPI, Header, HTTPException, Path, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from graphql.validation import NoSchemaIntrospectionCustomRule
from pydantic import BaseModel, ConfigDict, Field
from strawberry.extensions import AddValidationRules, QueryDepthLimiter
from strawberry.fastapi import GraphQLRouter

# ---------------------------------------------------------------------------
# Configurare
# ---------------------------------------------------------------------------
SECURE = os.getenv("SECURE_MODE", "0") == "1"
MODE = "secure" if SECURE else "vulnerable"
DB_PATH = os.getenv("DB_PATH", "/tmp/api-lab.db")
ALLOWED_ORIGIN = os.getenv("ALLOWED_ORIGIN", "http://localhost:3000")

log = logging.getLogger("api-lab")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

if SECURE:
    # [FIX] secret lung, aleator, citit din mediu (sau generat la pornire)
    JWT_SECRET = os.getenv("JWT_SECRET") or secrets.token_urlsafe(48)
    ADMIN_API_KEY = os.getenv("ADMIN_API_KEY") or secrets.token_urlsafe(32)
else:
    # [VULN API2:2023 Broken Authentication] secret slab, hardcodat, ghicibil cu un dicționar
    JWT_SECRET = "secret123"
    # [VULN API2:2023] cheie de serviciu hardcodată, expusă și în /static/config.js
    ADMIN_API_KEY = "lab-admin-key-7f3a9c"

TOKEN_TTL_SECONDS = 15 * 60
USER_COLUMNS = ["username", "email", "full_name", "phone", "password_hash", "role", "balance", "api_key"]
PUBLIC_USER_FIELDS = ["id", "username", "full_name"]
PRIVATE_USER_FIELDS = ["id", "username", "email", "full_name", "phone", "role", "balance"]
MAX_ID = 2**31 - 1

# ---------------------------------------------------------------------------
# Baza de date (SQLite, recreată la fiecare pornire => demo reproductibil)
# ---------------------------------------------------------------------------


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def query(sql: str, params=(), one: bool = False):
    conn = get_db()
    try:
        rows = conn.execute(sql, params).fetchall()
        conn.commit()
    finally:
        conn.close()
    if one:
        return rows[0] if rows else None
    return rows


def execute(sql: str, params=()) -> int:
    conn = get_db()
    try:
        cur = conn.execute(sql, params)
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def hash_password(password: str) -> str:
    if SECURE:
        # [FIX] hash lent, cu salt (scrypt din biblioteca standard)
        salt = secrets.token_bytes(16)
        digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
        return f"scrypt${salt.hex()}${digest.hex()}"
    # [VULN] MD5 fără salt - se sparge instant dacă hash-ul ajunge la atacator
    return hashlib.md5(password.encode()).hexdigest()


def verify_password(password: str, stored: str) -> bool:
    if stored.startswith("scrypt$"):
        _, salt, digest = stored.split("$")
        calc = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
        return hmac.compare_digest(calc.hex(), digest)
    return hmac.compare_digest(hashlib.md5(password.encode()).hexdigest(), stored)


def init_db() -> None:
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    conn = get_db()
    conn.executescript(
        """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT, full_name TEXT, phone TEXT,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user',
            balance REAL NOT NULL DEFAULT 0,
            api_key TEXT
        );
        CREATE TABLE orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            product TEXT, amount REAL, shipping_address TEXT, card_last4 TEXT
        );
        CREATE TABLE products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT, price REAL, category TEXT
        );
        CREATE TABLE coupon_redemptions (
            user_id INTEGER NOT NULL, code TEXT NOT NULL, UNIQUE(user_id, code)
        );
        """
    )
    admin_pw = secrets.token_urlsafe(16) if SECURE else "Adm1n-Lab-2026!"
    users = [
        ("alice", "alice@example.com", "Alice Ionescu", "+40 700 000 001", "Alice!2026", "user"),
        ("bob", "bob@example.com", "Bob Popescu", "+40 700 000 002", "sunshine", "user"),
        ("admin", "admin@example.com", "Administrator", "+40 700 000 003", admin_pw, "admin"),
    ]
    for username, email, name, phone, pw, role in users:
        conn.execute(
            "INSERT INTO users (username,email,full_name,phone,password_hash,role,balance,api_key) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (username, email, name, phone, hash_password(pw), role, 100.0, "uk_" + secrets.token_hex(12)),
        )
    orders = [
        (1, "Laptop", 4999.0, "Str. Exemplului 1, Iași", "4242"),
        (1, "Mouse", 99.0, "Str. Exemplului 1, Iași", "4242"),
        (2, "Telefon", 2999.0, "Bd. Testării 2, Cluj", "1881"),
        (2, "Căști", 349.0, "Bd. Testării 2, Cluj", "1881"),
        (3, "Server", 15000.0, "Sediul firmei, București", "0005"),
        (3, "Switch", 1200.0, "Sediul firmei, București", "0005"),
    ]
    conn.executemany(
        "INSERT INTO orders (user_id,product,amount,shipping_address,card_last4) VALUES (?,?,?,?,?)", orders
    )
    categories = ["electronice", "carti", "casa", "sport", "jucarii"]
    conn.executemany(
        "INSERT INTO products (name,price,category) VALUES (?,?,?)",
        [(f"Produs {i}", round(5 + (i * 7.31) % 900, 2), categories[i % 5]) for i in range(1, 20001)],
    )
    conn.commit()
    conn.close()
    log.info("DB initializata (%s) in modul %s", DB_PATH, MODE)


def user_view(row, fields) -> dict:
    return {k: row[k] for k in fields}


# ---------------------------------------------------------------------------
# Rate limiting simplu în memorie (un singur proces uvicorn)
# ---------------------------------------------------------------------------
_hits: dict = {}


def rate_limited(key: str, limit: int, window: int) -> bool:
    now = time.time()
    recent = [t for t in _hits.get(key, []) if now - t < window]
    if len(recent) >= limit:
        _hits[key] = recent
        return True
    recent.append(now)
    _hits[key] = recent
    return False


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


# ---------------------------------------------------------------------------
# Autentificare / autorizare
# ---------------------------------------------------------------------------


def create_token(user) -> str:
    claims = {"sub": str(user["id"]), "username": user["username"], "role": user["role"]}
    if SECURE:
        now = int(time.time())
        # [FIX] expirare scurtă + issuer
        claims.update(iat=now, exp=now + TOKEN_TTL_SECONDS, iss="api-lab")
    # [VULN API2:2023] fără "exp": token-ul este valabil pentru totdeauna
    return jwt.encode(claims, JWT_SECRET, algorithm="HS256")


def decode_token(token: str) -> dict:
    if SECURE:
        # [FIX] algoritm fixat explicit, exp/sub obligatorii, issuer verificat
        return jwt.decode(
            token, JWT_SECRET, algorithms=["HS256"], issuer="api-lab", options={"require": ["exp", "sub", "iss"]}
        )
    header = jwt.get_unverified_header(token)
    if str(header.get("alg", "")).lower() == "none":
        # [VULN API2:2023] serverul acceptă token-uri nesemnate ("alg": "none")
        return jwt.decode(token, options={"verify_signature": False})
    return jwt.decode(token, JWT_SECRET, algorithms=["HS256"])


def current_user(
    authorization: Optional[str] = Header(None),
    x_api_key: Optional[str] = Header(None),
) -> dict:
    if x_api_key:
        if hmac.compare_digest(x_api_key.encode(), ADMIN_API_KEY.encode()):
            return {"id": 0, "username": "service-account", "role": "admin"}
        raise HTTPException(401, "Invalid API key")
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Missing bearer token")
    try:
        claims = decode_token(authorization[7:].strip())
        user_id = int(claims["sub"])
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        raise HTTPException(401, "Invalid token")
    if SECURE:
        # [FIX] rolul se ia din baza de date, nu din ce pretinde token-ul
        row = query("SELECT id, username, role FROM users WHERE id=?", (user_id,), one=True)
        if row is None:
            raise HTTPException(401, "Invalid token")
        return dict(row)
    # [VULN] serverul are încredere oarbă în rolul scris în token
    return {"id": user_id, "username": claims.get("username"), "role": claims.get("role", "user")}


def require_admin(user: dict) -> None:
    if user["role"] != "admin":
        raise HTTPException(403, "Admin only")


# ---------------------------------------------------------------------------
# Modele (Pydantic) - în modul vulnerabil acceptă câmpuri în plus
# ---------------------------------------------------------------------------


class LoginIn(BaseModel):
    username: str
    password: str


class RegisterVuln(BaseModel):
    # [VULN API3:2023 BOPLA / mass assignment] câmpurile necunoscute sunt acceptate
    model_config = ConfigDict(extra="allow")
    username: str
    password: str
    email: Optional[str] = None


class RegisterSecure(BaseModel):
    # [FIX] doar câmpurile permise, restul => 422
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=10, max_length=128)
    email: Optional[str] = Field(default=None, max_length=254)


class UpdateVuln(BaseModel):
    model_config = ConfigDict(extra="allow")
    email: Optional[str] = None
    full_name: Optional[str] = None
    phone: Optional[str] = None


class UpdateSecure(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: Optional[str] = Field(default=None, max_length=254)
    full_name: Optional[str] = Field(default=None, max_length=100)
    phone: Optional[str] = Field(default=None, max_length=30)


class PingIn(BaseModel):
    host: str = Field(max_length=253) if SECURE else Field()


class FetchIn(BaseModel):
    url: str = Field(max_length=2048) if SECURE else Field()


class CouponIn(BaseModel):
    code: str = Field(max_length=32) if SECURE else Field()


RegisterIn = RegisterSecure if SECURE else RegisterVuln
UpdateIn = UpdateSecure if SECURE else UpdateVuln


def id_param(description: str):
    # [FIX] limite pe parametri numerici (în modul vulnerabil un ID uriaș => 500)
    if SECURE:
        return Path(..., ge=1, le=MAX_ID, description=description)
    return Path(..., description=description)


# ---------------------------------------------------------------------------
# Aplicația
# ---------------------------------------------------------------------------
COMMON_RESPONSES = {
    400: {"description": "Bad request"},
    401: {"description": "Not authenticated"},
    403: {"description": "Forbidden"},
    404: {"description": "Not found"},
    409: {"description": "Conflict"},
    410: {"description": "Gone"},
    429: {"description": "Too many requests"},
}

app = FastAPI(
    title=f"API Security Lab ({MODE})",
    version="2.0.0",
    description="API intenționat vulnerabil pentru prezentarea *Securitatea testării API-urilor web*. "
    "Modul curent: **" + MODE + "**.",
    responses=COMMON_RESPONSES,
)


@app.on_event("startup")
def _startup() -> None:
    init_db()


# ----- Middleware: CORS, header-e de securitate, erori ---------------------

if SECURE:
    # [FIX] CORS doar pentru originea frontend-ului cunoscut
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[ALLOWED_ORIGIN],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        return response

else:

    @app.middleware("http")
    async def permissive_cors(request: Request, call_next):
        # [VULN API8:2023 Security Misconfiguration] reflectă ORICE Origin + credentials
        origin = request.headers.get("origin")
        if request.method == "OPTIONS" and origin:
            response = Response(status_code=204)
        else:
            response = await call_next(request)
        if origin:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Credentials"] = "true"
            response.headers["Access-Control-Allow-Methods"] = "*"
            response.headers["Access-Control-Allow-Headers"] = "*"
        response.headers["X-Powered-By"] = f"Python/{sys.version.split()[0]} FastAPI"
        return response


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception):
    if SECURE:
        # [FIX] mesaj generic pentru client, detaliile rămân în log-ul serverului
        request_id = str(uuid.uuid4())
        log.exception("Eroare request_id=%s", request_id)
        return JSONResponse(status_code=500, content={"error": "Internal server error", "request_id": request_id})
    # [VULN API8:2023] stack trace, versiuni, căi interne și interogarea SQL ajung la client
    return JSONResponse(
        status_code=500,
        content={
            "error": str(exc),
            "type": type(exc).__name__,
            "traceback": traceback.format_exception(type(exc), exc, exc.__traceback__),
            "python": sys.version,
            "database": DB_PATH,
        },
    )


# ----- Info ------------------------------------------------------------------


@app.get("/", tags=["info"])
def root():
    return {"service": "API Security Lab", "mode": MODE, "docs": "/docs", "openapi": "/openapi.json"}


@app.get("/health", tags=["info"])
def health():
    return {"status": "ok", "mode": MODE}


# ----- Autentificare -------------------------------------------------------


@app.post("/api/v2/auth/register", tags=["auth"], status_code=201)
def register(body: RegisterIn):
    if query("SELECT 1 FROM users WHERE username=?", (body.username,), one=True):
        raise HTTPException(409, "Username already exists")
    if SECURE:
        user_id = execute(
            "INSERT INTO users (username,email,password_hash,role,balance,api_key) VALUES (?,?,?,?,?,?)",
            (body.username, body.email, hash_password(body.password), "user", 0.0, "uk_" + secrets.token_hex(12)),
        )
    else:
        # [VULN API3:2023 mass assignment] tot ce trimite clientul ajunge în INSERT
        data = body.model_dump()
        data["password_hash"] = hash_password(str(data.pop("password")))
        data = {k: v for k, v in data.items() if k in USER_COLUMNS}
        cols = ",".join(data.keys())
        marks = ",".join("?" for _ in data)
        user_id = execute(f"INSERT INTO users ({cols}) VALUES ({marks})", tuple(data.values()))
    return {"id": user_id, "username": body.username}


@app.post("/api/v2/auth/login", tags=["auth"])
def login(body: LoginIn, request: Request):
    if SECURE:
        # [FIX API4/API2] rate limiting pe (IP, utilizator) și pe IP
        ip = client_ip(request)
        if rate_limited(f"login:{ip}:{body.username}", 5, 60) or rate_limited(f"login-ip:{ip}", 30, 60):
            raise HTTPException(429, "Too many login attempts, try again later")
    row = query("SELECT * FROM users WHERE username=?", (body.username,), one=True)
    if row is None:
        # [VULN] mesaje diferite => enumerare de utilizatori  /  [FIX] mesaj generic
        raise HTTPException(401, "Invalid credentials" if SECURE else "User not found")
    if not verify_password(body.password, row["password_hash"]):
        raise HTTPException(401, "Invalid credentials" if SECURE else "Wrong password")
    out = {"access_token": create_token(row), "token_type": "bearer"}
    if SECURE:
        out["expires_in"] = TOKEN_TTL_SECONDS
    return out


# ----- Utilizatori ---------------------------------------------------------


@app.get("/api/v2/users/me", tags=["users"])
def me(user: dict = Depends(current_user)):
    row = query("SELECT * FROM users WHERE id=?", (user["id"],), one=True)
    if row is None:
        raise HTTPException(404, "User not found")
    # [VULN API3:2023 excessive data exposure] întregul rând, inclusiv password_hash și api_key
    return user_view(row, PRIVATE_USER_FIELDS) if SECURE else dict(row)


@app.put("/api/v2/users/me", tags=["users"])
def update_me(body: UpdateIn, user: dict = Depends(current_user)):
    data = body.model_dump(exclude_none=True)
    if not SECURE:
        # [VULN API3:2023 mass assignment] {"role": "admin", "balance": 999999} e acceptat
        if "password" in data:
            data["password_hash"] = hash_password(str(data.pop("password")))
        data = {k: v for k, v in data.items() if k in USER_COLUMNS}
    if not data:
        raise HTTPException(400, "Nothing to update")
    sets = ",".join(f"{k}=?" for k in data)
    execute(f"UPDATE users SET {sets} WHERE id=?", (*data.values(), user["id"]))
    return me(user)


@app.get("/api/v2/users/{user_id}", tags=["users"])
def get_user(user_id: int = id_param("ID-ul utilizatorului"), user: dict = Depends(current_user)):
    row = query("SELECT * FROM users WHERE id=?", (user_id,), one=True)
    if row is None:
        raise HTTPException(404, "User not found")
    if SECURE:
        # [FIX] câmpuri private doar pentru proprietar/admin, altfel profil public minim
        if user["id"] == user_id or user["role"] == "admin":
            return user_view(row, PRIVATE_USER_FIELDS)
        return user_view(row, PUBLIC_USER_FIELDS)
    # [VULN API1 + API3] oricine autentificat vede tot profilul oricui
    return dict(row)


@app.get("/api/v2/users/{user_id}/orders", tags=["orders"])
def user_orders(user_id: int = id_param("ID-ul utilizatorului"), user: dict = Depends(current_user)):
    if SECURE and user["id"] != user_id and user["role"] != "admin":
        # [FIX API1:2023] verificare de proprietate la nivel de obiect
        raise HTTPException(403, "You can only access your own orders")
    # [VULN API1:2023 BOLA] ID-ul din URL nu este comparat cu utilizatorul autentificat
    rows = query("SELECT * FROM orders WHERE user_id=?", (user_id,))
    return [dict(r) for r in rows]


# ----- Produse ---------------------------------------------------------------


def _limit_param():
    if SECURE:
        return Query(20, ge=1, le=100, description="Câte produse (max 100)")
    # [VULN API4:2023 Unrestricted Resource Consumption] fără limită superioară
    return Query(50, description="Câte produse")


def _offset_param():
    if SECURE:
        return Query(0, ge=0, le=MAX_ID)
    return Query(0)


@app.get("/api/v2/products", tags=["products"])
def list_products(limit: int = _limit_param(), offset: int = _offset_param()):
    rows = query("SELECT * FROM products ORDER BY id LIMIT ? OFFSET ?", (limit, offset))
    return {"count": len(rows), "items": [dict(r) for r in rows]}


@app.get("/api/v2/products/search", tags=["products"])
def search_products(q: str = Query(..., max_length=100) if SECURE else Query(...)):
    if SECURE:
        # [FIX] interogare parametrizată
        rows = query("SELECT id, name, price FROM products WHERE name LIKE ? LIMIT 50", (f"%{q}%",))
    else:
        # [VULN Injection] input concatenat direct în SQL
        sql = f"SELECT id, name, price FROM products WHERE name LIKE '%{q}%' LIMIT 50"
        try:
            rows = query(sql)
        except sqlite3.Error as e:
            raise RuntimeError(f"SQL error: {e} | query: {sql}")
    return {"count": len(rows), "items": [dict(r) for r in rows]}


# ----- Fluxuri de business -------------------------------------------------


@app.post("/api/v2/coupons/redeem", tags=["business"])
def redeem_coupon(body: CouponIn, user: dict = Depends(current_user)):
    if body.code != "WELCOME10":
        raise HTTPException(404, "Unknown coupon")
    if SECURE:
        # [FIX API6:2023] cuponul poate fi folosit o singură dată per cont
        try:
            execute("INSERT INTO coupon_redemptions (user_id, code) VALUES (?,?)", (user["id"], body.code))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Coupon already redeemed")
    # [VULN API6:2023 Unrestricted Access to Sensitive Business Flows] se poate folosi la infinit
    execute("UPDATE users SET balance = balance + 10 WHERE id=?", (user["id"],))
    row = query("SELECT balance FROM users WHERE id=?", (user["id"],), one=True)
    return {"redeemed": body.code, "balance": row["balance"] if row else None}


# ----- Unelte (command injection, SSRF) ------------------------------------

HOSTNAME_RE = re.compile(r"^(?=.{1,253}$)([A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)(\.[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$")


@app.post("/api/v2/tools/ping", tags=["tools"])
def ping(body: PingIn, user: dict = Depends(current_user)):
    if SECURE:
        # [FIX] validare strictă (allowlist) + fără shell + argumente ca listă
        host = body.host.strip()
        try:
            ipaddress.ip_address(host)
        except ValueError:
            if not HOSTNAME_RE.match(host):
                raise HTTPException(400, "Invalid host")
        cmd: object = ["ping", "-c", "1", "-W", "1", host]
        shell = False
    else:
        # [VULN Injection] comandă construită prin concatenare și rulată cu shell=True
        cmd = f"ping -c 1 -W 1 {body.host}"
        shell = True
    try:
        proc = subprocess.run(cmd, shell=shell, capture_output=True, text=True, timeout=5)
    except subprocess.TimeoutExpired:
        raise HTTPException(400, "Timeout")
    return {"exit_code": proc.returncode, "output": (proc.stdout + proc.stderr)[-2000:]}


def _is_public_destination(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    try:
        infos = socket.getaddrinfo(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
    except (socket.gaierror, UnicodeError, ValueError):
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            return False
    return True


@app.post("/api/v2/tools/fetch-url", tags=["tools"])
def fetch_url(body: FetchIn, user: dict = Depends(current_user)):
    """Funcționalitate de tip „previzualizare link": serverul descarcă URL-ul primit."""
    if SECURE and not _is_public_destination(body.url):
        # [FIX API7:2023] doar http(s) către adrese publice; fără redirect-uri
        raise HTTPException(400, "URL not allowed")
    try:
        # [VULN API7:2023 SSRF] serverul accesează orice URL, inclusiv 127.0.0.1 / rețeaua internă
        r = requests.get(body.url, timeout=3, allow_redirects=not SECURE)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"Fetch failed: {type(e).__name__}" if SECURE else f"Fetch failed: {e}")
    return {"status": r.status_code, "content_type": r.headers.get("content-type"), "body": r.text[:2000]}


# ----- Admin ---------------------------------------------------------------


@app.get("/api/v2/admin/users", tags=["admin"])
def admin_list_users(user: dict = Depends(current_user)):
    require_admin(user)  # aici dezvoltatorul NU a uitat verificarea
    rows = query("SELECT * FROM users")
    return [user_view(r, PRIVATE_USER_FIELDS) if SECURE else dict(r) for r in rows]


@app.get("/api/v2/admin/users/export", tags=["admin"])
def admin_export_users(user: dict = Depends(current_user)):
    if SECURE:
        require_admin(user)  # [FIX API5:2023]
    # [VULN API5:2023 BFLA] verificarea de rol a fost uitată pe acest endpoint
    rows = query("SELECT * FROM users")
    return {"exported": len(rows), "users": [user_view(r, PRIVATE_USER_FIELDS) if SECURE else dict(r) for r in rows]}


# ----- Endpoint intern (ținta SSRF) ----------------------------------------


@app.get("/internal/admin-secrets", include_in_schema=False)
def internal_secrets(request: Request):
    # Simulează un serviciu intern / metadata cloud accesibil doar din localhost.
    if client_ip(request) not in ("127.0.0.1", "::1"):
        raise HTTPException(403, "Internal only")
    return {
        "note": "date FALSE, doar pentru laborator",
        "cloud_access_key": "LABKEY-0000-FAKE",
        "cloud_secret_key": "lab-fake-secret-do-not-use",
        "db_password": "lab-db-password",
    }


# ----- Inventar: versiuni vechi și endpoint-uri nedocumentate -------------

if SECURE:

    @app.get("/api/v1/{rest:path}", include_in_schema=False)
    def v1_gone(rest: str):
        # [FIX API9:2023] versiunea veche a fost retrasă explicit
        return JSONResponse(status_code=410, content={"error": "API v1 has been retired, use /api/v2"})

else:

    @app.get("/api/v1/users/{user_id}", include_in_schema=False)
    def v1_get_user(user_id: int):
        # [VULN API9:2023 Improper Inventory Management] v1 uitată activă: fără autentificare
        row = query("SELECT * FROM users WHERE id=?", (user_id,), one=True)
        if row is None:
            raise HTTPException(404, "User not found")
        return dict(row)

    @app.get("/api/v2/debug/env", include_in_schema=False)
    def debug_env():
        # [VULN API9 + API8] endpoint de debug nedocumentat, rămas în producție
        return {"env": dict(os.environ), "jwt_secret": JWT_SECRET, "admin_api_key": ADMIN_API_KEY}

    @app.get("/static/config.js", include_in_schema=False)
    def frontend_config():
        # [VULN API2:2023] cheie de API secretă livrată în codul frontend-ului
        js = (
            "// configurare frontend generată automat\n"
            "window.APP_CONFIG = {\n"
            '  apiBase: "/api/v2",\n'
            f'  adminApiKey: "{ADMIN_API_KEY}",  // TODO: de scos înainte de release\n'
            "};\n"
        )
        return PlainTextResponse(js, media_type="application/javascript")


# ---------------------------------------------------------------------------
# GraphQL (consum nelimitat de resurse prin query-uri adânci)
# ---------------------------------------------------------------------------


@strawberry.type
class OrderType:
    id: int
    product: str
    amount: float
    user_id: strawberry.Private[int]

    @strawberry.field
    def owner(self) -> "UserType":
        row = query("SELECT id, username FROM users WHERE id=?", (self.user_id,), one=True)
        return UserType(id=row["id"], username=row["username"])


@strawberry.type
class UserType:
    id: int
    username: str

    @strawberry.field
    def orders(self) -> List[OrderType]:
        rows = query("SELECT id, product, amount, user_id FROM orders WHERE user_id=?", (self.id,))
        return [OrderType(id=r["id"], product=r["product"], amount=r["amount"], user_id=r["user_id"]) for r in rows]


@strawberry.type
class GQLQuery:
    @strawberry.field
    def users(self) -> List[UserType]:
        return [UserType(id=r["id"], username=r["username"]) for r in query("SELECT id, username FROM users")]

    @strawberry.field
    def product_count(self) -> int:
        return query("SELECT COUNT(*) AS c FROM products", one=True)["c"]


# [FIX API4/API8] limită de adâncime + introspecție dezactivată
# [VULN] fără nicio limită: users{orders{owner{orders{owner{...}}}}} crește exponențial
_gql_extensions = (
    [QueryDepthLimiter(max_depth=6), AddValidationRules([NoSchemaIntrospectionCustomRule])] if SECURE else []
)
schema = strawberry.Schema(query=GQLQuery, extensions=_gql_extensions)
app.include_router(GraphQLRouter(schema), prefix="/graphql", include_in_schema=False)
