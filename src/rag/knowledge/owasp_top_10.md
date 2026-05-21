# OWASP Top 10 2021

A reference for the security reviewer agent. Covers all ten OWASP Top 10 2021
categories with descriptions and Python-specific vulnerable/secure code examples.

---

## A01: Broken Access Control

Access control enforces that users can only act within their intended
permissions. Failures allow attackers to access other users' data, perform
privileged actions, or view restricted resources. This is the most prevalent
vulnerability in modern web applications.

Common Python/web failures:
- Missing authentication decorators on endpoints
- Trusting a user-supplied `user_id` without verifying it matches the session
- Checking roles client-side only, not on the server

```python
# VULNERABLE — user can access any account by changing the URL parameter
@app.get("/account/{user_id}")
def get_account(user_id: int):
    return db.query(Account).filter(Account.id == user_id).first()
```

```python
# SECURE — verify the requested resource belongs to the authenticated user
@app.get("/account/{user_id}")
@login_required
def get_account(user_id: int, current_user: User = Depends(get_current_user)):
    if current_user.id != user_id and not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Forbidden")
    return db.query(Account).filter(Account.id == user_id).first()
```

Fix: Always enforce ownership and role checks server-side. Never trust
user-supplied identifiers without comparing them to the authenticated session.

---

## A02: Cryptographic Failures

Sensitive data (passwords, tokens, PII) must be protected with strong, modern
cryptography both at rest and in transit. Failures include using weak
algorithms (MD5, SHA-1), storing plaintext passwords, using HTTP instead of
HTTPS, or hardcoding secrets.

```python
# VULNERABLE — MD5 password hashing is broken; secrets hardcoded
import hashlib

SECRET_KEY = "hardcoded-secret-123"

def hash_password(password: str) -> str:
    return hashlib.md5(password.encode()).hexdigest()  # MD5 is cryptographically broken

def create_token(user_id: int) -> str:
    import jwt
    return jwt.encode({"user_id": user_id}, SECRET_KEY, algorithm="HS256")
```

```python
# SECURE — bcrypt with cost factor; secrets from environment
import os
import bcrypt

SECRET_KEY = os.environ["SECRET_KEY"]  # never hardcode

def hash_password(password: str) -> bytes:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12))

def verify_password(password: str, hashed: bytes) -> bool:
    return bcrypt.checkpw(password.encode(), hashed)

def create_token(user_id: int) -> str:
    import jwt
    return jwt.encode({"user_id": user_id}, SECRET_KEY, algorithm="HS256")
```

Fix: Use `bcrypt`, `argon2-cffi`, or `passlib` for passwords. Load secrets from
environment variables or a secrets manager. Enforce HTTPS everywhere.

---

## A03: Injection

Injection flaws (SQL, OS command, LDAP, expression) occur when untrusted data
is sent to an interpreter as part of a command or query. An attacker can use
injection to read, modify, or delete data, or execute arbitrary OS commands.

### SQL Injection

```python
# VULNERABLE — user input concatenated directly into SQL
def get_user(username: str):
    query = f"SELECT * FROM users WHERE username = '{username}'"
    return db.execute(query)
    # Input: username = "' OR '1'='1" → returns all users
    # Input: username = "'; DROP TABLE users; --" → destroys the table
```

```python
# SECURE — parameterised query; the driver handles escaping
def get_user(username: str):
    query = "SELECT * FROM users WHERE username = %s"
    return db.execute(query, (username,))

# With SQLAlchemy ORM (also safe)
def get_user_orm(username: str):
    return db.query(User).filter(User.username == username).first()
```

### OS Command Injection

```python
# VULNERABLE — shell=True with user input allows arbitrary command execution
import subprocess

def ping(host: str):
    subprocess.run(f"ping -c 1 {host}", shell=True)
    # Input: host = "8.8.8.8; rm -rf /" → executes both commands
```

```python
# SECURE — pass arguments as a list; never use shell=True with user input
import subprocess

ALLOWED_HOSTS = {"8.8.8.8", "1.1.1.1"}

def ping(host: str):
    if host not in ALLOWED_HOSTS:
        raise ValueError(f"Host not allowed: {host}")
    subprocess.run(["ping", "-c", "1", host], shell=False, check=True)
```

### `eval()` / `exec()` Injection

```python
# VULNERABLE — eval on user-supplied expressions is arbitrary code execution
def calculate(expression: str) -> float:
    return eval(expression)  # Input: "__import__('os').system('rm -rf /')"
```

```python
# SECURE — use a safe math parser instead
import ast
import operator

SAFE_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub,
    ast.Mult: operator.mul, ast.Div: operator.truediv,
}

def calculate(expression: str) -> float:
    tree = ast.parse(expression, mode="eval")
    return _eval_node(tree.body)

def _eval_node(node):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.BinOp):
        op = SAFE_OPS.get(type(node.op))
        if op is None:
            raise ValueError("Unsupported operator")
        return op(_eval_node(node.left), _eval_node(node.right))
    raise ValueError("Unsupported expression")
```

