from ui.login import login_window
from ui.main_menu import main_window


class Save_Password:
    def __init__(self) -> None:
        self.login_window_object = None
        self.main_window_object = None
        self.name_of_user = ""

    def run_main_window(self):
        root = None
        while True:
            self.login_window_object = login_window(root=root)
            self.name_of_user = self.login_window_object.gui()
            vault_key = self.login_window_object.vault_key
            self.login_window_object.vault_key = None
            root = self.login_window_object.root

            self.main_window_object = main_window(
                self.name_of_user,
                vault_key,
                root=root,
            )
            del vault_key
            action = self.main_window_object.gui()
            self.main_window_object = None
            if action != "lock":
                break
