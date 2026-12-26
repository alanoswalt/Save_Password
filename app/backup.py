"""Encrypted vault backup export and restore helpers."""

from __future__ import annotations

from contextlib import closing
import os
from pathlib import Path, PurePosixPath
import shutil
import sqlite3
import tempfile
import zipfile

from app.paths import DATA_DIR


def _snapshot_sqlite(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(source)) as src_conn, closing(
        sqlite3.connect(destination)
    ) as dst_conn:
        src_conn.backup(dst_conn)


def _validate_archive_member(name: str) -> PurePosixPath:
    if "\\" in name or name.startswith("/") or ":" in name:
        raise ValueError(f"Unsafe path in backup archive: '{name}'")
    member = PurePosixPath(name)
    if member.is_absolute() or ".." in member.parts:
        raise ValueError(f"Unsafe path in backup archive: '{name}'")
    if member.parts == ("all_user.db",):
        return member
    if (
        len(member.parts) == 2
        and member.parts[0] == "users"
        and member.parts[1].endswith(".db")
        and member.parts[1] not in {".", "..", ".db"}
    ):
        return member
    raise ValueError(f"Unexpected file in backup archive: '{name}'")


def _validate_all_users_db(db_path: Path) -> None:
    try:
        with closing(sqlite3.connect(db_path)) as connection:
            table = connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='all_user'"
            ).fetchone()
            if not table:
                raise ValueError("Backup archive is missing the 'all_user' table.")
            columns = {
                row[1]
                for row in connection.execute("PRAGMA table_info(all_user)")
            }
    except sqlite3.Error as exc:
        raise ValueError("Backup 'all_user.db' is not a valid SQLite database.") from exc

    required = {"user_email", "salt", "encrypted_vault_key"}
    if not required.issubset(columns):
        raise ValueError("Backup 'all_user.db' uses an unsupported schema.")


def _validate_user_vault_db(db_path: Path) -> None:
    try:
        with closing(sqlite3.connect(db_path)) as connection:
            table = connection.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' AND name='password_table'"
            ).fetchone()
            if not table:
                raise ValueError(
                    f"Backup vault '{db_path.name}' is missing 'password_table'."
                )
    except sqlite3.Error as exc:
        raise ValueError(
            f"Backup vault '{db_path.name}' is not a valid SQLite database."
        ) from exc


def export_vault_backup(
    destination_zip: os.PathLike[str] | str,
    data_dir: os.PathLike[str] | str | None = None,
) -> Path:
    """Export an encrypted ZIP backup of ``all_user.db`` and ``users/*.db``."""
    source_dir = Path(data_dir if data_dir is not None else DATA_DIR).resolve()
    all_users_db = source_dir / "all_user.db"
    if not all_users_db.is_file():
        raise FileNotFoundError("No vault database was found to export.")

    dest_path = Path(destination_zip)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    users_dir = source_dir / "users"

    with tempfile.TemporaryDirectory() as tmp_dir:
        staging = Path(tmp_dir)
        _snapshot_sqlite(all_users_db, staging / "all_user.db")

        user_dbs: list[Path] = []
        if users_dir.is_dir():
            for db_file in sorted(users_dir.glob("*.db")):
                if db_file.is_file():
                    staged_user_db = staging / "users" / db_file.name
                    _snapshot_sqlite(db_file, staged_user_db)
                    user_dbs.append(staged_user_db)

        with zipfile.ZipFile(
            dest_path, mode="w", compression=zipfile.ZIP_DEFLATED
        ) as archive:
            archive.write(staging / "all_user.db", arcname="all_user.db")
            for staged_user_db in user_dbs:
                archive.write(
                    staged_user_db,
                    arcname=f"users/{staged_user_db.name}",
                )

    return dest_path


def import_vault_backup(
    source_zip: os.PathLike[str] | str,
    data_dir: os.PathLike[str] | str | None = None,
) -> int:
    """Validate and restore an encrypted ZIP backup into ``data_dir``."""
    archive_path = Path(source_zip)
    if not archive_path.is_file():
        raise FileNotFoundError("Selected backup archive does not exist.")

    target_dir = Path(data_dir if data_dir is not None else DATA_DIR).resolve()

    with tempfile.TemporaryDirectory() as tmp_dir:
        staging = Path(tmp_dir)
        try:
            with zipfile.ZipFile(archive_path, mode="r") as archive:
                infos = [info for info in archive.infolist() if not info.is_dir()]
                validated_members: list[tuple[zipfile.ZipInfo, PurePosixPath]] = []
                for info in infos:
                    member = _validate_archive_member(info.filename)
                    validated_members.append((info, member))

                if not any(m.parts == ("all_user.db",) for _, m in validated_members):
                    raise ValueError(
                        "Backup archive does not contain 'all_user.db'."
                    )

                for info, member in validated_members:
                    out_path = (staging / Path(*member.parts)).resolve()
                    if not str(out_path).startswith(str(staging.resolve())):
                        raise ValueError("Unsafe backup archive path.")
                    out_path.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(info, "r") as src, open(out_path, "wb") as dst:
                        shutil.copyfileobj(src, dst)
        except zipfile.BadZipFile as exc:
            raise ValueError("The selected file is not a valid ZIP backup.") from exc

        staged_all_users = staging / "all_user.db"
        _validate_all_users_db(staged_all_users)

        staged_users_dir = staging / "users"
        staged_user_dbs = (
            sorted(staged_users_dir.glob("*.db")) if staged_users_dir.is_dir() else []
        )
        for user_db in staged_user_dbs:
            _validate_user_vault_db(user_db)

        target_users_dir = target_dir / "users"
        target_users_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(staged_all_users, target_dir / "all_user.db")

        for existing_db in target_users_dir.glob("*.db"):
            existing_db.unlink()
        for user_db in staged_user_dbs:
            shutil.copy2(user_db, target_users_dir / user_db.name)

    return len(staged_user_dbs)