Fix: Always use parameterised queries or ORMs. Never pass user input to `eval()`,
`exec()`, `os.system()`, or `subprocess` with `shell=True`.

---

## A04: Insecure Design

Insecure design refers to missing or ineffective security controls at the
architecture and design level. No amount of implementation hardening can fix
a fundamentally insecure design. Examples include lack of rate limiting,
missing input validation layers, or business logic that allows abuse.

```python
# VULNERABLE — no rate limiting on login; brute force is trivial
@app.post("/login")
def login(credentials: LoginRequest):
    user = authenticate(credentials.username, credentials.password)
    if not user:
        raise HTTPException(status_code=401)
    return create_session(user)
```

```python
# SECURE — rate limit with slowapi; lock account after repeated failures
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)

@app.post("/login")
@limiter.limit("5/minute")
def login(request: Request, credentials: LoginRequest):
    if is_account_locked(credentials.username):
        raise HTTPException(status_code=429, detail="Account locked")
    user = authenticate(credentials.username, credentials.password)
    if not user:
        record_failed_attempt(credentials.username)
        raise HTTPException(status_code=401)
    return create_session(user)
```

Fix: Model threat scenarios during design. Add rate limiting, account lockout,
CAPTCHA for sensitive flows, and validate all inputs at the boundary.

---

## A05: Security Misconfiguration

Security misconfiguration is the most commonly seen issue. It includes running
with debug mode enabled in production, using default credentials, exposing
stack traces to end users, permissive CORS, missing security headers, and
leaving unnecessary features enabled.

```python
# VULNERABLE — debug mode exposes full stack traces and an interactive console
from fastapi import FastAPI

app = FastAPI(debug=True)   # Never in production

# VULNERABLE — CORS allows every origin
from fastapi.middleware.cors import CORSMiddleware
app.add_middleware(CORSMiddleware, allow_origins=["*"])

# VULNERABLE — default secret key from framework docs
SECRET_KEY = "django-insecure-changeme"
```

```python
# SECURE
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

DEBUG = os.environ.get("DEBUG", "false").lower() == "true"
app = FastAPI(debug=DEBUG)

ALLOWED_ORIGINS = os.environ["ALLOWED_ORIGINS"].split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)

SECRET_KEY = os.environ["SECRET_KEY"]  # long random value, never the default
```

Fix: Use environment-specific configuration. Never deploy with debug mode on.
Restrict CORS to known origins. Rotate all default credentials.

---

## A06: Vulnerable and Outdated Components

Using libraries with known security vulnerabilities, or unpinned dependencies
that silently upgrade to breaking or vulnerable versions, exposes applications
to exploits that have already been publicly disclosed and patched.

```python
# VULNERABLE — unpinned dependencies (requirements.txt)
requests
flask
pyjwt
cryptography

# A new "requests" release could introduce breaking changes or pull in a
# vulnerable transitive dependency without any notice.
```

```python
# SECURE — pin exact versions; review changelogs before upgrading
requests==2.32.3
flask==3.0.3
pyjwt==2.9.0
cryptography==43.0.1
```

Tooling recommendations:
- Run `pip-audit` or `safety check` in CI to detect known CVEs.
- Use `dependabot` or `renovate` for automated dependency PRs.
- Never use unmaintained packages (last release > 2 years, no security policy).

Fix: Pin all dependencies to exact versions. Add automated vulnerability
scanning to your CI pipeline. Regularly review and update dependencies.

---

## A07: Identification and Authentication Failures

Authentication failures include weak password policies, missing multi-factor
authentication, insecure session management, predictable password-reset tokens,
and not invalidating sessions after logout.

```python
# VULNERABLE — predictable reset token; no expiry; passwords stored in plain text
import random
import string

def generate_reset_token() -> str:
    return "".join(random.choices(string.ascii_letters, k=8))  # low entropy, predictable

def reset_password(token: str, new_password: str):
    user = db.query(User).filter(User.reset_token == token).first()
    if user:
        user.password = new_password   # plaintext storage
        db.commit()
```

```python
# SECURE — cryptographically random token with expiry; hashed password
import secrets
import bcrypt
from datetime import datetime, timedelta

TOKEN_EXPIRY_MINUTES = 30

def generate_reset_token() -> str:
    return secrets.token_urlsafe(32)   # 256 bits of entropy

def send_reset_token(email: str):
    token = generate_reset_token()
    expiry = datetime.utcnow() + timedelta(minutes=TOKEN_EXPIRY_MINUTES)
    db.query(User).filter(User.email == email).update(
        {"reset_token": token, "reset_token_expiry": expiry}
    )
    db.commit()
    send_email(email, token)

def reset_password(token: str, new_password: str):
    user = db.query(User).filter(
        User.reset_token == token,
        User.reset_token_expiry > datetime.utcnow(),
    ).first()
    if not user:
        raise ValueError("Invalid or expired token")
    user.password = bcrypt.hashpw(new_password.encode(), bcrypt.gensalt())
    user.reset_token = None
    db.commit()
```

