from datetime import datetime
import hashlib
import os
from pathlib import Path
import re
import sqlite3

from app.paths import USERS_DIR
from encryption.encoder import VaultDecryptionError, vault_encoder

_WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
_UNSAFE_FILENAME_CHARS = set('<>:"/\\|?*')


def _now_timestamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _is_safe_legacy_stem(username: str) -> bool:
    if not username or username in {".", ".."}:
        return False
    if username.endswith((" ", ".")):
        return False
    if any(ord(ch) < 32 or ch in _UNSAFE_FILENAME_CHARS for ch in username):
        return False
    stem = username.split(".")[0].upper()
    return stem not in _WINDOWS_RESERVED_NAMES


def vault_db_path(username: str, users_dir: Path | None = None) -> Path:
    """Resolve a safe per-user vault database path inside ``users_dir``."""
    if not isinstance(username, str) or not username.strip():
        raise ValueError("Username cannot be empty.")

    base_dir = (users_dir if users_dir is not None else USERS_DIR).resolve()

    # Keep opening existing vaults created under the older <username>.db naming
    # only when the username is a safe single filename component.
    if _is_safe_legacy_stem(username):
        legacy_path = (base_dir / f"{username}.db").resolve()
        if legacy_path.parent == base_dir and legacy_path.exists():
            return legacy_path

    prefix = re.sub(r"[^A-Za-z0-9_-]+", "_", username).strip("_")[:24] or "vault"
    if prefix.split(".")[0].upper() in _WINDOWS_RESERVED_NAMES:
        prefix = f"v_{prefix}"
    digest = hashlib.sha256(username.encode("utf-8")).hexdigest()[:16]
    safe_path = (base_dir / f"{prefix}_{digest}.db").resolve()
    if safe_path.parent != base_dir:
        raise ValueError("Invalid vault path.")
    return safe_path


