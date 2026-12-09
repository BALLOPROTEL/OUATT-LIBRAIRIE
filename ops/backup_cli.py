#!/usr/bin/env python3
"""J03-C: sauvegardes SQLite vérifiables des DONNÉES FICTIVES.

Utilise l'API sqlite3.backup pour obtenir un instantané cohérent, même en mode WAL.
Le point de restauration est toujours créé dans un NOUVEAU fichier : jamais
remplacer la base en cours de service à partir de cet outil de démonstration.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import secrets
import shutil
import sqlite3
import sys
from contextlib import closing
from pathlib import Path


class BackupError(RuntimeError):
    """Échec contrôlé d'opération de sauvegarde."""


def require_file(path: Path) -> Path:
    path = path.expanduser().resolve()
    if not path.is_file() or path.stat().st_size == 0:
        raise BackupError(f"Base/sauvegarde absente ou vide : {path}")
    return path


def digest_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def integrity_check(path: Path) -> tuple[int, str]:
    """Ne jamais créer par inadvertance la base absente quand on vérifie."""
    path = require_file(path)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as conn:
        check = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if check != "ok":
            raise BackupError(f"Intégrité SQLite en échec : {check}")
        version = int(conn.execute("PRAGMA user_version").fetchone()[0])
    return version, check


def create_exclusive_file(path: Path) -> None:
    """Réservation atomique du nom : interdiction d'écraser une sauvegarde."""
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)


def snapshot(db: Path, folder: Path) -> tuple[Path, Path]:
    db = require_file(db)
    if db.parent.resolve() == folder.expanduser().resolve():
        raise BackupError("Choisir un dossier de sauvegarde DISTINCT du dossier de la base.")
    integrity_check(db)
    folder = folder.expanduser().resolve()
    folder.mkdir(parents=True, exist_ok=True)
    label = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    name = f"OUATT_DEMO_{label}_{secrets.token_hex(4)}.db"
    destination = folder / name
    manifest = destination.with_suffix(".db.manifest.json")
    create_exclusive_file(destination)
    try:
        # L'API backup SQLite offre un instantané cohérent même si le serveur écrit.
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as source:
            with closing(sqlite3.connect(str(destination))) as target:
                source.backup(target, pages=64, sleep=0.1)
        version, _ = integrity_check(destination)
        payload = {
            "format": "OUATT-J03C-DEMO-1",
            "backup_file": destination.name,
            "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "sha256": digest_file(destination),
            "size_bytes": destination.stat().st_size,
            "sqlite_user_version": version,
            "note": "Données fictives, ne pas utiliser en production.",
        }
        with manifest.open("x", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        verify(destination)
        return destination, manifest
    except BaseException:
        destination.unlink(missing_ok=True)
        manifest.unlink(missing_ok=True)
        raise


def verify(backup: Path) -> dict:
    backup = require_file(backup)
    manifest = backup.with_suffix(".db.manifest.json")
    if not manifest.is_file():
        raise BackupError(f"Manifeste absent : {manifest}")
    try:
        info = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BackupError("Manifeste illisible ou invalide.") from exc
    if info.get("format") != "OUATT-J03C-DEMO-1" or info.get("backup_file") != backup.name:
        raise BackupError("Manifeste non reconnu ou associé à un autre fichier.")
    if info.get("sha256") != digest_file(backup):
        raise BackupError("Empreinte SHA256 incohérente : la sauvegarde a changé.")
    if info.get("size_bytes") != backup.stat().st_size:
        raise BackupError("Taille de la sauvegarde incohérente.")
    version, _ = integrity_check(backup)
    if info.get("sqlite_user_version") != version:
        raise BackupError("Version de schéma incohérente.")
    return info


def restore_copy(backup: Path, destination: Path) -> Path:
    """Restaurer dans un nouveau fichier pour tester SANS ÉCRASER la base active."""
    backup = require_file(backup)
    verify(backup)
    destination = destination.expanduser().resolve()
    if destination == backup:
        raise BackupError("La destination doit être différente de la sauvegarde.")
    if destination.suffix.lower() not in (".db", ".sqlite", ".sqlite3"):
        raise BackupError("La copie restaurée doit avoir l'extension .db, .sqlite ou .sqlite3.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    create_exclusive_file(destination)
    try:
        with closing(sqlite3.connect(backup.as_uri() + "?mode=ro", uri=True)) as source:
            with closing(sqlite3.connect(str(destination))) as target:
                source.backup(target)
        integrity_check(destination)
        if digest_file(destination) != digest_file(backup):
            # SQLite backup peut produire une base équivalente mais binaire différent
            # selon journalisation; le contrôle fonctionnel SQL reste pertinent.
            with closing(sqlite3.connect(backup.as_uri() + "?mode=ro", uri=True)) as a:
                with closing(sqlite3.connect(destination.as_uri() + "?mode=ro", uri=True)) as b:
                    tables = [t[0] for t in a.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
                    for table in tables:
                        # Ces noms proviennent de sqlite_master : on les échappe correctement.
                        q = '"' + table.replace('"', '""') + '"'
                        if a.execute(f"SELECT COUNT(*) FROM {q}").fetchone()[0] != b.execute(f"SELECT COUNT(*) FROM {q}").fetchone()[0]:
                            raise BackupError(f"Nombre de lignes incohérent après restauration : {table}")
        return destination
    except BaseException:
        destination.unlink(missing_ok=True)
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sauvegarde / vérification J03-C — uniquement pour démonstration")
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("backup", help="Créer un instantané cohérent et son manifeste SHA256")
    p.add_argument("--db", required=True, type=Path)
    p.add_argument("--directory", required=True, type=Path)
    p = sub.add_parser("verify", help="Vérifier SHA256, taille et intégrité SQLite")
    p.add_argument("--backup", required=True, type=Path)
    p = sub.add_parser("restore-copy", help="Restaurer sans écraser dans un NOUVEAU fichier")
    p.add_argument("--backup", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.action == "backup":
            database, manifest = snapshot(args.db, args.directory)
            print("SAUVEGARDE OK :", database)
            print("MANIFESTE SHA256 :", manifest)
        elif args.action == "verify":
            result = verify(args.backup)
            print("VÉRIFICATION OK :", result["backup_file"], "SHA256", result["sha256"])
        elif args.action == "restore-copy":
            print("COPIE RESTAURÉE OK :", restore_copy(args.backup, args.output))
        return 0
    except (BackupError, FileExistsError, OSError, sqlite3.Error) as exc:
        print("ERREUR :", exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())