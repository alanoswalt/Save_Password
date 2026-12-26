import sqlite3

import pytest
from cryptography.fernet import Fernet

from database.user_db import user_database, vault_db_path
from encryption.encoder import vault_encoder


@pytest.fixture
def user_database_instance(tmp_path):
    return user_database(
        "test_user",
        Fernet.generate_key(),
        db_path=str(tmp_path / "user.db"),
    )


@pytest.mark.user_database
def test_database_is_created(user_database_instance):
    assert user_database_instance.name_of_db

    with sqlite3.connect(user_database_instance.name_of_db) as connection:
        table = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='password_table'"
        ).fetchone()
        columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(password_table)")
        }

    assert table == ("password_table",)
    assert columns == {
        "id",
        "account",
        "account_hash",
        "user_email",
        "password",
        "url",
        "notes",
        "updated_at",
    }


@pytest.mark.user_database
def test_submit_encrypts_account_and_fields(user_database_instance):
    entry_id = user_database_instance.submit(
        "test_account", "test_username", "test_password"
    )
    assert isinstance(entry_id, int)

    with sqlite3.connect(user_database_instance.name_of_db) as connection:
        raw_row = connection.execute(
            "SELECT account, user_email, password FROM password_table WHERE id = ?",
            (entry_id,),
        ).fetchone()

    assert isinstance(raw_row[0], bytes)
    assert raw_row[0] != b"test_account"
    assert user_database_instance.list_entries() == [("test_account", "test_username")]
    assert user_database_instance.get_password("test_account") == "test_password"


@pytest.mark.user_database
def test_duplicate_submit_raises(user_database_instance):
    user_database_instance.submit("Google", "user1", "pass1")

    with pytest.raises(ValueError, match="Account already exists"):
        user_database_instance.submit("Google", "user2", "pass2")


@pytest.mark.user_database
def test_update(user_database_instance):
    user_database_instance.submit("account", "old_user", "old_password")
    user_database_instance.update("account", "new_user", "new_password")

    assert user_database_instance.list_entries() == [("account", "new_user")]
    assert user_database_instance.get_password("account") == "new_password"


@pytest.mark.user_database
def test_update_by_id_renames_account(user_database_instance):
    entry_id = user_database_instance.submit("OldName", "user", "pass1")
    user_database_instance.submit("Existing", "other", "pass2")

    user_database_instance.update_by_id(entry_id, "NewName", "new_user", "new_pass")

    assert user_database_instance.get_password("OldName") is None
    assert user_database_instance.get_password("NewName") == "new_pass"
    assert user_database_instance.list_entries_with_ids() == [
        (entry_id, "NewName", "new_user"),
        (2, "Existing", "other"),
    ]

    with pytest.raises(ValueError, match="Account already exists"):
        user_database_instance.update_by_id(entry_id, "Existing", "u", "p")


@pytest.mark.user_database
def test_update_missing_account_raises(user_database_instance):
    with pytest.raises(ValueError, match="Account not found"):
        user_database_instance.update("missing", "user", "password")

    with pytest.raises(ValueError, match="Account not found"):
        user_database_instance.update_by_id(999, "missing", "user", "password")


@pytest.mark.user_database
def test_get_password(user_database_instance):
    user_database_instance.submit("account", "user", "secret-password")

    assert user_database_instance.get_password("account") == "secret-password"
    assert user_database_instance.get_password("missing") is None


@pytest.mark.user_database
def test_delete(user_database_instance):
    user_database_instance.submit("account", "user", "password")
    user_database_instance.delete("account")

    assert user_database_instance.list_entries() == []
    assert user_database_instance.get_password("account") is None


@pytest.mark.user_database
def test_delete_missing_account_raises(user_database_instance):
    with pytest.raises(ValueError, match="Account not found"):
        user_database_instance.delete("missing")

    with pytest.raises(ValueError, match="Account not found"):
        user_database_instance.delete_by_id(999)


@pytest.mark.user_database
def test_corrupted_ciphertext_raises_runtime_error(user_database_instance):
    entry_id = user_database_instance.submit("account", "user", "secret")

    with sqlite3.connect(user_database_instance.name_of_db) as connection:
        connection.execute(
            "UPDATE password_table SET password = ? WHERE id = ?",
            (b"corrupted-token", entry_id),
        )

    with pytest.raises(RuntimeError, match="Could not decrypt"):
        user_database_instance.get_password("account")

    with sqlite3.connect(user_database_instance.name_of_db) as connection:
        connection.execute(
            "UPDATE password_table SET account = ? WHERE id = ?",
            (b"corrupted-token", entry_id),
        )

    with pytest.raises(RuntimeError, match="Could not decrypt"):
        user_database_instance.list_entries()


