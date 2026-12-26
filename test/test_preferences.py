from app.preferences import load_last_username, save_last_username


def test_preferences_save_and_load_last_username(tmp_path):
    assert load_last_username(data_dir=tmp_path) == ""

    save_last_username("alice", data_dir=tmp_path)
    assert load_last_username(data_dir=tmp_path) == "alice"

    save_last_username("bob", data_dir=tmp_path)
    assert load_last_username(data_dir=tmp_path) == "bob"


def test_preferences_handles_corrupted_json(tmp_path):
    (tmp_path / "preferences.json").write_text("{not-json", encoding="utf-8")
    assert load_last_username(data_dir=tmp_path) == ""

    save_last_username("alice", data_dir=tmp_path)
    assert load_last_username(data_dir=tmp_path) == "alice"
