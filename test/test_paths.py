import importlib
import sys

import app.paths as paths


def test_source_mode_uses_project_data_dir(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.delenv("SAVE_PASSWORD_DATA_DIR", raising=False)
    reloaded = importlib.reload(paths)

    assert reloaded.DATA_DIR == reloaded.PROJECT_ROOT / "data"
    assert reloaded.USERS_DIR == reloaded.DATA_DIR / "users"
    assert reloaded.ALL_USERS_DB == reloaded.DATA_DIR / "all_user.db"


def test_frozen_mode_uses_localappdata_on_windows(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delenv("SAVE_PASSWORD_DATA_DIR", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    assert paths._data_directory() == tmp_path / paths.APP_NAME


def test_frozen_mode_respects_save_password_data_dir_override(monkeypatch, tmp_path):
    override_dir = tmp_path / "custom_vault_root"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("SAVE_PASSWORD_DATA_DIR", str(override_dir))

    assert paths._data_directory() == override_dir


def test_ensure_data_directories_creates_users_dir(monkeypatch, tmp_path):
    target_users = tmp_path / "runtime_data" / "users"
    monkeypatch.setattr(paths, "USERS_DIR", target_users)

    paths.ensure_data_directories()

    assert target_users.is_dir()
