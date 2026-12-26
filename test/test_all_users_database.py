import sqlite3

import pytest

from database.all_users_db import all_users_database
from encryption.encoder import InvalidMasterPassword


@pytest.fixture
def users_database_instance(tmp_path):
    return all_users_database(
        db_path=str(tmp_path / "all_user.db"),
    )


@pytest.mark.users_database
def test_database_uses_new_vault_schema(users_database_instance):
    with sqlite3.connect(users_database_instance.name_of_db) as connection:
        columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(all_user)")
        }

    assert columns == {"user_email", "salt", "encrypted_vault_key"}


@pytest.mark.users_database
def test_add_user_and_unlock_vault(users_database_instance):
    vault_key = users_database_instance.add_new_user("test_username", "test_password")

    assert vault_key
    assert users_database_instance.look_for_user("test_username")
    assert users_database_instance.unlock_user("test_username", "test_password") == vault_key


@pytest.mark.users_database
def test_wrong_password_does_not_unlock_vault(users_database_instance):
    users_database_instance.add_new_user("test_username", "test_password")

    assert users_database_instance.unlock_user("test_username", "wrong") is None


@pytest.mark.users_database
def test_missing_user_is_not_found(users_database_instance):
    assert not users_database_instance.look_for_user("missing")
    assert users_database_instance.unlock_user("missing", "password") is None


@pytest.mark.users_database
def test_list_users_returns_sorted_usernames(users_database_instance):
    assert users_database_instance.list_users() == []
    users_database_instance.add_new_user("charlie", "pw1")
    users_database_instance.add_new_user("Alice", "pw2")
    users_database_instance.add_new_user("bob", "pw3")

    assert users_database_instance.list_users() == ["Alice", "bob", "charlie"]


@pytest.mark.users_database
def test_change_master_password_preserves_vault_key(users_database_instance):
    original_key = users_database_instance.add_new_user("alice", "old-password")

    with sqlite3.connect(users_database_instance.name_of_db) as connection:
        old_salt = connection.execute(
            "SELECT salt FROM all_user WHERE user_email = ?",
            ("alice",),
        ).fetchone()[0]

    returned_key = users_database_instance.change_master_password(
        "alice", "old-password", "new-password"
    )

    assert returned_key == original_key
    assert users_database_instance.unlock_user("alice", "old-password") is None
    assert users_database_instance.unlock_user("alice", "new-password") == original_key

    with sqlite3.connect(users_database_instance.name_of_db) as connection:
        new_salt = connection.execute(
            "SELECT salt FROM all_user WHERE user_email = ?",
            ("alice",),
        ).fetchone()[0]
    assert new_salt != old_salt


@pytest.mark.users_database
def test_change_master_password_rejects_bad_inputs(users_database_instance):
    users_database_instance.add_new_user("alice", "correct-password")

    with pytest.raises(InvalidMasterPassword):
        users_database_instance.change_master_password(
            "alice", "wrong-password", "new-password"
        )
    assert users_database_instance.unlock_user("alice", "correct-password") is not None

    with pytest.raises(ValueError, match="User not found"):
        users_database_instance.change_master_password(
            "missing", "correct-password", "new-password"
        )

    with pytest.raises(ValueError, match="cannot be empty"):
        users_database_instance.change_master_password(
            "alice", "correct-password", ""
        )


@pytest.mark.users_database
def test_duplicate_user_raises_value_error(users_database_instance):
    users_database_instance.add_new_user("alice", "pw1")

    with pytest.raises(ValueError, match="User already exists"):
        users_database_instance.add_new_user("alice", "pw2")


@pytest.mark.users_database
def test_legacy_users_schema_is_rejected(tmp_path):
    legacy_db = tmp_path / "legacy_all_user.db"
    with sqlite3.connect(legacy_db) as connection:
        connection.execute(
            "CREATE TABLE all_user (user_email TEXT PRIMARY KEY, password TEXT)"
        )

    with pytest.raises(RuntimeError, match="old key format"):
        all_users_database(db_path=str(legacy_db))
