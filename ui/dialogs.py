"""Modal dialogs for password generation options and master password updates."""

from __future__ import annotations

import customtkinter as ctk

from encryption.password_generator import generate_password
from ui.theme import (
    APP_BG,
    BORDER,
    ERROR,
    FONT_FAMILY,
    INPUT_BG,
    MUTED_TEXT,
    PRIMARY,
    PRIMARY_HOVER,
    SURFACE,
    SURFACE_ELEVATED,
    TEXT,
)


class PasswordGeneratorDialog(ctk.CTkToplevel):
    """Configure password generation rules and preview generated passwords."""

    def __init__(self, parent, config: dict, on_apply) -> None:
        super().__init__(parent, fg_color=APP_BG)
        self._config = config
        self._on_apply = on_apply

        self.title("Password generator")
        self.geometry("440x430")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self.length_var = ctk.IntVar(value=config.get("length", 16))
        self.upper_var = ctk.BooleanVar(value=config.get("use_upper", True))
        self.lower_var = ctk.BooleanVar(value=config.get("use_lower", True))
        self.digits_var = ctk.BooleanVar(value=config.get("use_digits", True))
        self.symbols_var = ctk.BooleanVar(value=config.get("use_symbols", True))

        self._build_ui()
        self._regenerate()

    def _build_ui(self) -> None:
        card = ctk.CTkFrame(
            self,
            fg_color=SURFACE,
            border_color=BORDER,
            border_width=1,
            corner_radius=16,
        )
        card.pack(fill="both", expand=True, padx=20, pady=20)
        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            card,
            text="Generate a strong password",
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=18, weight="bold"),
        ).grid(row=0, column=0, padx=20, pady=(18, 4), sticky="w")

        length_row = ctk.CTkFrame(card, fg_color="transparent")
        length_row.grid(row=1, column=0, padx=20, pady=(12, 4), sticky="ew")
        length_row.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            length_row,
            text="Length",
            text_color=MUTED_TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=13, weight="bold"),
        ).grid(row=0, column=0, sticky="w")
        self.length_label = ctk.CTkLabel(
            length_row,
            text=str(self.length_var.get()),
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=13, weight="bold"),
        )
        self.length_label.grid(row=0, column=1, sticky="e")

        slider = ctk.CTkSlider(
            card,
            from_=8,
            to=64,
            number_of_steps=56,
            variable=self.length_var,
            command=self._on_length_change,
            button_color=PRIMARY,
            button_hover_color=PRIMARY_HOVER,
            progress_color=PRIMARY,
        )
        slider.grid(row=2, column=0, padx=20, pady=(0, 12), sticky="ew")

        checks = ctk.CTkFrame(card, fg_color="transparent")
        checks.grid(row=3, column=0, padx=20, pady=(0, 12), sticky="ew")
        checks.grid_columnconfigure((0, 1), weight=1)

        options = [
            ("Uppercase (A-Z)", self.upper_var, 0, 0),
            ("Lowercase (a-z)", self.lower_var, 0, 1),
            ("Digits (0-9)", self.digits_var, 1, 0),
            ("Symbols (!@#...)", self.symbols_var, 1, 1),
        ]
        for label, var, row, col in options:
            ctk.CTkCheckBox(
                checks,
                text=label,
                variable=var,
                command=self._regenerate,
                fg_color=PRIMARY,
                hover_color=PRIMARY_HOVER,
                text_color=TEXT,
                font=ctk.CTkFont(family=FONT_FAMILY, size=13),
            ).grid(row=row, column=col, pady=6, sticky="w")

        self.preview_entry = ctk.CTkEntry(
            card,
            height=42,
            corner_radius=10,
            fg_color=INPUT_BG,
            border_color=BORDER,
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=14),
        )
        self.preview_entry.grid(row=4, column=0, padx=20, pady=(4, 6), sticky="ew")

        self.error_label = ctk.CTkLabel(
            card,
            text="",
            text_color=ERROR,
            anchor="w",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
        )
        self.error_label.grid(row=5, column=0, padx=20, pady=(0, 8), sticky="ew")

        buttons = ctk.CTkFrame(card, fg_color="transparent")
        buttons.grid(row=6, column=0, padx=20, pady=(4, 18), sticky="ew")
        buttons.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkButton(
            buttons,
            text="Regenerate",
            height=40,
            fg_color=SURFACE_ELEVATED,
            hover_color=BORDER,
            text_color=TEXT,
            command=self._regenerate,
        ).grid(row=0, column=0, padx=(0, 6), sticky="ew")

        ctk.CTkButton(
            buttons,
            text="Use password",
            height=40,
            fg_color=PRIMARY,
            hover_color=PRIMARY_HOVER,
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=13, weight="bold"),
            command=self._apply,
        ).grid(row=0, column=1, padx=(6, 0), sticky="ew")

    def _on_length_change(self, value: float) -> None:
        self.length_label.configure(text=str(int(round(value))))
        self._regenerate()

    def _current_options(self) -> dict:
        return {
            "length": int(self.length_var.get()),
            "use_upper": bool(self.upper_var.get()),
            "use_lower": bool(self.lower_var.get()),
            "use_digits": bool(self.digits_var.get()),
            "use_symbols": bool(self.symbols_var.get()),
        }

    def _regenerate(self) -> None:
        opts = self._current_options()
        try:
            generated = generate_password(**opts)
        except ValueError as exc:
            self.error_label.configure(text=str(exc))
            return
        self.error_label.configure(text="")
        self.preview_entry.delete(0, "end")
        self.preview_entry.insert(0, generated)

    def _apply(self) -> None:
        opts = self._current_options()
        try:
            generated = self.preview_entry.get() or generate_password(**opts)
        except ValueError as exc:
            self.error_label.configure(text=str(exc))
            return
        self._config.update(opts)
        self._on_apply(generated)
        self.destroy()


