import hashlib
import secrets
import sqlite3
import time

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

router = APIRouter()


class Credentials(BaseModel):
    username: str = Field(pattern=r"^[A-Za-z0-9_.-]{3,40}$")
    password: str = Field(min_length=10, max_length=128)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def derive(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**17, r=8, p=1, maxmem=256*1024**2)


def account(db, key):
    row = db.execute("""SELECT users.* FROM users JOIN logins ON users.id=logins.user_id
                        WHERE token=? AND expires>?""", (key, time.time())).fetchone()
    if not row:
        raise HTTPException(401, "Please sign in again.")
    return row


def issue(db, user_id):
    token = secrets.token_urlsafe(32)
    db.execute("DELETE FROM logins WHERE expires<=?", (time.time(),))
    db.execute("INSERT INTO logins VALUES (?,?,?)", (digest(token), user_id, time.time()+86400))
    return {"token": token}


@router.post("/register", status_code=201)
def register(request: Request, body: Credentials):
    salt = secrets.token_bytes(16)
    password = derive(body.password, salt)
    with request.app.state.store.connection() as db:
        try:
            user = db.execute("INSERT INTO users(username,salt,password_hash) VALUES (?,?,?)",
                              (body.username.lower(), salt, password))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Username already taken.") from None
        return issue(db, user.lastrowid)


@router.post("/login")
def login(request: Request, body: Credentials):
    with request.app.state.store.connection() as db:
        row = db.execute("SELECT * FROM users WHERE username=?", (body.username.lower(),)).fetchone()
        password = derive(body.password, row["salt"] if row else bytes(16))
        if not row or not secrets.compare_digest(password, row["password_hash"]):
            raise HTTPException(401, "Invalid username or password.")
        return issue(db, row["id"])
