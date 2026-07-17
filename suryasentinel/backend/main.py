"""
SuryaSentinel — waitlist API (production-hardened)

- Every early-access submission is stored in SQLite AND emailed to the
  address configured in EMAIL_TO (set in your own local .env — never
  hardcoded, never committed, never shipped to the browser).
- CORS is locked to an explicit origin list (set ALLOWED_ORIGINS in .env).
- The admin listing endpoint requires an ADMIN_KEY header.
- Basic in-memory rate limiting + honeypot field to blunt spam/bots.

Run with:
    uvicorn main:app --reload --port 8000

Configure secrets in backend/.env (copy from .env.example — .env is
git-ignored, so nothing personal ever reaches the repository):
    EMAIL_TO=you@example.com
    SMTP_HOST=smtp.gmail.com
    SMTP_PORT=587
    SMTP_USER=you@gmail.com
    SMTP_PASS=your-16-char-app-password
    ADMIN_KEY=choose-a-long-random-string
    ALLOWED_ORIGINS=http://localhost:5500,https://your-username.github.io
"""
import os
import re
import smtplib
import sqlite3
import time
from collections import defaultdict
from datetime import datetime
from email.mime.text import MIMEText
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, constr, field_validator

load_dotenv(Path(__file__).parent / ".env")

DB_PATH = Path(__file__).parent / "suryasentinel.db"
EMAIL_TO = os.getenv("EMAIL_TO")
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER")
SMTP_PASS = os.getenv("SMTP_PASS")
ADMIN_KEY = os.getenv("ADMIN_KEY")
ALLOWED_ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]

app = FastAPI(title="SuryaSentinel API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS or ["http://localhost:5500"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-Admin-Key"],
)

# ---------------------------------------------------------------------------
# Very small in-memory rate limiter: 5 submissions / hour / IP.
# Fine for a portfolio project; swap for Redis-backed limiting in production.
# ---------------------------------------------------------------------------
_hits: dict[str, list[float]] = defaultdict(list)
RATE_LIMIT = 5
RATE_WINDOW = 3600


def check_rate_limit(ip: str):
    now = time.time()
    _hits[ip] = [t for t in _hits[ip] if now - t < RATE_WINDOW]
    if len(_hits[ip]) >= RATE_LIMIT:
        raise HTTPException(status_code=429, detail="Too many submissions — try again later.")
    _hits[ip].append(now)


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS waitlist (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            org TEXT,
            role TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()


init_db()

NAME_RE = re.compile(r"^[A-Za-z\s.\-']{1,80}$")


class WaitlistEntry(BaseModel):
    name: constr(strip_whitespace=True, min_length=1, max_length=80)
    email: EmailStr
    org: constr(strip_whitespace=True, max_length=120) | None = None
    role: constr(strip_whitespace=True, min_length=1, max_length=40)
    website: str | None = None  # honeypot — real users never fill this in

    @field_validator("name")
    @classmethod
    def valid_name(cls, v):
        if not NAME_RE.match(v):
            raise ValueError("Name contains unsupported characters")
        return v


def send_notification_email(entry: WaitlistEntry):
    """Best-effort email notification. Never raises — a failed send should
    never block the database write or leak SMTP errors to the client."""
    if not (EMAIL_TO and SMTP_USER and SMTP_PASS):
        return
    try:
        body = (
            f"New SuryaSentinel early-access request\n\n"
            f"Name:  {entry.name}\n"
            f"Email: {entry.email}\n"
            f"Org:   {entry.org or '—'}\n"
            f"Role:  {entry.role}\n"
            f"Time:  {datetime.utcnow().isoformat()} UTC\n"
        )
        msg = MIMEText(body)
        msg["Subject"] = "SuryaSentinel — new early-access request"
        msg["From"] = SMTP_USER
        msg["To"] = EMAIL_TO

        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASS)
            server.sendmail(SMTP_USER, [EMAIL_TO], msg.as_string())
    except Exception:
        # Swallow errors deliberately — email delivery is not the source of
        # truth, the database row already saved successfully.
        pass


@app.post("/api/waitlist")
def join_waitlist(entry: WaitlistEntry, request: Request):
    check_rate_limit(request.client.host if request.client else "unknown")

    if entry.website:  # honeypot tripped — silently pretend success
        return {"status": "ok"}

    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO waitlist (name, email, org, role, created_at) VALUES (?, ?, ?, ?, ?)",
            (entry.name, entry.email, entry.org, entry.role, datetime.utcnow().isoformat()),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Email already registered")
    finally:
        conn.close()

    send_notification_email(entry)
    return {"status": "ok"}


@app.get("/api/waitlist")
def list_waitlist(x_admin_key: str | None = Header(default=None)):
    if not ADMIN_KEY or x_admin_key != ADMIN_KEY:
        raise HTTPException(status_code=401, detail="Unauthorized")
    conn = get_db()
    rows = conn.execute(
        "SELECT id, name, email, org, role, created_at FROM waitlist ORDER BY id DESC"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.get("/api/health")
def health():
    return {"status": "ok"}
