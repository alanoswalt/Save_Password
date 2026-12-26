import zipfile

import pytest

from app.backup import export_vault_backup, import_vault_backup
from database.all_users_db import all_users_database
from database.user_db import user_database, vault_db_path


def test_export_and_import_round_trip(tmp_path):
    src_data = tmp_path / "src_data"
    src_users = src_data / "users"
    src_users.mkdir(parents=True)
    (src_data / "save_password.log").write_text("log line", encoding="utf-8")

    users_db = all_users_database(db_path=src_data / "all_user.db")
    vault_key = users_db.add_new_user("alice", "master-pw")
    vault = user_database(
        "alice",
        vault_key,
        db_path=vault_db_path("alice", users_dir=src_users),
    )
    vault.submit("GitHub", "alice@example.com", "gh-secret")

    backup_zip = tmp_path / "backups" / "vault_backup.zip"
    export_vault_backup(backup_zip, data_dir=src_data)

    with zipfile.ZipFile(backup_zip, "r") as archive:
        names = set(archive.namelist())
    assert "all_user.db" in names
    assert "save_password.log" not in names
    assert any(name.startswith("users/") and name.endswith(".db") for name in names)

    dst_data = tmp_path / "dst_data"
    restored_count = import_vault_backup(backup_zip, data_dir=dst_data)
    assert restored_count == 1

    restored_users = all_users_database(db_path=dst_data / "all_user.db")
    restored_key = restored_users.unlock_user("alice", "master-pw")
    assert restored_key == vault_key

    restored_vault = user_database(
        "alice",
        restored_key,
        db_path=vault_db_path("alice", users_dir=dst_data / "users"),
    )
    assert restored_vault.list_entries() == [("GitHub", "alice@example.com")]
    assert restored_vault.get_password("GitHub") == "gh-secret"


def test_import_rejects_unsafe_or_invalid_archives(tmp_path):
    dst_data = tmp_path / "dst_data"

    traversal_zip = tmp_path / "traversal.zip"
    with zipfile.ZipFile(traversal_zip, "w") as archive:
        archive.writestr("../evil.db", b"evil")
    with pytest.raises(ValueError, match="Unsafe path"):
        import_vault_backup(traversal_zip, data_dir=dst_data)

    unexpected_zip = tmp_path / "unexpected.zip"
    with zipfile.ZipFile(unexpected_zip, "w") as archive:
        archive.writestr("notes.txt", b"hello")
    with pytest.raises(ValueError, match="Unexpected file"):
        import_vault_backup(unexpected_zip, data_dir=dst_data)

    not_a_zip = tmp_path / "broken.zip"
    not_a_zip.write_text("not zip bytes", encoding="utf-8")
    with pytest.raises(ValueError, match="not a valid ZIP"):
        import_vault_backup(not_a_zip, data_dir=dst_data)

    missing_all_users = tmp_path / "missing_all.zip"
    with zipfile.ZipFile(missing_all_users, "w") as archive:
        archive.writestr("users/alice.db", b"data")
    with pytest.raises(ValueError, match="all_user.db"):
        import_vault_backup(missing_all_users, data_dir=dst_data)