Fix: Use `secrets` module for all tokens. Enforce password complexity. Expire
sessions and tokens. Invalidate tokens after single use.

---

## A08: Software and Data Integrity Failures

This category covers code and infrastructure that does not protect against
integrity violations. Examples include using `pickle` to deserialise untrusted
data (allows arbitrary code execution), installing packages from untrusted
sources, or accepting unsigned updates.

```python
# VULNERABLE — pickle deserialises arbitrary Python objects
import pickle

def load_user_session(session_data: bytes):
    return pickle.loads(session_data)   # attacker can craft session_data
    # to execute: class Exploit: def __reduce__(self): return (os.system, ("rm -rf /",))
```

```python
# SECURE — use JSON or a schema-validated format for untrusted data
import json
from src.models.schemas import SessionData

def load_user_session(session_data: str) -> SessionData:
    raw = json.loads(session_data)
    return SessionData(**raw)   # Pydantic validates and rejects unexpected fields
```

Never use `pickle`, `marshal`, or `shelve` to deserialise data from untrusted
sources. Prefer JSON, MessagePack, or Protocol Buffers with explicit schema
validation.

Fix: Avoid `pickle` for untrusted input. Validate all deserialised data with a
strict schema. Sign software artefacts and verify signatures before execution.

---

## A09: Security Logging and Monitoring Failures

Without adequate logging and monitoring, breaches go undetected. Failures
include not logging authentication events, logging sensitive data (passwords,
tokens) inadvertently, swallowing exceptions silently, or not alerting on
suspicious activity.

```python
# VULNERABLE — logging passwords; silent failure hides security events
import logging

def login(username: str, password: str):
    logging.info(f"Login attempt: {username} / {password}")  # logs the password!
    user = authenticate(username, password)
    if not user:
        return None   # silent failure — no audit trail
    return user

def process_payment(card_number: str, amount: float):
    try:
        charge(card_number, amount)
    except Exception:
        pass   # payment failures silently swallowed
```

```python
# SECURE — log events without sensitive data; always log failures
import logging

logger = logging.getLogger(__name__)

def login(username: str, password: str):
    logger.info("Login attempt", extra={"username": username})  # no password
    user = authenticate(username, password)
    if not user:
        logger.warning("Failed login", extra={"username": username})
        return None
    logger.info("Successful login", extra={"user_id": user.id})
    return user

def process_payment(user_id: int, amount: float):
    try:
        charge(user_id, amount)
        logger.info("Payment succeeded", extra={"user_id": user_id, "amount": amount})
    except PaymentError as exc:
        logger.error("Payment failed", extra={"user_id": user_id}, exc_info=True)
        raise
```

Fix: Log all authentication, authorisation, and high-value transactions. Never
log passwords, tokens, or card numbers. Ensure exceptions are logged before
being re-raised or handled.

---

## A10: Server-Side Request Forgery (SSRF)

SSRF flaws occur when a server-side application fetches a remote resource
using a user-supplied URL without validating or restricting the target. An
attacker can use this to reach internal services, cloud metadata endpoints
(AWS `169.254.169.254`), or scan internal networks.

```python
# VULNERABLE — fetches any URL the user provides
import requests
from fastapi import FastAPI

app = FastAPI()

@app.get("/fetch")
def fetch_url(url: str):
    response = requests.get(url, timeout=5)   # attacker can request:
    return response.text                       # http://169.254.169.254/latest/meta-data/
                                               # http://internal-db:5432/
```

```python
# SECURE — validate URL against an allowlist before fetching
import re
import requests
from urllib.parse import urlparse
from fastapi import FastAPI, HTTPException

app = FastAPI()

ALLOWED_DOMAINS = {"api.example.com", "cdn.example.com"}

def is_safe_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        return (
            parsed.scheme in {"https"}   # only HTTPS
            and parsed.hostname in ALLOWED_DOMAINS
        )
    except Exception:
        return False

@app.get("/fetch")
def fetch_url(url: str):
    if not is_safe_url(url):
        raise HTTPException(status_code=400, detail="URL not allowed")
    response = requests.get(url, timeout=5)
    return response.text
```

Fix: Validate all user-supplied URLs against a strict allowlist of schemes and
hostnames. Block requests to private IP ranges (10.x, 172.16.x, 192.168.x,
127.x, 169.254.x). Use a DNS resolver with SSRF protection in high-risk
environments.
