#!/usr/bin/env python3
"""OUATT Librairie J04-C — photos et inventaire, démo uniquement.

Run: python src/poc_server.py --host 0.0.0.0 --port 8765
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import hmac
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
from collections import defaultdict, deque
from contextlib import closing
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from catalog_media import normalize_png

VERSION = "J04-C-0.7.0-demo"
WORK_FACTOR = 600000
ROLES = ("proprietaire", "administrateur", "caissier", "stock")
PERMISSIONS = {
    "proprietaire": ("products:read", "sales:create", "sales:read", "finance:read", "catalog:create", "prices:manage", "stock:read", "stock:adjust", "users:read", "users:manage", "audit:read"),
    "administrateur": ("products:read", "sales:create", "catalog:create", "stock:read", "stock:adjust", "users:read", "users:manage"),
    "caissier": ("products:read", "sales:create"),
    "stock": ("products:read", "stock:read", "stock:adjust"),
}

BASE_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = BASE_DIR / "web"
SEED_PRODUCTS = (
    ("CAH-100", "Cahier 100 pages", "Fourniture scolaire", 750, 20, 5),
    ("STY-50", "Stylo bille bleu (boîte)", "Papeterie", 5000, 8, 3),
    ("RAM-A4", "Ramette papier A4", "Bureautique", 5500, 12, 4),
    ("CAN-305", "Cartouche d'encre 305", "Informatique", 28500, 6, 2),
    ("USB-32", "Clé USB 32 Go", "Informatique", 7500, 15, 5),
    ("SAC-01", "Sac scolaire", "Sac écolier", 17000, 10, 4),
    ("LIV-MATH", "Livre scolaire mathématiques", "Livre", 5000, 18, 5),
    ("CALC-01", "Calculatrice scientifique", "Divers", 9500, 15, 4),
    ("LAST-1", "Article TEST - dernière unité", "Démo technique", 100, 1, 0),
)


def data_path() -> Path:
    custom = os.getenv("OUATT_J04_DATA_DIR")
    if custom:
        return Path(custom).expanduser().resolve()
    if sys.platform == "win32":
        base = os.getenv("LOCALAPPDATA") or str(Path.home())
        return Path(base) / "OUATT_LIBRAIRIE_J04C" / "data"
    return Path.home() / ".local" / "share" / "OUATT_LIBRAIRIE_J04C" / "data"


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=12, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=12000")
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db(db_path: Path) -> None:
    with closing(connect(db_path)) as c:
        version = int(c.execute("PRAGMA user_version").fetchone()[0])
        if version > 6:
            raise RuntimeError("La base est plus récente que ce prototype : ne pas la modifier.")
        if version == 0:
            c.execute("BEGIN IMMEDIATE")
            try:
                c.execute("""CREATE TABLE IF NOT EXISTS products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sku TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    price_fcfa INTEGER NOT NULL CHECK(price_fcfa >= 0),
                    stock INTEGER NOT NULL CHECK(stock >= 0),
                    warning_stock INTEGER NOT NULL CHECK(warning_stock >= 0)
                )""")
                c.execute("""CREATE TABLE IF NOT EXISTS sales (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    request_id TEXT NOT NULL UNIQUE,
                    product_id INTEGER NOT NULL REFERENCES products(id),
                    quantity INTEGER NOT NULL CHECK (quantity >= 1),
                    price_fcfa INTEGER NOT NULL CHECK (price_fcfa >= 0),
                    total_fcfa INTEGER NOT NULL CHECK (total_fcfa >= 0),
                    created_at TEXT NOT NULL
                )""")
                c.execute("""CREATE TABLE IF NOT EXISTS stock_movements (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sale_id INTEGER NOT NULL REFERENCES sales(id),
                    product_id INTEGER NOT NULL REFERENCES products(id),
                    delta INTEGER NOT NULL CHECK (delta < 0),
                    created_at TEXT NOT NULL
                )""")
                if c.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
                    c.executemany("INSERT INTO products(sku,name,category,price_fcfa,stock,warning_stock) VALUES(?,?,?,?,?,?)", SEED_PRODUCTS)
                c.execute("PRAGMA user_version=1")
                c.execute("COMMIT")
            except BaseException:
                c.execute("ROLLBACK")
                raise
    ensure_catalog_v2(db_path, fresh=(version == 0))
    ensure_accounts_v3(db_path, fresh=(version == 0))
    ensure_catalog_v4(db_path, fresh=(version == 0))
    ensure_prices_v5(db_path, fresh=(version == 0))
    ensure_inventory_v6(db_path, fresh=(version == 0))


def ensure_catalog_v2(db_path: Path, fresh: bool = False) -> None:
    """Versioned migration. Snapshot old v1 DB before altering, preserve v1 sales."""
    with closing(connect(db_path)) as c:
        v = int(c.execute("PRAGMA user_version").fetchone()[0])
    if v >= 2:
        return
    if v != 1:
        raise RuntimeError(f"Migration inattendue de la base : version {v}.")
    if not fresh:
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        save = db_path.with_name(db_path.stem + ".avant_J03_" + stamp + "_" + secrets.token_hex(3) + ".db")
        with closing(sqlite3.connect(str(db_path))) as origin, closing(sqlite3.connect(str(save))) as copy:
            origin.backup(copy)
            result = copy.execute("PRAGMA integrity_check").fetchone()[0]
            if result != "ok":
                raise RuntimeError("La sauvegarde avant migration n'a pas passé le contrôle.")
    with closing(connect(db_path)) as c:
        c.execute("BEGIN IMMEDIATE")
        try:
            if int(c.execute("PRAGMA user_version").fetchone()[0]) != 1:
                raise RuntimeError("Version de base modifiée pendant la migration.")
            c.execute("ALTER TABLE products ADD COLUMN cost_fcfa INTEGER NOT NULL DEFAULT 0 CHECK(cost_fcfa>=0)")
            c.execute("ALTER TABLE products ADD COLUMN unit TEXT NOT NULL DEFAULT 'unité'")
            c.execute("ALTER TABLE products ADD COLUMN active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1))")
            c.execute("ALTER TABLE products ADD COLUMN updated_at TEXT NOT NULL DEFAULT ''")
            c.execute("""CREATE TABLE stock_adjustments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id TEXT NOT NULL UNIQUE,
                product_id INTEGER NOT NULL REFERENCES products(id),
                delta INTEGER NOT NULL CHECK(delta<>0),
                stock_before INTEGER NOT NULL CHECK(stock_before>=0),
                stock_after INTEGER NOT NULL CHECK(stock_after>=0),
                reason TEXT NOT NULL CHECK(length(reason)>=5),
                created_at TEXT NOT NULL
            )""")
            c.execute("PRAGMA user_version=2")
            c.execute("COMMIT")
        except BaseException:
            if c.in_transaction: c.execute("ROLLBACK")
            raise




def encode_password(password: str) -> str:
    if not isinstance(password, str) or not 12 <= len(password) <= 128 or not password.strip():
        raise ValueError("Mot de passe : 12 à 128 caractères requis.")
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, WORK_FACTOR)
    return "pbkdf2_sha256$" + str(WORK_FACTOR) + "$" + base64.urlsafe_b64encode(salt).decode() + "$" + base64.urlsafe_b64encode(derived).decode()


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iterations, salt, digest = stored.split("$")
        if algo != "pbkdf2_sha256" or not 600000 <= int(iterations) <= 2000000:
            return False
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), base64.urlsafe_b64decode(salt), int(iterations))
        return hmac.compare_digest(candidate, base64.urlsafe_b64decode(digest))
    except (ValueError, TypeError, UnicodeError):
        return False


def ensure_accounts_v3(db_path: Path, fresh: bool = False) -> None:
    with closing(connect(db_path)) as c:
        version = int(c.execute("PRAGMA user_version").fetchone()[0])
    if version >= 3:
        return
    if version != 2:
        raise RuntimeError(f"Migration comptes inattendue : {version}")
    if not fresh:
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_path = db_path.with_name(db_path.stem + ".avant_J03B_" + stamp + "_" + secrets.token_hex(3) + ".db")
        with closing(sqlite3.connect(str(db_path))) as origin, closing(sqlite3.connect(str(backup_path))) as target:
            origin.backup(target)
            if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("Sauvegarde J03-B non intègre.")
    with closing(connect(db_path)) as c:
        c.execute("BEGIN IMMEDIATE")
        try:
            if int(c.execute("PRAGMA user_version").fetchone()[0]) != 2:
                raise RuntimeError("Migration concurrente détectée.")
            c.execute("""CREATE TABLE users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                display_name TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('proprietaire','administrateur','caissier','stock')),
                password_hash TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
                created_at TEXT NOT NULL)""")
            c.execute("""CREATE TABLE audit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER REFERENCES users(id),
                action TEXT NOT NULL,
                target TEXT NOT NULL,
                details TEXT NOT NULL,
                created_at TEXT NOT NULL)""")
            c.execute("PRAGMA user_version=3")
            c.execute("COMMIT")
        except BaseException:
            if c.in_transaction: c.execute("ROLLBACK")
            raise


def ensure_catalog_v4(db_path: Path, fresh: bool = False) -> None:
    """Add optional identifiers without changing legacy sales or stock."""
    with closing(connect(db_path)) as c:
        version = int(c.execute("PRAGMA user_version").fetchone()[0])
        if version >= 4:
            return
        if version != 3:
            raise RuntimeError(f"Migration catalogue inattendue : {version}")
        # Hold a write reservation while producing an independent pre-migration snapshot.
        c.execute("BEGIN IMMEDIATE")
        try:
            if int(c.execute("PRAGMA user_version").fetchone()[0]) != 3:
                raise RuntimeError("Migration concurrente détectée.")
            if not fresh:
                stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                save = db_path.with_name(db_path.stem + ".avant_J04A_" + stamp + "_" + secrets.token_hex(4) + ".db")
                with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as origin, closing(sqlite3.connect(save)) as copy:
                    origin.backup(copy)
                    if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                        raise RuntimeError("Sauvegarde J04-A non intègre.")
            c.execute("ALTER TABLE products ADD COLUMN barcode TEXT DEFAULT NULL")
            c.execute("ALTER TABLE products ADD COLUMN variant TEXT NOT NULL DEFAULT ''")
            c.execute("CREATE UNIQUE INDEX products_barcode_unique ON products(barcode) WHERE barcode IS NOT NULL")
            c.execute("PRAGMA user_version=4")
            c.execute("COMMIT")
        except BaseException:
            if c.in_transaction:
                c.execute("ROLLBACK")
            raise


def ensure_prices_v5(db_path: Path, fresh: bool = False) -> None:
    """Preserve old data; record current prices as baseline, not fabricated history."""
    with closing(connect(db_path)) as c:
        version = int(c.execute("PRAGMA user_version").fetchone()[0])
        if version >= 5:
            return
        if version != 4:
            raise RuntimeError(f"Migration tarifs inattendue : {version}")
        c.execute("BEGIN IMMEDIATE")
        try:
            if int(c.execute("PRAGMA user_version").fetchone()[0]) != 4:
                raise RuntimeError("Migration concurrente détectée.")
            if not fresh:
                stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                save = db_path.with_name(db_path.stem + ".avant_J04B_" + stamp + "_" + secrets.token_hex(4) + ".db")
                with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as origin, closing(sqlite3.connect(save)) as copy:
                    origin.backup(copy)
                    if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                        raise RuntimeError("Sauvegarde J04-B non intègre.")
            c.execute("ALTER TABLE products ADD COLUMN price_revision INTEGER NOT NULL DEFAULT 0 CHECK(price_revision>=0)")
            c.execute("""CREATE TABLE price_changes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL REFERENCES products(id),
                user_id INTEGER REFERENCES users(id),
                revision INTEGER NOT NULL CHECK(revision>=0),
                old_price_fcfa INTEGER CHECK(old_price_fcfa>=0),
                old_cost_fcfa INTEGER CHECK(old_cost_fcfa>=0),
                new_price_fcfa INTEGER NOT NULL CHECK(new_price_fcfa>=0),
                new_cost_fcfa INTEGER NOT NULL CHECK(new_cost_fcfa>=0),
                reason TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(product_id,revision))""")
            c.execute("""INSERT INTO price_changes(product_id,revision,new_price_fcfa,new_cost_fcfa,reason,created_at)
                SELECT id,0,price_fcfa,cost_fcfa,?,? FROM products""", ("État initial au démarrage de l'historique (pas de prix antérieur connu)",utc_now()))
            c.execute("PRAGMA user_version=5")
            c.execute("COMMIT")
        except BaseException:
            if c.in_transaction:
                c.execute("ROLLBACK")
            raise


def ensure_inventory_v6(db_path: Path, fresh: bool = False) -> None:
    with closing(connect(db_path)) as c:
        version=int(c.execute("PRAGMA user_version").fetchone()[0])
        if version==6:return
        if version!=5:raise RuntimeError("Migration inventaire inattendue.")
        c.execute("BEGIN IMMEDIATE")
        try:
            if c.execute("PRAGMA user_version").fetchone()[0]!=5:raise RuntimeError("Migration concurrente.")
            if not fresh:
                stamp=dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                save=db_path.with_name(db_path.stem+".avant_J04C_"+stamp+"_"+secrets.token_hex(4)+".db")
                with closing(sqlite3.connect(db_path.resolve().as_uri()+"?mode=ro",uri=True)) as origin, closing(sqlite3.connect(save)) as copy:
                    origin.backup(copy)
                    if copy.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise RuntimeError("Sauvegarde J04-C non intègre.")
            c.execute("ALTER TABLE products ADD COLUMN stock_revision INTEGER NOT NULL DEFAULT 0 CHECK(stock_revision>=0)")
            c.execute("ALTER TABLE products ADD COLUMN photo_png BLOB DEFAULT NULL")
            c.execute("ALTER TABLE products ADD COLUMN photo_revision INTEGER NOT NULL DEFAULT 0 CHECK(photo_revision>=0)")
            c.execute("""CREATE TABLE inventory_counts (
                id INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT NOT NULL UNIQUE,
                product_id INTEGER NOT NULL REFERENCES products(id), user_id INTEGER NOT NULL REFERENCES users(id),
                expected_revision INTEGER NOT NULL, stock_before INTEGER NOT NULL CHECK(stock_before>=0),
                counted INTEGER NOT NULL CHECK(counted>=0), delta INTEGER NOT NULL,
                reason TEXT NOT NULL, created_at TEXT NOT NULL)""")
            c.execute("PRAGMA user_version=6")
            c.execute("COMMIT")
        except BaseException:
            if c.in_transaction:c.execute("ROLLBACK")
            raise


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def initial_owner(db_path: Path, password: str, username: str = "proprietaire") -> bool:
    """Provision exactly one first owner; caller prints password only on first run."""
    if not re.fullmatch(r"[a-z][a-z0-9._-]{2,31}", username):
        raise ValueError("Identifiant du propriétaire invalide.")
    encoded = encode_password(password)
    with closing(connect(db_path)) as c:
        c.execute("BEGIN IMMEDIATE")
        try:
            if c.execute("SELECT 1 FROM users LIMIT 1").fetchone():
                c.execute("ROLLBACK")
                return False
            c.execute("INSERT INTO users(username,display_name,role,password_hash,created_at) VALUES (?,?,?,?,?)",
                      (username,"Propriétaire (compte de test)","proprietaire",encoded,utc_now()))
            c.execute("COMMIT")
            return True
        except BaseException:
            if c.in_transaction:c.execute("ROLLBACK")
            raise


def reset_owner_password(db_path: Path, password: str) -> None:
    """Explicit offline recovery only: never an HTTP endpoint."""
    encoded = encode_password(password)
    with closing(connect(db_path)) as c:
        c.execute("BEGIN IMMEDIATE")
        try:
            result=c.execute("UPDATE users SET password_hash=? WHERE role='proprietaire' AND active=1", (encoded,))
            if result.rowcount != 1:
                raise RuntimeError("Impossible de réinitialiser : propriétaire actif introuvable ou multiple.")
            c.execute("COMMIT")
        except BaseException:
            if c.in_transaction:c.execute("ROLLBACK")
            raise


def current_user(db_path: Path, user_id: int) -> dict | None:
    with closing(connect(db_path)) as c:
        row=c.execute("SELECT id,username,display_name,role,active FROM users WHERE id=?",(user_id,)).fetchone()
        return dict(row) if row and row["active"] else None


def list_users(db_path: Path) -> list[dict]:
    with closing(connect(db_path)) as c:
        return [dict(u) for u in c.execute("SELECT id,username,display_name,role,active,created_at FROM users ORDER BY id")]


def list_audit(db_path: Path) -> list[dict]:
    with closing(connect(db_path)) as c:
        return [dict(row) for row in c.execute("""SELECT a.id,COALESCE(u.username,'système') AS username,a.action,a.target,a.details,a.created_at
            FROM audit_events a LEFT JOIN users u ON u.id=a.user_id ORDER BY a.id DESC LIMIT 100""")]


def write_audit(c: sqlite3.Connection, actor_id: int | None, action: str, target: str, details: str = "") -> None:
    c.execute("INSERT INTO audit_events(user_id,action,target,details,created_at) VALUES(?,?,?,?,?)",
              (actor_id,action,target,details[:200],utc_now()))


def create_user(db_path: Path, actor: dict, data: dict) -> tuple[int,dict]:
    username=data.get("username")
    label=data.get("display_name")
    role=data.get("role")
    password=data.get("password")
    if not isinstance(username,str) or not re.fullmatch(r"[a-z][a-z0-9._-]{2,31}",username):
        return 400,{"error":"Identifiant invalide : minuscules, chiffres, point, tiret, 3-32 caractères."}
    if not isinstance(label,str) or not 2 <= len(label.strip()) <= 80:
        return 400,{"error":"Nom affiché invalide."}
    if role not in ROLES or role=="proprietaire" or (actor["role"]!="proprietaire" and role=="administrateur"):
        return 403,{"error":"Attribution du rôle interdite."}
    try: digest=encode_password(password)
    except ValueError as ex: return 400,{"error":str(ex)}
    with closing(connect(db_path)) as c:
        try:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("INSERT INTO users(username,display_name,role,password_hash,created_at) VALUES(?,?,?,?,?)",
                  (username,label.strip(),role,digest,utc_now()))
            write_audit(c,actor["id"],"user.created",str(row.lastrowid),"role="+role)
            c.execute("COMMIT")
            return 201,{"id":row.lastrowid,"username":username,"role":role}
        except sqlite3.IntegrityError:
            if c.in_transaction:c.execute("ROLLBACK")
            return 409,{"error":"Identifiant déjà utilisé."}
        except BaseException:
            if c.in_transaction:c.execute("ROLLBACK")
            raise


def change_user(db_path: Path, actor: dict, target_id: int, action: str, data: dict) -> tuple[int,dict]:
    if target_id <= 0 or action not in ("deactivate","reset-password"):
        return 400,{"error":"Action invalide."}
    with closing(connect(db_path)) as c:
        try:
            c.execute("BEGIN IMMEDIATE")
            user=c.execute("SELECT id,role,active FROM users WHERE id=?",(target_id,)).fetchone()
            if not user:
                c.execute("ROLLBACK");return 404,{"error":"Compte inconnu."}
            if target_id==actor["id"] or user["role"]=="proprietaire" or (actor["role"]!="proprietaire" and user["role"]=="administrateur"):
                c.execute("ROLLBACK");return 403,{"error":"Modification du compte interdite."}
            if action=="deactivate":
                if user["active"]==0:
                    c.execute("ROLLBACK");return 409,{"error":"Compte déjà désactivé."}
                c.execute("UPDATE users SET active=0 WHERE id=?",(target_id,))
            else:
                try: encoded=encode_password(data.get("password"))
                except ValueError as ex:
                    c.execute("ROLLBACK");return 400,{"error":str(ex)}
                c.execute("UPDATE users SET password_hash=? WHERE id=?",(encoded,target_id))
            write_audit(c,actor["id"],"user."+action,str(target_id))
            c.execute("COMMIT")
            return 200,{"ok":True,"user_id":target_id}
        except BaseException:
            if c.in_transaction:c.execute("ROLLBACK")
            raise


def validate_product(payload: dict) -> tuple[dict | None, str | None]:
    sku = payload.get("sku", "")
    name = payload.get("name", "")
    category = payload.get("category", "")
    unit = payload.get("unit", "unité")
    barcode = payload.get("barcode", "")
    variant = payload.get("variant", "")
    # Preserve leading zeros and permit internal alphanumeric scanner codes.
    if not isinstance(barcode, str) or (barcode.strip() and not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", barcode.strip())):
        return None, "Code-barres invalide (1 à 64 caractères alphanumériques, - ou _)."
    if not isinstance(variant, str) or len(variant.strip()) > 80 or any(ord(ch) < 32 or ord(ch) == 127 for ch in variant):
        return None, "Variante invalide (80 caractères maximum)."
    if not isinstance(sku,str) or not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{1,39}",sku):
        return None,"Référence invalide (2 à 40 caractères, majuscules/chiffres/-/_)."
    if not isinstance(name,str) or not 2 <= len(name.strip()) <= 120:
        return None,"Nom de produit invalide (2 à 120 caractères)."
    if not isinstance(category,str) or not 2 <= len(category.strip()) <= 70:
        return None,"Catégorie invalide."
    if unit not in ("unité","boîte","paquet","rame","lot"):
        return None,"Unité inconnue."
    for key in ("price_fcfa","cost_fcfa","warning_stock","stock"):
        val = payload.get(key, 0)
        if type(val) is not int or not (0 <= val <= 100000000):
            return None,f"Valeur incorrecte : {key}."
    return {"sku":sku,"name":name.strip(),"category":category.strip(),"unit":unit,"barcode":barcode.strip().upper() or None,"variant":variant.strip(),
            "price_fcfa":payload.get("price_fcfa",0),"cost_fcfa":payload.get("cost_fcfa",0),
            "warning_stock":payload.get("warning_stock",0),"stock":payload.get("stock",0)},None


def create_product(db_path: Path, payload: dict, actor_id: int | None = None) -> tuple[int,dict]:
    data,err = validate_product(payload)
    if err: return 400,{"error":err}
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    with closing(connect(db_path)) as c:
        try:
            c.execute("BEGIN IMMEDIATE")
            cur=c.execute("""INSERT INTO products (sku,name,category,unit,price_fcfa,cost_fcfa,warning_stock,stock,active,updated_at,barcode,variant)
                VALUES (:sku,:name,:category,:unit,:price_fcfa,:cost_fcfa,:warning_stock,:stock,1,:now,:barcode,:variant)""", dict(data,now=now))
            new_id=cur.lastrowid
            c.execute("""INSERT INTO price_changes(product_id,user_id,revision,new_price_fcfa,new_cost_fcfa,reason,created_at)
                VALUES (?,?,0,?,?,?,?)""", (new_id,actor_id,data["price_fcfa"],data["cost_fcfa"],"Tarifs à la création",now))
            if data["stock"]:
                c.execute("""INSERT INTO stock_adjustments
                    (request_id,product_id,delta,stock_before,stock_after,reason,created_at)
                    VALUES (?,?,?,?,?,?,?)""", ("INIT_"+secrets.token_hex(16),new_id,data["stock"],0,data["stock"],"Stock initial à la création (démonstration)",now))
            if actor_id: write_audit(c,actor_id,"catalog.created",str(new_id),data["sku"])
            c.execute("COMMIT")
            return 201,{"id":new_id,"sku":data["sku"]}
        except sqlite3.IntegrityError:
            if c.in_transaction:c.execute("ROLLBACK")
            return 409,{"error":"Référence ou code-barres déjà utilisé."}
        except BaseException:
            if c.in_transaction:c.execute("ROLLBACK")
            raise


def read_prices(db_path: Path, product_id: int) -> tuple[int,dict]:
    with closing(connect(db_path)) as c:
        c.execute("BEGIN")
        product=c.execute("SELECT id,sku,name,price_fcfa,cost_fcfa,price_revision FROM products WHERE id=?",(product_id,)).fetchone()
        if not product:
            return 404,{"error":"Produit introuvable."}
        rows=c.execute("""SELECT p.revision,p.old_price_fcfa,p.old_cost_fcfa,p.new_price_fcfa,p.new_cost_fcfa,
            p.reason,p.created_at,u.username FROM price_changes p LEFT JOIN users u ON u.id=p.user_id
            WHERE p.product_id=? ORDER BY p.revision DESC LIMIT 100""",(product_id,)).fetchall()
        return 200,{"product":dict(product),"history":[dict(x) for x in rows]}


def change_prices(db_path: Path, product_id: int, data: dict, actor_id: int) -> tuple[int,dict]:
    price=data.get("price_fcfa")
    cost=data.get("cost_fcfa")
    revision=data.get("expected_revision")
    reason=data.get("reason")
    if any(type(x) is not int or not 0<=x<=100000000 for x in (price,cost)):
        return 400,{"error":"Prix entiers en FCFA, entre 0 et 100 000 000."}
    if type(revision) is not int or revision<0:
        return 400,{"error":"Version de tarif invalide."}
    if not isinstance(reason,str) or not 5<=len(reason.strip())<=200 or any(ord(ch)<32 for ch in reason):
        return 400,{"error":"Motif obligatoire (5 à 200 caractères, une ligne)."}
    reason=reason.strip()
    with closing(connect(db_path)) as c:
        c.execute("BEGIN IMMEDIATE")
        try:
            p=c.execute("SELECT price_fcfa,cost_fcfa,price_revision FROM products WHERE id=?",(product_id,)).fetchone()
            if not p:
                c.execute("ROLLBACK")
                return 404,{"error":"Produit introuvable."}
            if p["price_revision"]!=revision:
                c.execute("ROLLBACK")
                return 409,{"error":"Tarifs modifiés depuis votre lecture. Rechargez les prix et vérifiez les montants."}
            if (price,cost)==(p["price_fcfa"],p["cost_fcfa"]):
                c.execute("ROLLBACK")
                return 400,{"error":"Aucun changement de tarif."}
            now=utc_now()
            c.execute("UPDATE products SET price_fcfa=?,cost_fcfa=?,price_revision=price_revision+1,updated_at=? WHERE id=?",(price,cost,now,product_id))
            c.execute("""INSERT INTO price_changes(product_id,user_id,revision,old_price_fcfa,old_cost_fcfa,new_price_fcfa,new_cost_fcfa,reason,created_at)
                VALUES (?,?,?,?,?,?,?,?,?)""",(product_id,actor_id,revision+1,p["price_fcfa"],p["cost_fcfa"],price,cost,reason,now))
            write_audit(c,actor_id,"catalog.prices_changed",str(product_id),reason)
            c.execute("COMMIT")
            return 200,{"id":product_id,"price_fcfa":price,"cost_fcfa":cost,"price_revision":revision+1}
        except BaseException:
            if c.in_transaction:
                c.execute("ROLLBACK")
            raise


def adjust_stock(db_path: Path, product_id: int, delta: int, reason: str, request_id: str, actor_id: int | None = None) -> tuple[int,dict]:
    if type(product_id) is not int or product_id<=0:return 400,{"error":"Produit invalide."}
    if type(delta) is not int or delta==0 or abs(delta)>1000000:return 400,{"error":"Mouvement de stock invalide."}
    if not isinstance(reason,str) or not 5<=len(reason.strip())<=200:return 400,{"error":"Motif obligatoire (5 à 200 caractères)."}
    if not isinstance(request_id,str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,80}",request_id):
        return 400,{"error":"Identifiant de demande invalide."}
    reason=reason.strip()
    now=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    with closing(connect(db_path)) as c:
        try:
            c.execute("BEGIN IMMEDIATE")
            prev=c.execute("SELECT product_id,delta,reason,stock_after FROM stock_adjustments WHERE request_id=?",(request_id,)).fetchone()
            if prev:
                if prev["product_id"]!=product_id or prev["delta"]!=delta or prev["reason"]!=reason:
                    c.execute("ROLLBACK")
                    return 409,{"error":"Identifiant réutilisé avec des informations différentes."}
                c.execute("COMMIT")
                return 200,{"stock_after":prev["stock_after"],"replayed":True}
            p=c.execute("SELECT stock FROM products WHERE id=?",(product_id,)).fetchone()
            if not p:
                c.execute("ROLLBACK");return 404,{"error":"Produit introuvable."}
            if p["stock"]+delta<0:
                c.execute("ROLLBACK");return 409,{"error":"Stock négatif interdit."}
            result=c.execute("UPDATE products SET stock=stock+?,stock_revision=stock_revision+1,updated_at=? WHERE id=? AND stock+?>=0",(delta,now,product_id,delta))
            if result.rowcount!=1:
                c.execute("ROLLBACK");return 409,{"error":"Stock devenu insuffisant."}
            c.execute("""INSERT INTO stock_adjustments
                (request_id,product_id,delta,stock_before,stock_after,reason,created_at)
                VALUES (?,?,?,?,?,?,?)""",(request_id,product_id,delta,p["stock"],p["stock"]+delta,reason,now))
            if actor_id: write_audit(c,actor_id,"stock.adjusted",str(product_id),f"delta={delta}; motif={reason[:60]}")
            c.execute("COMMIT")
            return 201,{"stock_after":p["stock"]+delta,"replayed":False}
        except BaseException:
            if c.in_transaction:c.execute("ROLLBACK")
            raise


def product_photo(db_path, product_id):
    with closing(connect(db_path)) as c:
        row=c.execute("SELECT photo_png,photo_revision FROM products WHERE id=?",(product_id,)).fetchone()
        if not row:return 404,{"error":"Produit introuvable."}
        return 200,{"png":base64.b64encode(row["photo_png"]).decode("ascii") if row["photo_png"] else None,"revision":row["photo_revision"]}


def set_photo(db_path,product_id,data,actor_id):
    if "png" not in data:return 400,{"error":"Photo absente."}
    try:
        blob=normalize_png(data["png"]) if data["png"] is not None else None
    except ValueError as exc:
        return 400,{"error":str(exc)}
    with closing(connect(db_path)) as c:
        c.execute("BEGIN IMMEDIATE")
        try:
            row=c.execute("SELECT photo_revision FROM products WHERE id=?",(product_id,)).fetchone()
            if not row:
                c.execute("ROLLBACK");return 404,{"error":"Produit introuvable."}
            revision=data.get("expected_revision")
            if type(revision) is not int or revision!=row["photo_revision"]:
                c.execute("ROLLBACK");return 409,{"error":"Photo modifiée. Actualisez le catalogue."}
            c.execute("UPDATE products SET photo_png=?,photo_revision=photo_revision+1 WHERE id=?",(blob,product_id))
            write_audit(c,actor_id,"catalog.photo_changed",str(product_id),"Photo remplacée" if blob else "Photo supprimée")
            c.execute("COMMIT")
            return 200,{"revision":revision+1,"has_photo":bool(blob)}
        except BaseException:
            if c.in_transaction:c.execute("ROLLBACK")
            raise


def count_inventory(db_path,product_id,data,actor_id):
    counted,revision,reason,key=(data.get(k) for k in ("counted","expected_revision","reason","request_id"))
    if type(counted) is not int or not 0<=counted<=100000000 or type(revision) is not int or revision<0:
        return 400,{"error":"Quantité ou version invalide."}
    if not isinstance(reason,str) or not 5<=len(reason.strip())<=200 or any(ord(x)<32 for x in reason):
        return 400,{"error":"Motif obligatoire (5 à 200 caractères)."}
    if not isinstance(key,str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,80}",key):
        return 400,{"error":"Identifiant de demande invalide."}
    reason=reason.strip()
    with closing(connect(db_path)) as c:
        c.execute("BEGIN IMMEDIATE")
        try:
            prev=c.execute("SELECT * FROM inventory_counts WHERE request_id=?",(key,)).fetchone()
            if prev:
                if (prev["product_id"],prev["counted"],prev["expected_revision"],prev["reason"],prev["user_id"])!=(product_id,counted,revision,reason,actor_id):
                    c.execute("ROLLBACK");return 409,{"error":"Identifiant déjà utilisé."}
                c.execute("COMMIT");return 200,{"stock_after":prev["counted"],"delta":prev["delta"],"replayed":True}
            p=c.execute("SELECT stock,stock_revision FROM products WHERE id=?",(product_id,)).fetchone()
            if not p:
                c.execute("ROLLBACK");return 404,{"error":"Produit introuvable."}
            if p["stock_revision"]!=revision:
                c.execute("ROLLBACK");return 409,{"error":"Stock modifié depuis le début du comptage. Recomptez."}
            delta=counted-p["stock"];now=utc_now()
            cur=c.execute("""INSERT INTO inventory_counts(request_id,product_id,user_id,expected_revision,stock_before,counted,delta,reason,created_at)
                VALUES (?,?,?,?,?,?,?,?,?)""",(key,product_id,actor_id,revision,p["stock"],counted,delta,reason,now))
            # Every confirmed count advances the revision, even if no adjustment is required.
            c.execute("UPDATE products SET stock=?,stock_revision=stock_revision+1,updated_at=? WHERE id=?",(counted,now,product_id))
            if delta:
                c.execute("""INSERT INTO stock_adjustments(request_id,product_id,delta,stock_before,stock_after,reason,created_at)
                    VALUES (?,?,?,?,?,?,?)""",("INV_"+secrets.token_hex(20),product_id,delta,p["stock"],counted,reason,now))
            write_audit(c,actor_id,"stock.inventory_count",str(cur.lastrowid),f"Produit {product_id}; écart {delta}")
            c.execute("COMMIT")
            return 201,{"stock_after":counted,"delta":delta,"replayed":False}
        except BaseException:
            if c.in_transaction:c.execute("ROLLBACK")
            raise


def list_inventory(db_path):
    with closing(connect(db_path)) as c:
        return [dict(row) for row in c.execute("""SELECT i.id,p.sku,i.stock_before,i.counted,i.delta,i.reason,i.created_at,u.username
            FROM inventory_counts i JOIN products p ON p.id=i.product_id JOIN users u ON u.id=i.user_id ORDER BY i.id DESC LIMIT 100""")]


def list_stock_adjustments(db_path: Path) -> list[dict]:
    with closing(connect(db_path)) as c:
        return [dict(row) for row in c.execute("""SELECT a.id,p.sku,p.name,a.delta,a.stock_before,a.stock_after,a.reason,a.created_at
            FROM stock_adjustments a JOIN products p ON p.id=a.product_id ORDER BY a.id DESC LIMIT 50""")]


def get_products(db_path: Path) -> list[dict]:
    with closing(connect(db_path)) as c:
        return [dict(x) for x in c.execute("SELECT id,sku,name,category,unit,price_fcfa,cost_fcfa,stock,warning_stock,active,barcode,variant,price_revision,stock_revision,photo_revision,CASE WHEN photo_png IS NULL THEN 0 ELSE 1 END AS has_photo FROM products ORDER BY id")]


def get_sales(db_path: Path) -> list[dict]:
    with closing(connect(db_path)) as c:
        return [dict(x) for x in c.execute("""SELECT s.id, s.product_id, p.name AS product_name, s.quantity,
                s.price_fcfa, s.total_fcfa, s.created_at
                FROM sales s JOIN products p ON p.id=s.product_id ORDER BY s.id DESC LIMIT 25""")]


def stats(db_path: Path) -> dict:
    with closing(connect(db_path)) as c:
        products = c.execute("SELECT COUNT(*), SUM(CASE WHEN stock<=warning_stock THEN 1 ELSE 0 END) FROM products").fetchone()
        sales = c.execute("SELECT COUNT(*), COALESCE(SUM(total_fcfa),0) FROM sales").fetchone()
        return {"products": products[0], "warnings": products[1], "sales": sales[0], "revenue_fcfa": sales[1]}


def sell(db_path: Path, product_id: int, qty: int, request_id: str, actor_id: int | None = None, expected_price_fcfa: int | None = None) -> tuple[int, dict]:
    """Atomic demo sale. BEGIN IMMEDIATE serializes simultaneous writers across threads/PCs."""
    if type(product_id) is not int or product_id <= 0:
        return 400, {"error": "Produit invalide."}
    if type(qty) is not int or not (1 <= qty <= 1000):
        return 400, {"error": "La quantité doit être comprise entre 1 et 1 000."}
    if not isinstance(request_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,80}", request_id):
        return 400, {"error": "Identifiant de demande invalide."}
    if expected_price_fcfa is not None and (type(expected_price_fcfa) is not int or not 0 <= expected_price_fcfa <= 100000000):
        return 400, {"error":"Prix affiché invalide."}
    with closing(connect(db_path)) as c:
        try:
            c.execute("BEGIN IMMEDIATE")
            existing = c.execute("SELECT * FROM sales WHERE request_id=?", (request_id,)).fetchone()
            if existing:
                if existing["product_id"] != product_id or existing["quantity"] != qty or (expected_price_fcfa is not None and existing["price_fcfa"] != expected_price_fcfa):
                    c.execute("ROLLBACK")
                    return 409, {"error": "Cet identifiant a déjà été utilisé pour une autre vente."}
                p = c.execute("SELECT stock FROM products WHERE id=?", (product_id,)).fetchone()
                c.execute("COMMIT")
                return 200, {"id": existing["id"], "receipt": f'V-{existing["id"]:06d}',
                             "total_fcfa": existing["total_fcfa"], "stock_now": p["stock"], "replayed": True}
            product = c.execute("SELECT id,price_fcfa,stock,active FROM products WHERE id=?", (product_id,)).fetchone()
            if not product:
                c.execute("ROLLBACK")
                return 404, {"error": "Produit introuvable."}
            if not product["active"]:
                c.execute("ROLLBACK")
                return 409, {"error": "Produit désactivé : vente interdite."}
            if expected_price_fcfa is not None and product["price_fcfa"]!=expected_price_fcfa:
                c.execute("ROLLBACK")
                return 409, {"error":"Prix modifié : actualisez et confirmez le nouveau montant."}
            if product["stock"] < qty:
                c.execute("ROLLBACK")
                return 409, {"error": f'Stock insuffisant : {product["stock"]} disponible(s).', "stock_now": product["stock"]}
            result = c.execute("UPDATE products SET stock=stock-?,stock_revision=stock_revision+1 WHERE id=? AND stock>=?", (qty, product_id, qty))
            if result.rowcount != 1:
                c.execute("ROLLBACK")
                return 409, {"error": "Stock devenu insuffisant."}
            now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
            cur = c.execute("INSERT INTO sales(request_id,product_id,quantity,price_fcfa,total_fcfa,created_at) VALUES(?,?,?,?,?,?)",
                            (request_id, product_id, qty, product["price_fcfa"], product["price_fcfa"] * qty, now))
            sale_id = cur.lastrowid
            c.execute("INSERT INTO stock_movements(sale_id,product_id,delta,created_at) VALUES(?,?,?,?)",
                      (sale_id, product_id, -qty, now))
            remaining = c.execute("SELECT stock FROM products WHERE id=?", (product_id,)).fetchone()[0]
            if actor_id: write_audit(c,actor_id,"sale.created",str(sale_id),f"produit={product_id}; qte={qty}")
            c.execute("COMMIT")
            return 201, {"id": sale_id, "receipt": f"V-{sale_id:06d}",
                         "total_fcfa": product["price_fcfa"] * qty, "stock_now": remaining, "replayed": False}
        except BaseException:
            if c.in_transaction:
                c.execute("ROLLBACK")
            raise


class AuthStore:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.sessions: dict[str, tuple[int,float]] = {}
        self.failures: dict[str, deque[float]] = defaultdict(deque)
        self.lock = threading.Lock()
        self.dummy_hash = encode_password("DummyPassword!Fallback13579")

    def login(self, username: str, password: str, peer: str) -> tuple[int,dict]:
        if not isinstance(username,str) or not isinstance(password,str) or len(username)>80 or len(password)>128:
            return 400,{"error":"Identifiant ou mot de passe invalide."}
        username=username.strip().lower()
        key = peer + ":" + username
        with self.lock:
            now=time.monotonic()
            for k in (peer, key):
                attempts=self.failures[k]
                while attempts and now-attempts[0]>600: attempts.popleft()
                if len(attempts)>=5:
                    return 429,{"error":"Trop d'essais de connexion. Réessayez plus tard."}
        with closing(connect(self.db_path)) as c:
            user=c.execute("SELECT id,username,display_name,role,password_hash,active FROM users WHERE username=?",(username,)).fetchone()
        verified=verify_password(password, user["password_hash"] if user else self.dummy_hash)
        if not user or not user["active"] or not verified:
            with self.lock:
                self.failures[peer].append(time.monotonic())
                self.failures[key].append(time.monotonic())
            return 401,{"error":"Identifiant ou mot de passe incorrect."}
        token=secrets.token_urlsafe(32)
        with self.lock:
            self.failures[peer].clear();self.failures[key].clear()
            self.sessions[token]=(user["id"],time.monotonic()+1800)
        return 200,{"token":token,"expires_in":1800,"username":user["username"],"role":user["role"]}

    def get_user(self, token: str) -> dict | None:
        with self.lock:
            value=self.sessions.get(token)
            if not value:return None
            user_id,expiry=value
            if expiry<=time.monotonic():
                self.sessions.pop(token,None)
                return None
        return current_user(self.db_path,user_id)

    def logout(self, token: str) -> None:
        with self.lock:self.sessions.pop(token,None)

    def revoke_user(self, user_id: int) -> None:
        with self.lock:
            self.sessions={key:value for key,value in self.sessions.items() if value[0]!=user_id}


class PocHTTPServer(ThreadingHTTPServer):
    daemon_threads=True
    allow_reuse_address=True

    def __init__(self, addr, db_path: Path, password: str | None = None):
        init_db(db_path)
        if password:
            initial_owner(db_path,password)
        elif not list_users(db_path):
            raise RuntimeError("Premier démarrage : un mot de passe propriétaire doit être défini localement.")
        super().__init__(addr,PocHandler)
        self.db_path=db_path
        self.auth=AuthStore(db_path)


class PocHandler(BaseHTTPRequestHandler):
    server: PocHTTPServer
    protocol_version="HTTP/1.0"

    def log_message(self, fmt, *args):
        path=urlparse(self.path).path
        sys.stderr.write(f"[{dt.datetime.now().isoformat(timespec='seconds')}] {self.client_address[0]} {self.command} {path}\n")

    def send_data(self, code: int, payload: bytes, content_type: str):
        self.send_response(code)
        self.send_header("Content-Type",content_type)
        self.send_header("Content-Length",str(len(payload)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(payload)

    def json(self,code: int,data):
        b=json.dumps(data,ensure_ascii=False).encode("utf-8")
        self.send_data(code,b,"application/json; charset=utf-8")

    def auth_token(self) -> str | None:
        bearer=self.headers.get("Authorization", "")
        return bearer[7:] if bearer.startswith("Bearer ") else None

    def authenticated(self) -> dict | None:
        token=self.auth_token()
        return self.server.auth.get_user(token) if token else None

    def protected(self, permission: str | None = None) -> dict | None:
        user=self.authenticated()
        if not user:
            self.json(401,{"error":"Session absente, expirée ou révoquée."})
            return None
        if permission and permission not in PERMISSIONS[user["role"]]:
            self.json(403,{"error":"Accès interdit : droits insuffisants."})
            return None
        return user

    def read_json(self, max_bytes=4096) -> dict | None:
        if not self.headers.get("Content-Type","").lower().startswith("application/json"):
            self.json(415,{"error":"Format JSON requis."});return None
        try:
            size=int(self.headers.get("Content-Length",0))
            if size<2 or size>max_bytes:
                self.json(413,{"error":"JSON invalide ou trop volumineux."});return None
            data=json.loads(self.rfile.read(size))
            if not isinstance(data,dict):raise ValueError("not object")
            return data
        except (ValueError,UnicodeDecodeError,json.JSONDecodeError):
            self.json(400,{"error":"JSON invalide."});return None

    def do_GET(self):
        path=urlparse(self.path).path
        if path=="/api/health":
            try:
                with closing(connect(self.server.db_path)) as c:c.execute("SELECT 1")
                self.json(200,{"ok":True,"version":VERSION})
            except sqlite3.Error:self.json(503,{"ok":False})
            return
        if path.startswith("/api/"):
            permission={"/api/products":"products:read", "/api/sales":"sales:read", "/api/stats":"finance:read",
                        "/api/stock-adjustments":"stock:read", "/api/inventory":"stock:read", "/api/users":"users:read", "/api/audit":"audit:read"}.get(path)
            price_match=re.fullmatch(r"/api/catalog/products/([1-9][0-9]*)/prices",path)
            photo_match=re.fullmatch(r"/api/catalog/products/([1-9][0-9]*)/photo",path)
            if photo_match: permission="products:read"
            if price_match: permission="prices:manage"
            user=self.protected(permission)
            if not user:return
            if path=="/api/me":
                self.json(200,{"id":user["id"],"username":user["username"],"display_name":user["display_name"],"role":user["role"],"permissions":PERMISSIONS[user["role"]],"demo":True,"version":VERSION})
            elif path=="/api/products":
                values=get_products(self.server.db_path)
                if user["role"]!="proprietaire":
                    for p in values:p.pop("cost_fcfa",None)
                self.json(200,{"products":values})
            elif photo_match:
                code,result=product_photo(self.server.db_path,int(photo_match.group(1)))
                self.json(code,result)
            elif path=="/api/inventory":self.json(200,{"counts":list_inventory(self.server.db_path)})
            elif price_match:
                code,result=read_prices(self.server.db_path,int(price_match.group(1)))
                self.json(code,result)
            elif path=="/api/sales":self.json(200,{"sales":get_sales(self.server.db_path)})
            elif path=="/api/stats":self.json(200,{"stats":stats(self.server.db_path)})
            elif path=="/api/stock-adjustments":self.json(200,{"adjustments":list_stock_adjustments(self.server.db_path)})
            elif path=="/api/users":self.json(200,{"users":list_users(self.server.db_path)})
            elif path=="/api/audit":self.json(200,{"audit":list_audit(self.server.db_path)})
            else:self.json(404,{"error":"Route API inconnue."})
            return
        assets={"/":"index.html","/index.html":"index.html","/style.css":"style.css","/app.js":"app.js","/logo.jpeg":"logo.jpeg"}
        filename=assets.get(path)
        if not filename:
            self.send_data(404,b"Not found","text/plain; charset=utf-8");return
        file=WEB_DIR/filename
        blob=file.read_bytes()
        typ={".js":"application/javascript", ".css":"text/css", ".html":"text/html", ".jpeg":"image/jpeg"}[file.suffix]
        self.send_data(200,blob,typ+("; charset=utf-8" if typ.startswith(("text/","application/")) else ""))

    def do_POST(self):
        path=urlparse(self.path).path
        if path=="/api/auth/login":
            data=self.read_json()
            if data is None:return
            code,result=self.server.auth.login(data.get("username"),data.get("password"),self.client_address[0])
            self.json(code,result);return
        if path=="/api/login":
            self.json(410,{"error":"Connexion partagée J03-A désactivée. Utilisez votre compte nominatif."});return
        if path=="/api/logout":
            user=self.protected()
            if not user:return
            self.server.auth.logout(self.auth_token())
            self.json(200,{"ok":True});return
        perm = "sales:create" if path=="/api/sales" else "catalog:create" if path in ("/api/catalog/products", "/api/users") else None
        if path=="/api/users": perm="users:manage"
        match=re.fullmatch(r"/api/catalog/products/([1-9][0-9]*)/adjust-stock",path)
        account_action=re.fullmatch(r"/api/users/([1-9][0-9]*)/(deactivate|reset-password)",path)
        price_match=re.fullmatch(r"/api/catalog/products/([1-9][0-9]*)/prices",path)
        photo_match=re.fullmatch(r"/api/catalog/products/([1-9][0-9]*)/photo",path)
        count_match=re.fullmatch(r"/api/catalog/products/([1-9][0-9]*)/inventory",path)
        if photo_match: perm="catalog:create"
        if count_match: perm="stock:adjust"
        if price_match: perm="prices:manage"
        if match: perm="stock:adjust"
        if account_action:perm="users:manage"
        user=self.protected(perm)
        if not user:return
        if path=="/api/sales":
            data=self.read_json()
            if data is None:return
            code,result=sell(self.server.db_path,data.get("product_id"),data.get("quantity"),data.get("request_id"),user["id"],data.get("expected_price_fcfa"))
        elif path=="/api/catalog/products":
            data=self.read_json()
            if data is None:return
            code,result=create_product(self.server.db_path,data,user["id"])
        elif path=="/api/users":
            data=self.read_json()
            if data is None:return
            code,result=create_user(self.server.db_path,user,data)
        elif photo_match:
            data=self.read_json(1_000_000)
            if data is None:return
            code,result=set_photo(self.server.db_path,int(photo_match.group(1)),data,user["id"])
        elif count_match:
            data=self.read_json()
            if data is None:return
            code,result=count_inventory(self.server.db_path,int(count_match.group(1)),data,user["id"])
        elif price_match:
            data=self.read_json()
            if data is None:return
            code,result=change_prices(self.server.db_path,int(price_match.group(1)),data,user["id"])
        elif match:
            data=self.read_json()
            if data is None:return
            code,result=adjust_stock(self.server.db_path,int(match.group(1)),data.get("delta"),data.get("reason"),data.get("request_id"),user["id"])
        elif account_action:
            data=self.read_json()
            if data is None:return
            uid=int(account_action.group(1))
            code,result=change_user(self.server.db_path,user,uid,account_action.group(2),data)
            if code==200:self.server.auth.revoke_user(uid)
        else:
            self.json(404,{"error":"Route API inconnue."});return
        self.json(code,result)


def backup(db_path: Path, dst: Path) -> None:
    init_db(db_path)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.resolve() == db_path.resolve():
        raise ValueError("La sauvegarde doit être un fichier différent de la base.")
    if dst.exists():
        raise FileExistsError("Un fichier de sauvegarde existe déjà à cet emplacement.")
    with closing(connect(db_path)) as source, closing(sqlite3.connect(str(dst))) as target:
        source.backup(target)
        target.execute("PRAGMA quick_check")


def main():
    ap=argparse.ArgumentParser(description="J04-C — photos et inventaire (démo uniquement)")
    ap.add_argument("--host",default="0.0.0.0")
    ap.add_argument("--port",type=int,default=8765)
    ap.add_argument("--db",type=Path,default=data_path()/"ouatt_j04c.db")
    ap.add_argument("--backup",type=Path,help="Sauvegarder la base fictive")
    ap.add_argument("--reset-owner",action="store_true",help="Réinitialisation propriétaire HORS LIGNE, serveur arrêté")
    args=ap.parse_args()
    # Protect earlier installations even when the new module is launched with --db.
    args.db = args.db.expanduser().resolve()
    if any(part.upper() in ("OUATT_LIBRAIRIE_J03C", "OUATT_LIBRAIRIE_J03B", "OUATT_LIBRAIRIE_J03A", "OUATT_LIBRAIRIE_J04A", "OUATT_LIBRAIRIE_J04B") for part in args.db.parts) or args.db.name.lower() in ("ouatt_j03c.db", "ouatt_j03b.db", "ouatt_j03a.db", "ouatt_j04a.db", "ouatt_j04b.db"):
        ap.error("Base d'un lot antérieur interdite. Utiliser une nouvelle base ou une copie renommée.")
    if args.backup:
        backup(args.db,args.backup)
        print(f"Sauvegarde créée : {args.backup}")
        return
    init_db(args.db)
    if args.reset_owner:
        new_pw=secrets.token_urlsafe(18)
        reset_owner_password(args.db,new_pw)
        print("NOUVEAU MOT DE PASSE PROPRIÉTAIRE (à garder privé) :",new_pw,flush=True)
        print("Relancez ensuite normalement. Veillez à fermer le serveur avant cette opération.")
        return
    first=not list_users(args.db)
    pw=secrets.token_urlsafe(18) if first else None
    if first:
        initial_owner(args.db,pw)
    with PocHTTPServer((args.host,args.port),args.db) as server:
        print("\nLibrairie du Bord Chez Ouatt — J04-C TEST : NE PAS UTILISER EN PRODUCTION",flush=True)
        print(f"URL locale : http://127.0.0.1:{server.server_port}",flush=True)
        print("Base séparée J04-C :",args.db,flush=True)
        if first:
            print("IDENTIFIANT PROPRIÉTAIRE : proprietaire",flush=True)
            print("MOT DE PASSE INITIAL (AFFICHÉ UNE SEULE FOIS) :",pw,flush=True)
            print("Conservez-le en lieu sûr. En cas de perte, arrêter le serveur et utiliser --reset-owner.",flush=True)
        else:
            print("Utilisez le mot de passe propriétaire conservé au premier démarrage.",flush=True)
        print("Ne pas publier le port 8765. Données fictives uniquement.",flush=True)
        try:server.serve_forever(poll_interval=0.1)
        except KeyboardInterrupt:print("Arrêt demandé.",flush=True)


if __name__=="__main__":
    main()