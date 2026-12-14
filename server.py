# server.py — бэкенд для MAXIMCLIENT
import sys, subprocess, importlib.util
def ensure():
    req = ["fastapi", "uvicorn", "pydantic"]
    miss = [m for m in req if not importlib.util.find_spec(m)]
    if miss: subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", *miss])
ensure()

import json, hashlib, secrets
from datetime import datetime, timedelta
from pathlib import Path
from fastapi import FastAPI, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn

DB_PATH = Path(__file__).parent / "maxim_db.json"
ADMIN_TOKEN = "MAX-ADMIN-SECRET-2026"  # поменяй на свой

app = FastAPI(title="MAXIMCLIENT API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

def load_db():
    if DB_PATH.exists():
        return json.loads(DB_PATH.read_text(encoding="utf-8"))
    return {"users": {}, "codes": {}}

def save_db(db):
    DB_PATH.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")

def now(): return datetime.utcnow().isoformat()

class AuthData(BaseModel):
    username: str
    password: str

class AdminAction(BaseModel):
    target: str
    action: str
    reason: str = ""

@app.get("/api/health")
def health(): return {"status": "ok"}

@app.post("/api/register")
def register(data: AuthData):
    db = load_db()
    if data.username in db["users"]:
        raise HTTPException(400, "Пользователь уже существует")
    db["users"][data.username] = {
        "username": data.username,
        "password": hashlib.sha256(data.password.encode()).hexdigest(),
        "uid": secrets.token_hex(4).upper(),
        "created": now(),
        "expiry": None,
        "plan": None,
        "days": 0,
        "banned": False,
        "frozen": False,
        "is_admin": False,
        "last_login": now(),
    }
    save_db(db)
    return {"ok": True, "user": db["users"][data.username]}

@app.post("/api/login")
def login(data: AuthData):
    db = load_db()
    u = db["users"].get(data.username)
    if not u or u["password"] != hashlib.sha256(data.password.encode()).hexdigest():
        raise HTTPException(401, "Неверный логин или пароль")
    if u["banned"]:
        raise HTTPException(403, "Аккаунт забанен")
    u["last_login"] = now()
    save_db(db)
    return {"ok": True, "user": u}

@app.post("/api/redeem")
def redeem(username: str, code: str):
    db = load_db()
    u = db["users"].get(username)
    if not u: raise HTTPException(404, "Пользователь не найден")
    code_data = db["codes"].get(code)
    if not code_data: raise HTTPException(400, "Код не найден или уже использован")
    days = code_data["days"]
    if days > 0:
        base = datetime.fromisoformat(u["expiry"]) if u["expiry"] else datetime.utcnow()
        u["expiry"] = (max(base, datetime.utcnow()) + timedelta(days=days)).isoformat()
        u["plan"] = code_data["plan"]
        u["days"] = days
    else:
        u["expiry"] = "FOREVER"
        u["plan"] = "Навсегда"
        u["days"] = 99999
    del db["codes"][code]
    save_db(db)
    return {"ok": True, "user": u}

@app.post("/api/admin/action")
def admin_action(data: AdminAction, x_admin_token: str = Header(None)):
    if x_admin_token != ADMIN_TOKEN:
        raise HTTPException(403, "Нет доступа")
    db = load_db()
    user = db["users"].get(data.target)
    if not user:
        for u in db["users"].values():
            if u["uid"] == data.target:
                user = u; break
    if not user:
        raise HTTPException(404, "Пользователь не найден")
    a = data.action
    if a == "grant3": user["expiry"] = (datetime.utcnow() + timedelta(days=3)).isoformat(); user["plan"]="3 дня"; user["days"]=3
    elif a == "grant7": user["expiry"] = (datetime.utcnow() + timedelta(days=7)).isoformat(); user["plan"]="1 неделя"; user["days"]=7
    elif a == "grant14": user["expiry"] = (datetime.utcnow() + timedelta(days=14)).isoformat(); user["plan"]="2 недели"; user["days"]=14
    elif a == "grant30": user["expiry"] = (datetime.utcnow() + timedelta(days=30)).isoformat(); user["plan"]="1 месяц"; user["days"]=30
    elif a == "grant365": user["expiry"] = (datetime.utcnow() + timedelta(days=365)).isoformat(); user["plan"]="1 год"; user["days"]=365
    elif a == "grantForever": user["expiry"]="FOREVER"; user["plan"]="Навсегда"; user["days"]=99999
    elif a == "ban": user["banned"] = True
    elif a == "unban": user["banned"] = False
    elif a == "freeze": user["frozen"] = True
    elif a == "unfreeze": user["frozen"] = False
    elif a == "makeAdmin": user["is_admin"] = True
    elif a == "removeAdmin": user["is_admin"] = False
    elif a == "resetSub": user["expiry"]=None; user["plan"]=None; user["days"]=0
    save_db(db)
    return {"ok": True, "user": user}

@app.get("/api/admin/users")
def admin_users(x_admin_token: str = Header(None)):
    if x_admin_token != ADMIN_TOKEN:
        raise HTTPException(403, "Нет доступа")
    db = load_db()
    return {"users": list(db["users"].values())}

if __name__ == "__main__":
    db = load_db()
    if "admin" not in db["users"]:
        db["users"]["admin"] = {
            "username": "admin", "password": hashlib.sha256(b"admin123").hexdigest(),
            "uid": "ADMIN000", "created": now(), "expiry": "FOREVER",
            "plan": "Навсегда", "days": 99999, "banned": False,
            "frozen": False, "is_admin": True, "last_login": now()
        }
    if not db["codes"]:
        db["codes"]["MAX-TEST-0001"] = {"plan": "1 неделя", "days": 7}
    save_db(db)
    print("[+] API: http://127.0.0.1:8000")
    print(f"[+] ADMIN_TOKEN = {ADMIN_TOKEN}")
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="warning")