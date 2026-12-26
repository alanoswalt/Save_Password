import app.controller as controller_module


def test_controller_reopens_login_on_lock_and_stops_on_close(monkeypatch):
    events = []
    actions = iter(["lock", "close"])

    class FakeLoginWindow:
        def __init__(self, root=None):
            events.append(("login_init", root))
            self.root = root or "fake-root"
            self.vault_key = b"fake-key"

        def gui(self):
            events.append(("login_gui", self.root))
            return "alice"

    class FakeMainWindow:
        def __init__(self, user_app, vault_key, root=None):
            events.append(("main_init", user_app, vault_key, root))
            self.root = root

        def gui(self):
            action = next(actions)
            events.append(("main_gui", action))
            return action

    monkeypatch.setattr(controller_module, "login_window", FakeLoginWindow)
    monkeypatch.setattr(controller_module, "main_window", FakeMainWindow)

    app = controller_module.Save_Password()
    app.run_main_window()

    assert events == [
        ("login_init", None),
        ("login_gui", "fake-root"),
        ("main_init", "alice", b"fake-key", "fake-root"),
        ("main_gui", "lock"),
        ("login_init", "fake-root"),
        ("login_gui", "fake-root"),
        ("main_init", "alice", b"fake-key", "fake-root"),
        ("main_gui", "close"),
    ]