@pytest.mark.user_database
def test_migrates_plaintext_account_table(tmp_path):
    db_file = tmp_path / "legacy_v2.db"
    vault_key = Fernet.generate_key()
    encoder = vault_encoder(vault_key)

    with sqlite3.connect(db_file) as connection:
        connection.execute(
            """
            CREATE TABLE password_table (
                account TEXT PRIMARY KEY,
                user_email BLOB NOT NULL,
                password BLOB NOT NULL
            )
            """
        )
        connection.execute(
            "INSERT INTO password_table (account, user_email, password) VALUES (?, ?, ?)",
            ("GitHub", encoder.encode("alice@example.com"), encoder.encode("s3cr3t")),
        )

    migrated = user_database("alice", vault_key, db_path=str(db_file))

    assert migrated.list_entries() == [("GitHub", "alice@example.com")]
    assert migrated.get_password("GitHub") == "s3cr3t"

    with sqlite3.connect(db_file) as connection:
        raw = connection.execute("SELECT account FROM password_table").fetchone()
    assert isinstance(raw[0], bytes)
    assert raw[0] != b"GitHub"
    entry = migrated.get_entry("GitHub")
    assert entry["url"] == ""
    assert entry["notes"] == ""
    assert entry["updated_at"] == ""


@pytest.mark.user_database
def test_migrates_v2_encrypted_account_table_to_add_optional_columns(tmp_path):
    db_file = tmp_path / "v2_encrypted.db"
    vault_key = Fernet.generate_key()
    encoder = vault_encoder(vault_key)

    with sqlite3.connect(db_file) as connection:
        connection.execute(
            """
            CREATE TABLE password_table (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account BLOB NOT NULL,
                account_hash TEXT NOT NULL UNIQUE,
                user_email BLOB NOT NULL,
                password BLOB NOT NULL
            )
            """
        )
        connection.execute(
            "INSERT INTO password_table (account, account_hash, user_email, password) "
            "VALUES (?, ?, ?, ?)",
            (
                encoder.encode("GitLab"),
                encoder.lookup_digest("GitLab"),
                encoder.encode("bob"),
                encoder.encode("pw"),
            ),
        )

    migrated = user_database("bob", vault_key, db_path=str(db_file))
    entry = migrated.get_entry("GitLab")
    assert entry["user_email"] == "bob"
    assert entry["password"] == "pw"
    assert entry["url"] == ""
    assert entry["notes"] == ""
    assert entry["updated_at"] == ""


@pytest.mark.user_database
def test_submit_and_update_url_notes_and_updated_at(user_database_instance):
    entry_id = user_database_instance.submit(
        "Bank",
        "alice",
        "pw1",
        url="https://bank.example.com",
        notes="Recovery PIN: 1234",
    )

    entry = user_database_instance.get_entry_by_id(entry_id)
    assert entry["url"] == "https://bank.example.com"
    assert entry["notes"] == "Recovery PIN: 1234"
    assert entry["updated_at"]

    # Updating without passing url/notes preserves existing metadata.
    user_database_instance.update("Bank", "alice2", "pw2")
    entry_after = user_database_instance.get_entry("Bank")
    assert entry_after["user_email"] == "alice2"
    assert entry_after["password"] == "pw2"
    assert entry_after["url"] == "https://bank.example.com"
    assert entry_after["notes"] == "Recovery PIN: 1234"

    # Passing explicit empty strings clears them.
    user_database_instance.update_by_id(
        entry_id, "Bank", "alice2", "pw2", url="", notes=""
    )
    cleared = user_database_instance.get_entry_by_id(entry_id)
    assert cleared["url"] == ""
    assert cleared["notes"] == ""

    with sqlite3.connect(user_database_instance.name_of_db) as connection:
        raw_url, raw_notes, raw_updated = connection.execute(
            "SELECT url, notes, updated_at FROM password_table WHERE id = ?",
            (entry_id,),
        ).fetchone()
    assert isinstance(raw_url, bytes)
    assert isinstance(raw_notes, bytes)
    assert isinstance(raw_updated, bytes)


@pytest.mark.user_database
@pytest.mark.parametrize(
    "username",
    [
        "../outside",
        "..\\outside",
        "alice@example.com",
        "user:name*?",
        "CON",
        "Alan",
    ],
)
def test_vault_db_path_stays_inside_users_dir(tmp_path, username):
    resolved = vault_db_path(username, users_dir=tmp_path)

    assert resolved.parent == tmp_path.resolve()
    assert resolved.suffix == ".db"


@pytest.mark.user_database
def test_vault_db_path_preserves_existing_legacy_file_and_rejects_empty(tmp_path):
    legacy = tmp_path / "Alan.db"
    legacy.write_bytes(b"")

    assert vault_db_path("Alan", users_dir=tmp_path) == legacy.resolve()

    with pytest.raises(ValueError):
        vault_db_path("   ", users_dir=tmp_path)


@pytest.mark.user_database
def test_list_entries_returns_multiple_records(user_database_instance):
    user_database_instance.submit("GitHub", "alice@gh.com", "pw1")
    user_database_instance.submit("Google", "alice@gmail.com", "pw2")

    assert user_database_instance.list_entries() == [
        ("GitHub", "alice@gh.com"),
        ("Google", "alice@gmail.com"),
    ]


@pytest.mark.user_database
def test_legacy_v1_schema_without_primary_key_is_rejected(tmp_path):
    legacy_db = tmp_path / "legacy_v1.db"
    with sqlite3.connect(legacy_db) as connection:
        connection.execute(
            "CREATE TABLE password_table (account TEXT, user_email TEXT, password TEXT)"
        )

    with pytest.raises(RuntimeError, match="old key format"):
        user_database("alice", Fernet.generate_key(), db_path=str(legacy_db))