class user_database:
    def __init__(self, name_of_db, vault_key, db_path=None) -> None:
        self.name_of_db = os.fspath(
            db_path if db_path is not None else vault_db_path(name_of_db)
        )
        self.name_of_table = "password_table"
        self.db_insert = (
            f"INSERT INTO {self.name_of_table} "
            "(account, account_hash, user_email, password, url, notes, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)"
        )
        self.db_delete = f"DELETE FROM {self.name_of_table} WHERE account_hash = ?"
        self.db_delete_by_id = f"DELETE FROM {self.name_of_table} WHERE id = ?"
        self.db_connect = (
            "SELECT name FROM sqlite_master "
            f"WHERE type='table' AND name='{self.name_of_table}'"
        )
        self.db_create = f"""
            CREATE TABLE IF NOT EXISTS {self.name_of_table} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account BLOB NOT NULL,
                account_hash TEXT NOT NULL UNIQUE,
                user_email BLOB NOT NULL,
                password BLOB NOT NULL,
                url BLOB,
                notes BLOB,
                updated_at BLOB
            )
        """
        self.encoder = vault_encoder(vault_key)
        self.create_or_connect_dbs()

    def create_or_connect_dbs(self):
        os.makedirs(os.path.dirname(self.name_of_db) or ".", exist_ok=True)
        try:
            with sqlite3.connect(self.name_of_db) as connection:
                if not connection.execute(self.db_connect).fetchone():
                    connection.execute(self.db_create)
                    return

                columns = {
                    row[1]: row
                    for row in connection.execute(
                        f"PRAGMA table_info({self.name_of_table})"
                    )
                }
                v3_columns = {
                    "id",
                    "account",
                    "account_hash",
                    "user_email",
                    "password",
                    "url",
                    "notes",
                    "updated_at",
                }
                if v3_columns.issubset(columns) and columns["id"][5]:
                    return

                v3_core_columns = {
                    "id",
                    "account",
                    "account_hash",
                    "user_email",
                    "password",
                }
                if v3_core_columns.issubset(columns) and columns["id"][5]:
                    self._migrate_add_optional_columns(connection, columns)
                    return

                legacy_v2_columns = {"account", "user_email", "password"}
                if (
                    legacy_v2_columns.issubset(columns)
                    and columns["account"][5]
                ):
                    self._migrate_plaintext_accounts(connection)
                    return

                raise RuntimeError(
                    "The existing vault database uses the old key format. "
                    "Back it up and create a new vault database."
                )
        except sqlite3.Error as exc:
            raise RuntimeError(
                f"Could not initialize database '{self.name_of_db}'"
            ) from exc

    def _migrate_add_optional_columns(
        self, connection: sqlite3.Connection, existing_columns: dict
    ) -> None:
        for column in ("url", "notes", "updated_at"):
            if column not in existing_columns:
                connection.execute(
                    f"ALTER TABLE {self.name_of_table} ADD COLUMN {column} BLOB"
                )

    def _migrate_plaintext_accounts(self, connection: sqlite3.Connection) -> None:
        """Upgrade plaintext-account vaults to encrypted accounts with an integer ID."""
        rows = connection.execute(
            f"SELECT account, user_email, password FROM {self.name_of_table}"
        ).fetchall()
        migrated_table = f"{self.name_of_table}_migrated"
        connection.execute(
            f"""
            CREATE TABLE {migrated_table} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account BLOB NOT NULL,
                account_hash TEXT NOT NULL UNIQUE,
                user_email BLOB NOT NULL,
                password BLOB NOT NULL,
                url BLOB,
                notes BLOB,
                updated_at BLOB
            )
            """
        )
        for account, encrypted_user, encrypted_password in rows:
            connection.execute(
                f"INSERT INTO {migrated_table} "
                "(account, account_hash, user_email, password, url, notes, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    self.encoder.encode(account),
                    self.encoder.lookup_digest(account),
                    encrypted_user,
                    encrypted_password,
                    None,
                    None,
                    None,
                ),
            )
        connection.execute(f"DROP TABLE {self.name_of_table}")
        connection.execute(
            f"ALTER TABLE {migrated_table} RENAME TO {self.name_of_table}"
        )

    def _decode_optional(self, value: bytes | None) -> str:
        if value is None:
            return ""
        return self.encoder.decode(value)

    def list_entry_summaries(self) -> list[dict]:
        """Return decrypted non-secret metadata for all saved records."""
        try:
            with sqlite3.connect(self.name_of_db) as connection:
                rows = connection.execute(
                    f"SELECT id, account, user_email, url, updated_at "
                    f"FROM {self.name_of_table} ORDER BY id"
                ).fetchall()

            return [
                {
                    "id": entry_id,
                    "account": self.encoder.decode(encrypted_account),
                    "user_email": self.encoder.decode(encrypted_user),
                    "url": self._decode_optional(encrypted_url),
                    "updated_at": self._decode_optional(encrypted_updated),
                }
                for (
                    entry_id,
                    encrypted_account,
                    encrypted_user,
                    encrypted_url,
                    encrypted_updated,
                ) in rows
            ]
        except VaultDecryptionError as exc:
            raise RuntimeError(
                "Could not decrypt password records. The vault may be corrupted."
            ) from exc
        except sqlite3.Error as exc:
            raise RuntimeError("Could not read password records") from exc

    def list_entries_with_ids(self) -> list[tuple[int, str, str]]:
        """Return ``(id, account, user_email)`` tuples for all saved records."""
        return [
            (entry["id"], entry["account"], entry["user_email"])
            for entry in self.list_entry_summaries()
        ]

    def list_entries(self):
        return [
            (entry["account"], entry["user_email"])
            for entry in self.list_entry_summaries()
        ]

    def _get_entry_where(self, clause: str, param: object) -> dict | None:
        try:
            with sqlite3.connect(self.name_of_db) as connection:
                row = connection.execute(
                    f"SELECT id, account, user_email, password, url, notes, updated_at "
                    f"FROM {self.name_of_table} WHERE {clause}",
                    (param,),
                ).fetchone()
        except sqlite3.Error as exc:
            raise RuntimeError("Could not retrieve password") from exc

        if row is None:
            return None
        try:
            return {
                "id": row[0],
                "account": self.encoder.decode(row[1]),
                "user_email": self.encoder.decode(row[2]),
                "password": self.encoder.decode(row[3]),
                "url": self._decode_optional(row[4]),
                "notes": self._decode_optional(row[5]),
                "updated_at": self._decode_optional(row[6]),
            }
        except VaultDecryptionError as exc:
            raise RuntimeError(
                "Could not decrypt password record. The vault may be corrupted."
            ) from exc

    def get_entry(self, account: str) -> dict | None:
        """Decrypt and return a full entry dictionary by account name."""
        return self._get_entry_where(
            "account_hash = ?",
            self.encoder.lookup_digest(account),
        )

    def get_entry_by_id(self, entry_id: int) -> dict | None:
        """Decrypt and return a full entry dictionary by surrogate row ID."""
        return self._get_entry_where("id = ?", entry_id)

    def get_password(self, account):
        """Decrypt and return one password for an authenticated vault user."""
        entry = self.get_entry(account)
        return entry["password"] if entry is not None else None

    def get_password_by_id(self, entry_id: int) -> str | None:
        """Decrypt and return one password by surrogate row ID."""
        entry = self.get_entry_by_id(entry_id)
        return entry["password"] if entry is not None else None

    def submit(self, account, user_email, password, url: str = "", notes: str = ""):
        timestamp = _now_timestamp()
        try:
            with sqlite3.connect(self.name_of_db) as connection:
                cursor = connection.execute(
                    self.db_insert,
                    (
                        self.encoder.encode(account),
                        self.encoder.lookup_digest(account),
                        self.encoder.encode(user_email),
                        self.encoder.encode(password),
                        self.encoder.encode(url),
                        self.encoder.encode(notes),
                        self.encoder.encode(timestamp),
                    ),
                )
                return cursor.lastrowid
        except sqlite3.IntegrityError as exc:
            raise ValueError("Account already exists") from exc
        except sqlite3.Error as exc:
            raise RuntimeError("Could not save password record") from exc

    def delete(self, account):
        try:
            with sqlite3.connect(self.name_of_db) as connection:
                cursor = connection.execute(
                    self.db_delete, (self.encoder.lookup_digest(account),)
                )
        except sqlite3.Error as exc:
            raise RuntimeError("Could not delete password record") from exc
        if cursor.rowcount == 0:
            raise ValueError("Account not found.")

    def delete_by_id(self, entry_id: int) -> None:
        try:
            with sqlite3.connect(self.name_of_db) as connection:
                cursor = connection.execute(self.db_delete_by_id, (entry_id,))
        except sqlite3.Error as exc:
            raise RuntimeError("Could not delete password record") from exc
        if cursor.rowcount == 0:
            raise ValueError("Account not found.")

    def update(
        self,
        account,
        user_email,
        password,
        url: str | None = None,
        notes: str | None = None,
    ):
        assignments = [
            "user_email = ?",
            "password = ?",
            "updated_at = ?",
        ]
        params: list[object] = [
            self.encoder.encode(user_email),
            self.encoder.encode(password),
            self.encoder.encode(_now_timestamp()),
        ]
        if url is not None:
            assignments.append("url = ?")
            params.append(self.encoder.encode(url))
        if notes is not None:
            assignments.append("notes = ?")
            params.append(self.encoder.encode(notes))
        params.append(self.encoder.lookup_digest(account))

        try:
            with sqlite3.connect(self.name_of_db) as connection:
                cursor = connection.execute(
                    f"UPDATE {self.name_of_table} SET {', '.join(assignments)} "
                    "WHERE account_hash = ?",
                    params,
                )
        except sqlite3.Error as exc:
            raise RuntimeError("Could not update password record") from exc
        if cursor.rowcount == 0:
            raise ValueError("Account not found.")

    def update_by_id(
        self,
        entry_id: int,
        account: str,
        user_email: str,
        password: str,
        url: str | None = None,
        notes: str | None = None,
    ) -> None:
        """Update an entry by surrogate ID, allowing account renaming."""
        assignments = [
            "account = ?",
            "account_hash = ?",
            "user_email = ?",
            "password = ?",
            "updated_at = ?",
        ]
        params: list[object] = [
            self.encoder.encode(account),
            self.encoder.lookup_digest(account),
            self.encoder.encode(user_email),
            self.encoder.encode(password),
            self.encoder.encode(_now_timestamp()),
        ]
        if url is not None:
            assignments.append("url = ?")
            params.append(self.encoder.encode(url))
        if notes is not None:
            assignments.append("notes = ?")
            params.append(self.encoder.encode(notes))
        params.append(entry_id)

        try:
            with sqlite3.connect(self.name_of_db) as connection:
                cursor = connection.execute(
                    f"UPDATE {self.name_of_table} SET {', '.join(assignments)} "
                    "WHERE id = ?",
                    params,
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError("Account already exists") from exc
        except sqlite3.Error as exc:
            raise RuntimeError("Could not update password record") from exc
        if cursor.rowcount == 0:
            raise ValueError("Account not found.")
