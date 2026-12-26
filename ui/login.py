from tkinter import messagebox

import customtkinter as ctk

from app.preferences import load_last_username, save_last_username
from database.all_users_db import all_users_database
from encryption.password_generator import evaluate_password_strength
from ui.theme import (
    APP_BG,
    BORDER,
    ERROR,
    FONT_FAMILY,
    INPUT_BG,
    MUTED_TEXT,
    PRIMARY,
    PRIMARY_HOVER,
    SUCCESS,
    SURFACE,
    SURFACE_ELEVATED,
    TEXT,
)
from ui.window_lifecycle import close_window

_STRENGTH_COLORS = {
    "weak": ERROR,
    "fair": "#F59E0B",
    "good": PRIMARY,
    "strong": SUCCESS,
}


class login_window:
    def __init__(self, root=None) -> None:
        self.user_name_app = ""
        self.vault_key = None
        self.mode = "login"
        self.user_db = all_users_database("all_user")
        self._password_visible = False
        self._confirm_visible = False

        ctk.set_appearance_mode("dark")
        self.root = root or ctk.CTk(fg_color=APP_BG)
        for child in self.root.winfo_children():
            child.destroy()
        self.root.grid_columnconfigure(0, weight=0)
        self.root.grid_columnconfigure(1, weight=0)
        self.root.grid_rowconfigure(0, weight=0)
        self.root.configure(fg_color=APP_BG)
        self.root.title("Save Password")
        self.root.geometry("560x700")
        self.root.minsize(500, 660)
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self._close)
        self._build_ui()

    def _build_ui(self):
        card = ctk.CTkFrame(
            self.root,
            fg_color=SURFACE,
            border_color=BORDER,
            border_width=1,
            corner_radius=22,
        )
        card.pack(fill="both", expand=True, padx=42, pady=34)
        card.grid_columnconfigure(0, weight=1)

        brand_row = ctk.CTkFrame(card, fg_color="transparent")
        brand_row.grid(row=0, column=0, padx=42, pady=(36, 10), sticky="w")
        badge = ctk.CTkFrame(
            brand_row,
            width=46,
            height=46,
            fg_color=PRIMARY,
            corner_radius=13,
        )
        badge.pack(side="left")
        badge.pack_propagate(False)
        ctk.CTkLabel(
            badge,
            text="SP",
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=14, weight="bold"),
        ).place(relx=0.5, rely=0.5, anchor="center")
        ctk.CTkLabel(
            brand_row,
            text="SAVE PASSWORD",
            text_color=MUTED_TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
        ).pack(side="left", padx=(14, 0))

        self.title_label = ctk.CTkLabel(
            card,
            text="Welcome back",
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=30, weight="bold"),
        )
        self.title_label.grid(row=1, column=0, padx=42, pady=(4, 4), sticky="w")
        self.subtitle = ctk.CTkLabel(
            card,
            text="Unlock your encrypted password vault.",
            text_color=MUTED_TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=14),
        )
        self.subtitle.grid(row=2, column=0, padx=42, pady=(0, 22), sticky="w")

        form = ctk.CTkFrame(card, fg_color="transparent")
        form.grid(row=3, column=0, padx=42, sticky="ew")
        form.grid_columnconfigure(0, weight=1)

        self._field_label(form, "Username", 0)
        user_row = ctk.CTkFrame(form, fg_color="transparent")
        user_row.grid(row=1, column=0, pady=(7, 16), sticky="ew")
        user_row.grid_columnconfigure(0, weight=1)

        self.user_entry = self._entry(user_row, "Enter your username")
        self.user_entry.grid(row=0, column=0, sticky="ew")

        existing_users = self._safe_list_users()
        self.vault_picker_var = ctk.StringVar(value="Vaults")
        self.vault_picker = None
        if existing_users:
            self.vault_picker = ctk.CTkOptionMenu(
                user_row,
                values=existing_users,
                variable=self.vault_picker_var,
                width=116,
                height=44,
                corner_radius=11,
                fg_color=SURFACE_ELEVATED,
                button_color=BORDER,
                button_hover_color=PRIMARY,
                text_color=TEXT,
                font=ctk.CTkFont(family=FONT_FAMILY, size=13),
                command=self._select_existing_vault,
            )
            self.vault_picker.grid(row=0, column=1, padx=(8, 0))

        self._field_label(form, "Master password", 2)
        password_row = ctk.CTkFrame(form, fg_color="transparent")
        password_row.grid(row=3, column=0, pady=(7, 4), sticky="ew")
        password_row.grid_columnconfigure(0, weight=1)

        self.password_entry = self._entry(
            password_row, "Enter your master password", show="*"
        )
        self.password_entry.grid(row=0, column=0, sticky="ew")
        self.password_toggle_btn = ctk.CTkButton(
            password_row,
            text="Show",
            width=64,
            height=44,
            corner_radius=11,
            fg_color=SURFACE_ELEVATED,
            hover_color=BORDER,
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=13),
            command=self._toggle_password_visibility,
        )
        self.password_toggle_btn.grid(row=0, column=1, padx=(8, 0))

        self.strength_label = ctk.CTkLabel(
            form,
            text="",
            text_color=MUTED_TEXT,
            anchor="w",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
        )

        self.confirm_label = ctk.CTkLabel(
            form,
            text="Confirm master password",
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=13, weight="bold"),
        )
        self.confirm_row = ctk.CTkFrame(form, fg_color="transparent")
        self.confirm_row.grid_columnconfigure(0, weight=1)
        self.confirm_entry = self._entry(
            self.confirm_row, "Repeat your master password", show="*"
        )
        self.confirm_entry.grid(row=0, column=0, sticky="ew")
        self.confirm_toggle_btn = ctk.CTkButton(
            self.confirm_row,
            text="Show",
            width=64,
            height=44,
            corner_radius=11,
            fg_color=SURFACE_ELEVATED,
            hover_color=BORDER,
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=13),
            command=self._toggle_confirm_visibility,
        )
        self.confirm_toggle_btn.grid(row=0, column=1, padx=(8, 0))

        self.status_label = ctk.CTkLabel(
            card,
            text="",
            text_color=ERROR,
            anchor="w",
            font=ctk.CTkFont(family=FONT_FAMILY, size=13),
        )
        self.status_label.grid(row=4, column=0, padx=42, pady=(14, 6), sticky="ew")

        self.action_button = ctk.CTkButton(
            card,
            text="Unlock vault",
            height=46,
            corner_radius=12,
            fg_color=PRIMARY,
            hover_color=PRIMARY_HOVER,
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=14, weight="bold"),
            command=self._submit,
        )
        self.action_button.grid(row=5, column=0, padx=42, pady=(6, 10), sticky="ew")

        self.switch_button = ctk.CTkButton(
            card,
            text="Create a new vault",
            height=42,
            corner_radius=12,
            fg_color="transparent",
            hover_color=SURFACE_ELEVATED,
            border_width=1,
            border_color=BORDER,
            text_color=TEXT,
            command=self._switch_mode,
        )
        self.switch_button.grid(row=6, column=0, padx=42, pady=(0, 8), sticky="ew")

        ctk.CTkButton(
            card,
            text="Exit application",
            height=34,
            fg_color="transparent",
            hover_color=SURFACE_ELEVATED,
            text_color=MUTED_TEXT,
            command=self._close,
        ).grid(row=7, column=0, padx=42, pady=(0, 28), sticky="ew")

        last_user = load_last_username()
        if last_user and (not existing_users or last_user in existing_users):
            self.user_entry.insert(0, last_user)
            self.password_entry.focus_set()
        else:
            self.user_entry.focus_set()

        self.password_entry.bind("<KeyRelease>", self._update_strength_feedback)
        for entry in (self.user_entry, self.password_entry, self.confirm_entry):
            entry.bind("<Return>", lambda _event: self._submit())

    def _safe_list_users(self) -> list[str]:
        try:
            return self.user_db.list_users()
        except RuntimeError:
            return []

    def _select_existing_vault(self, username: str) -> None:
        self.user_entry.delete(0, "end")
        self.user_entry.insert(0, username)
        self.vault_picker_var.set("Vaults")
        self.status_label.configure(text="")
        self.password_entry.focus_set()

    def _toggle_password_visibility(self) -> None:
        self._password_visible = not self._password_visible
        self.password_entry.configure(show="" if self._password_visible else "*")
        self.password_toggle_btn.configure(
            text="Hide" if self._password_visible else "Show"
        )

    def _toggle_confirm_visibility(self) -> None:
        self._confirm_visible = not self._confirm_visible
        self.confirm_entry.configure(show="" if self._confirm_visible else "*")
        self.confirm_toggle_btn.configure(
            text="Hide" if self._confirm_visible else "Show"
        )

    def _update_strength_feedback(self, _event=None) -> None:
        if self.mode != "signup":
            return
        level, message = evaluate_password_strength(self.password_entry.get())
        self.strength_label.configure(
            text=message,
            text_color=_STRENGTH_COLORS.get(level, MUTED_TEXT),
        )

    def _field_label(self, parent, text, row):
        ctk.CTkLabel(
            parent,
            text=text,
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=13, weight="bold"),
        ).grid(row=row, column=0, sticky="w")

    def _entry(self, parent, placeholder, show=None):
        options = {
            "height": 44,
            "corner_radius": 11,
            "fg_color": INPUT_BG,
            "border_color": BORDER,
            "text_color": TEXT,
            "placeholder_text": placeholder,
            "placeholder_text_color": MUTED_TEXT,
            "font": ctk.CTkFont(family=FONT_FAMILY, size=14),
        }
        if show is not None:
            options["show"] = show
        return ctk.CTkEntry(
            parent,
            **options,
        )

    def _switch_mode(self):
        self.mode = "signup" if self.mode == "login" else "login"
        self.status_label.configure(text="")
        self.password_entry.delete(0, "end")
        self.confirm_entry.delete(0, "end")
        self._password_visible = False
        self._confirm_visible = False
        self.password_entry.configure(show="*")
        self.confirm_entry.configure(show="*")
        self.password_toggle_btn.configure(text="Show")
        self.confirm_toggle_btn.configure(text="Show")

        if self.mode == "signup":
            self.title_label.configure(text="Create your vault")
            self.subtitle.configure(text="Your master password unlocks this vault only.")
            if self.vault_picker is not None:
                self.vault_picker.grid_remove()
            self.strength_label.configure(text="", text_color=MUTED_TEXT)
            self.strength_label.grid(row=4, column=0, pady=(2, 10), sticky="w")
            self.confirm_label.grid(row=5, column=0, sticky="w")
            self.confirm_row.grid(row=6, column=0, pady=(7, 0), sticky="ew")
            self.action_button.configure(text="Create vault")
            self.switch_button.configure(text="Back to sign in")
        else:
            self.title_label.configure(text="Welcome back")
            self.subtitle.configure(text="Unlock your encrypted password vault.")
            if self.vault_picker is not None:
                self.vault_picker.grid(row=0, column=1, padx=(8, 0))
            self.strength_label.grid_remove()
            self.confirm_label.grid_remove()
            self.confirm_row.grid_remove()
            self.action_button.configure(text="Unlock vault")
            self.switch_button.configure(text="Create a new vault")

    def _submit(self):
        user_email = self.user_entry.get().strip()
        password = self.password_entry.get()

        if not user_email or not password:
            self._show_error("Enter both your username and master password.")
            return

        if any(ord(ch) < 32 for ch in user_email):
            self._show_error("Username contains unsupported control characters.")
            return

        if self.mode == "signup":
            if password != self.confirm_entry.get():
                self._show_error("The master passwords do not match.")
                return
            if len(password) < 8:
                proceed = messagebox.askyesno(
                    "Weak master password",
                    "Master passwords shorter than 8 characters are easier to guess.\n\n"
                    "Create this vault anyway?",
                    parent=self.root,
                )
                if not proceed:
                    self.password_entry.focus_set()
                    return
            self._sign_up(user_email, password)
        else:
            self._log_in(user_email, password)

    def _sign_up(self, user_email, password):
        try:
            if self.user_db.look_for_user(user_email):
                self._show_error("That username already has a vault.")
                return

            self.vault_key = self.user_db.add_new_user(user_email, password)
            save_last_username(user_email)
            self.user_name_app = user_email
            self.root.quit()
        except (RuntimeError, ValueError) as exc:
            self._show_error(str(exc))

    def _log_in(self, user_email, password):
        try:
            if not self.user_db.look_for_user(user_email):
                self._show_error("No vault was found for that username.")
                return

            self.vault_key = self.user_db.unlock_user(user_email, password)
            if self.vault_key is None:
                self._show_error("The master password is incorrect.")
                return

            save_last_username(user_email)
            self.user_name_app = user_email
            self.root.quit()
        except (RuntimeError, ValueError) as exc:
            self._show_error(str(exc))

    def _show_error(self, message):
        self.status_label.configure(text=message)

    def _close(self):
        self.root.quit()

    def gui(self):
        self.root.mainloop()
        if not self.user_name_app:
            close_window(self.root)
            raise SystemExit
        return self.user_name_app