class ChangeMasterPasswordDialog(ctk.CTkToplevel):
    """Prompt for current and new master passwords to rekey the user's vault."""

    def __init__(self, parent, username: str, on_submit) -> None:
        super().__init__(parent, fg_color=APP_BG)
        self._username = username
        self._on_submit = on_submit

        self.title("Change master password")
        self.geometry("440x430")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self._build_ui()

    def _build_ui(self) -> None:
        card = ctk.CTkFrame(
            self,
            fg_color=SURFACE,
            border_color=BORDER,
            border_width=1,
            corner_radius=16,
        )
        card.pack(fill="both", expand=True, padx=20, pady=20)
        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            card,
            text="Change master password",
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=18, weight="bold"),
        ).grid(row=0, column=0, padx=20, pady=(18, 2), sticky="w")
        ctk.CTkLabel(
            card,
            text=f"Vault: {self._username}",
            text_color=MUTED_TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
        ).grid(row=1, column=0, padx=20, pady=(0, 14), sticky="w")

        self.current_entry = self._field(card, "Current master password", 2)
        self.new_entry = self._field(card, "New master password", 4)
        self.confirm_entry = self._field(card, "Confirm new master password", 6)

        self.error_label = ctk.CTkLabel(
            card,
            text="",
            text_color=ERROR,
            anchor="w",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
        )
        self.error_label.grid(row=8, column=0, padx=20, pady=(6, 8), sticky="ew")

        buttons = ctk.CTkFrame(card, fg_color="transparent")
        buttons.grid(row=9, column=0, padx=20, pady=(4, 18), sticky="ew")
        buttons.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkButton(
            buttons,
            text="Cancel",
            height=40,
            fg_color=SURFACE_ELEVATED,
            hover_color=BORDER,
            text_color=TEXT,
            command=self.destroy,
        ).grid(row=0, column=0, padx=(0, 6), sticky="ew")

        ctk.CTkButton(
            buttons,
            text="Update password",
            height=40,
            fg_color=PRIMARY,
            hover_color=PRIMARY_HOVER,
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=13, weight="bold"),
            command=self._submit,
        ).grid(row=0, column=1, padx=(6, 0), sticky="ew")

        self.current_entry.focus_set()

    def _field(self, parent, label: str, row: int) -> ctk.CTkEntry:
        ctk.CTkLabel(
            parent,
            text=label,
            text_color=MUTED_TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
        ).grid(row=row, column=0, padx=20, sticky="w")
        entry = ctk.CTkEntry(
            parent,
            height=40,
            corner_radius=10,
            fg_color=INPUT_BG,
            border_color=BORDER,
            text_color=TEXT,
            show="*",
            font=ctk.CTkFont(family=FONT_FAMILY, size=14),
        )
        entry.grid(row=row + 1, column=0, padx=20, pady=(4, 10), sticky="ew")
        entry.bind("<Return>", lambda _event: self._submit())
        return entry

    def _submit(self) -> None:
        current_password = self.current_entry.get()
        new_password = self.new_entry.get()
        confirm_password = self.confirm_entry.get()

        if not current_password or not new_password:
            self.error_label.configure(
                text="Enter both your current and new master passwords."
            )
            return
        if new_password != confirm_password:
            self.error_label.configure(text="The new master passwords do not match.")
            return

        try:
            self._on_submit(current_password, new_password)
        except (RuntimeError, ValueError) as exc:
            self.error_label.configure(text=str(exc))
            return

        self.destroy()
