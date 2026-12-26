import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk

from app.backup import export_vault_backup, import_vault_backup
from database.all_users_db import all_users_database
from database.user_db import user_database
from encryption.password_generator import generate_password
from ui.dialogs import ChangeMasterPasswordDialog, PasswordGeneratorDialog
from ui.theme import (
    APP_BG,
    BORDER,
    DANGER,
    DANGER_HOVER,
    ERROR,
    FONT_FAMILY,
    INPUT_BG,
    MUTED_TEXT,
    PRIMARY,
    PRIMARY_HOVER,
    SIDEBAR_BG,
    SUCCESS,
    SURFACE,
    SURFACE_ELEVATED,
    TEXT,
)
from ui.window_lifecycle import close_window

CLIPBOARD_CLEAR_MS = 20_000
AUTO_LOCK_OPTIONS = {
    "Off": None,
    "1 min": 60_000,
    "5 min": 300_000,
    "15 min": 900_000,
}


class main_window:
    def __init__(self, user_app, vault_key, root=None) -> None:
        self.user_app = user_app
        self.data = user_database(self.user_app, vault_key)
        self.password_visible = False
        self.selected_entry_id = None
        self.selected_account = None
        self._all_records = []
        self._generator_config = {
            "length": 16,
            "use_upper": True,
            "use_lower": True,
            "use_digits": True,
            "use_symbols": True,
        }
        self._clipboard_after_id = None
        self._copied_secret = None
        self._autolock_after_id = None
        self._activity_bindings = []
        self._exit_action = "close"

        self.root = root or ctk.CTk()
        for child in self.root.winfo_children():
            child.destroy()
        self.root.configure(fg_color=APP_BG)
        self.root.title(f"Save Password — {self.user_app}")
        self.root.geometry("1240x840")
        self.root.minsize(1080, 740)
        self.root.resizable(True, True)
        self.root.protocol("WM_DELETE_WINDOW", self._close)
        self._build_ui()
        self._bind_activity_listeners()
        self._reset_autolock()

    def _build_ui(self):
        self.root.grid_columnconfigure(1, weight=1)
        self.root.grid_rowconfigure(0, weight=1)

        self._build_sidebar()

        content = ctk.CTkFrame(self.root, fg_color="transparent")
        content.grid(row=0, column=1, padx=32, pady=22, sticky="nsew")
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(2, weight=1)

        self._build_header(content)
        self._build_editor(content)
        self._build_table(content)
        self.refresh_entries(initial=True)

    def _build_sidebar(self):
        sidebar = ctk.CTkFrame(
            self.root,
            width=250,
            fg_color=SIDEBAR_BG,
            corner_radius=0,
        )
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)

        brand = ctk.CTkFrame(sidebar, fg_color="transparent")
        brand.pack(fill="x", padx=24, pady=(26, 22))
        badge = ctk.CTkFrame(
            brand, width=38, height=38, fg_color=PRIMARY, corner_radius=11
        )
        badge.pack(side="left")
        badge.pack_propagate(False)
        ctk.CTkLabel(
            badge,
            text="SP",
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
        ).place(relx=0.5, rely=0.5, anchor="center")
        brand_text = ctk.CTkFrame(brand, fg_color="transparent")
        brand_text.pack(side="left", padx=(12, 0))
        ctk.CTkLabel(
            brand_text,
            text="Save Password",
            text_color=TEXT,
            anchor="w",
            font=ctk.CTkFont(family=FONT_FAMILY, size=17, weight="bold"),
        ).pack(anchor="w")
        ctk.CTkLabel(
            brand_text,
            text="LOCAL VAULT",
            text_color=MUTED_TEXT,
            anchor="w",
            font=ctk.CTkFont(family=FONT_FAMILY, size=10, weight="bold"),
        ).pack(anchor="w")

        account_card = ctk.CTkFrame(
            sidebar,
            fg_color=SURFACE,
            border_color=BORDER,
            border_width=1,
            corner_radius=14,
        )
        account_card.pack(fill="x", padx=20, pady=(0, 20))
        ctk.CTkLabel(
            account_card,
            text="SIGNED IN AS",
            text_color=MUTED_TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=10, weight="bold"),
        ).pack(anchor="w", padx=16, pady=(12, 2))
        ctk.CTkLabel(
            account_card,
            text=self.user_app,
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=15, weight="bold"),
        ).pack(anchor="w", padx=16, pady=(0, 12))

        ctk.CTkLabel(
            sidebar,
            text="VAULT",
            text_color=MUTED_TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=10, weight="bold"),
        ).pack(anchor="w", padx=26, pady=(0, 6))

        self._sidebar_button(
            sidebar,
            "↻  Refresh vault",
            self.refresh_entries,
            primary=True,
        )
        self._sidebar_button(sidebar, "⌫  Clear editor", self._clear_form)
        self._sidebar_button(
            sidebar,
            "🔑  Change master password",
            self._open_change_password,
        )
        self._sidebar_button(sidebar, "⬇  Export backup", self._export_backup)
        self._sidebar_button(sidebar, "⬆  Import backup", self._import_backup)

        security_note = ctk.CTkFrame(sidebar, fg_color="transparent")
        security_note.pack(side="bottom", fill="x", padx=20, pady=(0, 14))

        autolock_row = ctk.CTkFrame(security_note, fg_color="transparent")
        autolock_row.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(
            autolock_row,
            text="AUTO-LOCK",
            text_color=MUTED_TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=10, weight="bold"),
        ).pack(side="left")
        self.autolock_var = ctk.StringVar(value="5 min")
        self.autolock_menu = ctk.CTkOptionMenu(
            autolock_row,
            values=list(AUTO_LOCK_OPTIONS.keys()),
            variable=self.autolock_var,
            width=105,
            height=28,
            fg_color=SURFACE_ELEVATED,
            button_color=BORDER,
            button_hover_color=PRIMARY,
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            command=lambda _val: self._reset_autolock(),
        )
        self.autolock_menu.pack(side="right")

        ctk.CTkLabel(
            security_note,
            text="ENCRYPTED LOCALLY",
            text_color=SUCCESS,
            anchor="w",
            font=ctk.CTkFont(family=FONT_FAMILY, size=10, weight="bold"),
        ).pack(anchor="w")
        ctk.CTkLabel(
            security_note,
            text="Locking clears the active vault key and returns to sign in.",
            text_color=MUTED_TEXT,
            justify="left",
            wraplength=200,
            anchor="w",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
        ).pack(anchor="w", pady=(3, 10))

        ctk.CTkButton(
            security_note,
            text="Lock vault",
            height=38,
            fg_color=SURFACE_ELEVATED,
            hover_color=BORDER,
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=13, weight="bold"),
            command=self._lock_vault,
        ).pack(fill="x", pady=(0, 6))
        ctk.CTkButton(
            security_note,
            text="Exit application",
            height=36,
            fg_color="transparent",
            hover_color=SURFACE_ELEVATED,
            border_width=1,
            border_color=BORDER,
            text_color=MUTED_TEXT,
            command=self._close,
        ).pack(fill="x")

    def _sidebar_button(self, parent, text, command, primary=False):
        options = {
            "text": text,
            "height": 38,
            "anchor": "w",
            "command": command,
        }
        if primary:
            options.update(
                fg_color=PRIMARY,
                hover_color=PRIMARY_HOVER,
                text_color=TEXT,
                font=ctk.CTkFont(family=FONT_FAMILY, size=13, weight="bold"),
            )
        else:
            options.update(
                fg_color="transparent",
                hover_color=SURFACE_ELEVATED,
                border_width=1,
                border_color=BORDER,
                text_color=TEXT,
                font=ctk.CTkFont(family=FONT_FAMILY, size=13),
            )
        ctk.CTkButton(parent, **options).pack(fill="x", padx=20, pady=3)

    def _build_header(self, parent):
        header = ctk.CTkFrame(parent, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew")
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header,
            text="Your vault",
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=30, weight="bold"),
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            header,
            text="Manage your encrypted login credentials in one place.",
            text_color=MUTED_TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=14),
        ).grid(row=1, column=0, pady=(4, 0), sticky="w")

        self.status_label = ctk.CTkLabel(
            header,
            text="",
            fg_color=SURFACE_ELEVATED,
            corner_radius=10,
            text_color=SUCCESS,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            padx=12,
            pady=7,
        )
        self.status_label.grid(row=0, column=1, rowspan=2, sticky="e")

    def _build_editor(self, parent):
        editor = ctk.CTkFrame(
            parent,
            fg_color=SURFACE,
            border_color=BORDER,
            border_width=1,
            corner_radius=16,
        )
        editor.grid(row=1, column=0, pady=(18, 16), sticky="ew")
        editor.grid_columnconfigure(1, weight=1)
        editor.grid_columnconfigure(3, weight=1)

        editor_top = ctk.CTkFrame(editor, fg_color="transparent")
        editor_top.grid(
            row=0, column=0, columnspan=4, padx=20, pady=(14, 12), sticky="ew"
        )
        editor_top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            editor_top,
            text="Add or edit an entry",
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=16, weight="bold"),
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            editor_top,
            text="Select a saved account to update, copy, reveal, or remove it.",
            text_color=MUTED_TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
        ).grid(row=1, column=0, sticky="w")
        self.updated_at_label = ctk.CTkLabel(
            editor_top,
            text="",
            text_color=MUTED_TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=11, weight="bold"),
        )
        self.updated_at_label.grid(row=0, column=1, rowspan=2, sticky="e")

        self._label(editor, "Account", 1, 0)
        self.account_entry = self._entry(editor, "e.g. Google")
        self.account_entry.grid(
            row=2, column=0, columnspan=2, padx=(20, 12), pady=(5, 10), sticky="ew"
        )

        self._label(editor, "Username or email", 1, 2)
        self.username_entry = self._entry(editor, "e.g. name@example.com")
        self.username_entry.grid(
            row=2, column=2, columnspan=2, padx=(12, 20), pady=(5, 10), sticky="ew"
        )

        self._label(editor, "Password", 3, 0)
        password_row = ctk.CTkFrame(editor, fg_color="transparent")
        password_row.grid(
            row=4, column=0, columnspan=2, padx=(20, 12), pady=(5, 10), sticky="ew"
        )
        password_row.grid_columnconfigure(0, weight=1)

        self.password_entry = self._entry(password_row, "Password", show="*")
        self.password_entry.grid(row=0, column=0, sticky="ew")
        self.reveal_button = ctk.CTkButton(
            password_row,
            text="Show",
            width=62,
            height=42,
            fg_color="transparent",
            hover_color=SURFACE_ELEVATED,
            border_width=1,
            border_color=BORDER,
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=13),
            command=self._toggle_password,
        )
        self.reveal_button.grid(row=0, column=1, padx=(6, 0))
        ctk.CTkButton(
            password_row,
            text="Generate",
            width=82,
            height=42,
            fg_color=SURFACE_ELEVATED,
            hover_color=BORDER,
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=13),
            command=self._generate_password,
        ).grid(row=0, column=2, padx=(6, 0))
        ctk.CTkButton(
            password_row,
            text="⚙",
            width=38,
            height=42,
            fg_color="transparent",
            hover_color=SURFACE_ELEVATED,
            border_width=1,
            border_color=BORDER,
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=15),
            command=self._open_generator_options,
        ).grid(row=0, column=3, padx=(6, 0))

        self._label(editor, "Website / URL (optional)", 3, 2)
        self.url_entry = self._entry(editor, "e.g. https://accounts.google.com")
        self.url_entry.grid(
            row=4, column=2, columnspan=2, padx=(12, 20), pady=(5, 10), sticky="ew"
        )

        self._label(editor, "Notes / recovery info (optional)", 5, 0)
        self.notes_textbox = ctk.CTkTextbox(
            editor,
            height=68,
            corner_radius=10,
            fg_color=INPUT_BG,
            border_color=BORDER,
            border_width=1,
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=13),
        )
        self.notes_textbox.grid(
            row=6, column=0, columnspan=2, padx=(20, 12), pady=(5, 16), sticky="ew"
        )

        actions_panel = ctk.CTkFrame(editor, fg_color="transparent")
        actions_panel.grid(
            row=5, column=2, rowspan=2, columnspan=2, padx=(12, 20), pady=(0, 16), sticky="se"
        )

        crud_row = ctk.CTkFrame(actions_panel, fg_color="transparent")
        crud_row.pack(anchor="e", pady=(0, 6))
        ctk.CTkButton(
            crud_row,
            text="Save entry",
            width=112,
            height=38,
            fg_color=PRIMARY,
            hover_color=PRIMARY_HOVER,
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=13, weight="bold"),
            command=self._add_entry,
        ).pack(side="left", padx=4)
        ctk.CTkButton(
            crud_row,
            text="Update",
            width=92,
            height=38,
            fg_color=SURFACE_ELEVATED,
            hover_color=BORDER,
            text_color=TEXT,
            command=self._update_entry,
        ).pack(side="left", padx=4)
        ctk.CTkButton(
            crud_row,
            text="Delete",
            width=88,
            height=38,
            fg_color=DANGER,
            hover_color=DANGER_HOVER,
            text_color=TEXT,
            command=self._delete_entry,
        ).pack(side="left", padx=(4, 0))

        util_row = ctk.CTkFrame(actions_panel, fg_color="transparent")
        util_row.pack(anchor="e")
        ctk.CTkButton(
            util_row,
            text="Load saved",
            width=108,
            height=36,
            fg_color="transparent",
            hover_color=SURFACE_ELEVATED,
            border_width=1,
            border_color=BORDER,
            text_color=TEXT,
            command=self._load_saved_password,
        ).pack(side="left", padx=4)
        ctk.CTkButton(
            util_row,
            text="Copy user",
            width=94,
            height=36,
            fg_color="transparent",
            hover_color=SURFACE_ELEVATED,
            border_width=1,
            border_color=BORDER,
            text_color=TEXT,
            command=self._copy_username,
        ).pack(side="left", padx=4)
        ctk.CTkButton(
            util_row,
            text="Copy pass",
            width=94,
            height=36,
            fg_color="transparent",
            hover_color=SURFACE_ELEVATED,
            border_width=1,
            border_color=BORDER,
            text_color=TEXT,
            command=self._copy_password,
        ).pack(side="left", padx=(4, 0))

    def _build_table(self, parent):
        table_panel = ctk.CTkFrame(
            parent,
            fg_color=SURFACE,
            border_color=BORDER,
            border_width=1,
            corner_radius=16,
        )
        table_panel.grid(row=2, column=0, sticky="nsew")
        table_panel.grid_columnconfigure(0, weight=1)
        table_panel.grid_rowconfigure(1, weight=1)

        table_header = ctk.CTkFrame(table_panel, fg_color="transparent")
        table_header.grid(row=0, column=0, padx=20, pady=(16, 10), sticky="ew")
        table_header.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(
            table_header,
            text="Saved accounts",
            text_color=TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=16, weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        search_box = ctk.CTkFrame(table_header, fg_color="transparent")
        search_box.grid(row=0, column=1, padx=16, sticky="ew")
        search_box.grid_columnconfigure(0, weight=1)

        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", lambda *_args: self._apply_filter())
        self.search_entry = ctk.CTkEntry(
            search_box,
            height=36,
            corner_radius=10,
            fg_color=INPUT_BG,
            border_color=BORDER,
            text_color=TEXT,
            placeholder_text="Search account, username, or URL...",
            placeholder_text_color=MUTED_TEXT,
            textvariable=self.search_var,
            font=ctk.CTkFont(family=FONT_FAMILY, size=13),
        )
        self.search_entry.grid(row=0, column=0, sticky="ew")
        ctk.CTkButton(
            search_box,
            text="✕",
            width=34,
            height=36,
            fg_color="transparent",
            hover_color=SURFACE_ELEVATED,
            border_width=1,
            border_color=BORDER,
            text_color=MUTED_TEXT,
            command=lambda: self.search_var.set(""),
        ).grid(row=0, column=1, padx=(6, 0))

        self.entry_count_label = ctk.CTkLabel(
            table_header,
            text="0 entries",
            text_color=MUTED_TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
        )
        self.entry_count_label.grid(row=0, column=2, sticky="e")

        self._configure_table_style()
        table_container = ctk.CTkFrame(table_panel, fg_color=INPUT_BG, corner_radius=10)
        table_container.grid(row=1, column=0, padx=20, pady=(0, 20), sticky="nsew")
        table_container.grid_columnconfigure(0, weight=1)
        table_container.grid_rowconfigure(0, weight=1)

        self.entries_table = ttk.Treeview(
            table_container,
            columns=("account", "username", "url", "updated"),
            show="headings",
            style="Vault.Treeview",
        )
        self.entries_table.heading("account", text="ACCOUNT")
        self.entries_table.heading("username", text="USERNAME")
        self.entries_table.heading("url", text="URL")
        self.entries_table.heading("updated", text="UPDATED")
        self.entries_table.column("account", width=210, minwidth=140)
        self.entries_table.column("username", width=240, minwidth=160)
        self.entries_table.column("url", width=220, minwidth=140)
        self.entries_table.column("updated", width=155, minwidth=120)
        self.entries_table.grid(row=0, column=0, padx=(10, 0), pady=10, sticky="nsew")
        self.entries_table.bind("<<TreeviewSelect>>", self._select_entry)

        scrollbar = ttk.Scrollbar(
            table_container,
            orient="vertical",
            command=self.entries_table.yview,
            style="Vault.Vertical.TScrollbar",
        )
        scrollbar.grid(row=0, column=1, padx=(8, 10), pady=10, sticky="ns")
        self.entries_table.configure(yscrollcommand=scrollbar.set)

    def _configure_table_style(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Vault.Treeview",
            background=INPUT_BG,
            fieldbackground=INPUT_BG,
            foreground=TEXT,
            borderwidth=0,
            rowheight=40,
            font=(FONT_FAMILY, 13),
        )
        style.configure(
            "Vault.Treeview.Heading",
            background=SURFACE_ELEVATED,
            foreground=MUTED_TEXT,
            borderwidth=0,
            relief="flat",
            font=(FONT_FAMILY, 11, "bold"),
            padding=(12, 10),
        )
        style.map(
            "Vault.Treeview",
            background=[("selected", PRIMARY)],
            foreground=[("selected", TEXT)],
        )
        style.map(
            "Vault.Treeview.Heading",
            background=[("active", SURFACE_ELEVATED)],
            foreground=[("active", TEXT)],
        )
        style.configure(
            "Vault.Vertical.TScrollbar",
            background=SURFACE_ELEVATED,
            troughcolor=INPUT_BG,
            bordercolor=INPUT_BG,
            arrowcolor=MUTED_TEXT,
        )

    def _label(self, parent, text, row, column):
        ctk.CTkLabel(
            parent,
            text=text,
            text_color=MUTED_TEXT,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
        ).grid(row=row, column=column, padx=20 if column == 0 else 12, sticky="w")

    def _entry(self, parent, placeholder, show=None):
        options = {
            "height": 42,
            "corner_radius": 10,
            "fg_color": INPUT_BG,
            "border_color": BORDER,
            "text_color": TEXT,
            "placeholder_text": placeholder,
            "placeholder_text_color": MUTED_TEXT,
            "font": ctk.CTkFont(family=FONT_FAMILY, size=14),
        }
        if show is not None:
            options["show"] = show
        return ctk.CTkEntry(parent, **options)

    def refresh_entries(self, initial=False):
        try:
            self._all_records = self.data.list_entry_summaries()
            self.selected_entry_id = None
            self.selected_account = None
            self._apply_filter()
            self._set_status("Vault ready" if initial else "Vault refreshed")
        except (RuntimeError, ValueError) as exc:
            self._set_status(str(exc), error=True)

    def _apply_filter(self):
        query = self.search_var.get().strip().lower()
        for item in self.entries_table.get_children():
            self.entries_table.delete(item)

        if query:
            visible = [
                record
                for record in self._all_records
                if (
                    query in record["account"].lower()
                    or query in record["user_email"].lower()
                    or query in record["url"].lower()
                )
            ]
        else:
            visible = self._all_records

        for record in visible:
            self.entries_table.insert(
                "",
                tk.END,
                iid=str(record["id"]),
                values=(
                    record["account"],
                    record["user_email"],
                    record["url"],
                    record["updated_at"] or "—",
                ),
            )

        total = len(self._all_records)
        shown = len(visible)
        if query:
            self.entry_count_label.configure(text=f"{shown} of {total} entries")
        else:
            self.entry_count_label.configure(
                text=f"{total} {'entry' if total == 1 else 'entries'}"
            )

    def _select_entry(self, _event=None):
        selected = self.entries_table.selection()
        if not selected:
            return
        entry_id = int(selected[0])
        try:
            entry = self.data.get_entry_by_id(entry_id)
        except (RuntimeError, ValueError) as exc:
            self._set_status(str(exc), error=True)
            return
        if entry is None:
            self._set_status("Entry not found.", error=True)
            return

        self.selected_entry_id = entry["id"]
        self.selected_account = entry["account"]
        self._populate_editor(entry)
        self._set_status("Entry selected")

    def _populate_editor(self, entry: dict) -> None:
        self.account_entry.delete(0, tk.END)
        self.account_entry.insert(0, entry["account"])
        self.username_entry.delete(0, tk.END)
        self.username_entry.insert(0, entry["user_email"])
        self.password_entry.delete(0, tk.END)
        self.password_entry.insert(0, entry["password"])
        self.password_entry.configure(show="*")
        self.password_visible = False
        self.reveal_button.configure(text="Show")
        self.url_entry.delete(0, tk.END)
        self.url_entry.insert(0, entry["url"])
        self.notes_textbox.delete("1.0", "end")
        if entry["notes"]:
            self.notes_textbox.insert("1.0", entry["notes"])
        updated = entry["updated_at"]
        self.updated_at_label.configure(
            text=f"Updated: {updated}" if updated else ""
        )

    def _lookup_selected_password(self, account: str) -> str | None:
        if self.selected_entry_id is not None and account == self.selected_account:
            return self.data.get_password_by_id(self.selected_entry_id)
        return self.data.get_password(account)

    def _toggle_password(self):
        self.password_visible = not self.password_visible
        self.password_entry.configure(show="" if self.password_visible else "*")
        self.reveal_button.configure(text="Hide" if self.password_visible else "Show")
        self._set_status("Password shown" if self.password_visible else "Password hidden")

    def _load_saved_password(self):
        account = self.account_entry.get().strip()
        if not account:
            self._set_status("Select or enter an account first.", error=True)
            return
        try:
            password = self._lookup_selected_password(account)
        except (RuntimeError, ValueError) as exc:
            self._set_status(str(exc), error=True)
            return
        if password is None:
            self._set_status("Account not found.", error=True)
            return
        self.password_entry.delete(0, tk.END)
        self.password_entry.insert(0, password)
        self._set_status("Saved password loaded")

    def _generate_password(self):
        try:
            generated = generate_password(**self._generator_config)
        except ValueError as exc:
            self._set_status(str(exc), error=True)
            return
        self._insert_generated_password(generated)

    def _open_generator_options(self):
        PasswordGeneratorDialog(
            self.root,
            self._generator_config,
            self._insert_generated_password,
        )

    def _insert_generated_password(self, generated: str):
        self.password_entry.delete(0, tk.END)
        self.password_entry.insert(0, generated)
        self.password_entry.configure(show="")
        self.password_visible = True
        self.reveal_button.configure(text="Hide")
        self._set_status(f"Generated {len(generated)}-char password")

    def _copy_username(self):
        username = self.username_entry.get().strip()
        if not username:
            self._set_status("Select or enter a username first.", error=True)
            return
        self._cancel_clipboard_timer()
        self._copied_secret = None
        self.root.clipboard_clear()
        self.root.clipboard_append(username)
        self.root.update()
        self._set_status("Username copied")

    def _copy_password(self):
        secret = self.password_entry.get()
        if not secret:
            account = self.account_entry.get().strip()
            if not account:
                self._set_status("Select or enter an account first.", error=True)
                return
            try:
                secret = self._lookup_selected_password(account)
            except (RuntimeError, ValueError) as exc:
                self._set_status(str(exc), error=True)
                return
            if secret is None:
                self._set_status("Account not found.", error=True)
                return

        self._cancel_clipboard_timer()
        self._copied_secret = secret
        self.root.clipboard_clear()
        self.root.clipboard_append(secret)
        self.root.update()
        self._clipboard_after_id = self.root.after(
            CLIPBOARD_CLEAR_MS, self._clear_clipboard_if_unchanged
        )
        seconds = CLIPBOARD_CLEAR_MS // 1000
        self._set_status(f"Password copied (clears in {seconds}s)")

    def _cancel_clipboard_timer(self):
        if self._clipboard_after_id is not None:
            try:
                self.root.after_cancel(self._clipboard_after_id)
            except tk.TclError:
                pass
            self._clipboard_after_id = None

    def _clear_clipboard_if_unchanged(self, report_status=True):
        self._clipboard_after_id = None
        secret = self._copied_secret
        self._copied_secret = None
        if secret is None:
            return
        try:
            if self.root.clipboard_get() == secret:
                self.root.clipboard_clear()
                self.root.update()
                if report_status:
                    self._set_status("Clipboard cleared")
        except tk.TclError:
            pass

    def _open_change_password(self):
        def _apply(current_password: str, new_password: str) -> None:
            users_db = all_users_database("all_user")
            users_db.change_master_password(
                self.user_app, current_password, new_password
            )
            self._set_status("Master password updated")

        ChangeMasterPasswordDialog(self.root, self.user_app, _apply)

    def _export_backup(self):
        destination = filedialog.asksaveasfilename(
            parent=self.root,
            title="Export encrypted vault backup",
            defaultextension=".zip",
            filetypes=[("ZIP archives", "*.zip")],
            initialfile="save_password_backup.zip",
        )
        if not destination:
            return
        try:
            export_vault_backup(destination)
            self._set_status("Backup exported")
        except (OSError, RuntimeError, ValueError) as exc:
            self._set_status(str(exc), error=True)

    def _import_backup(self):
        if not messagebox.askyesno(
            "Import backup",
            "Importing a backup replaces your current local vaults and "
            "returns to the sign-in screen. Continue?",
            parent=self.root,
        ):
            return
        source = filedialog.askopenfilename(
            parent=self.root,
            title="Select encrypted vault backup",
            filetypes=[("ZIP archives", "*.zip")],
        )
        if not source:
            return
        try:
            count = import_vault_backup(source)
        except (OSError, RuntimeError, ValueError) as exc:
            self._set_status(str(exc), error=True)
            return

        messagebox.showinfo(
            "Backup restored",
            f"Restored {count} user vault(s). Sign in to unlock your vault.",
            parent=self.root,
        )
        self._lock_vault()

    def _add_entry(self):
        account, username, password, url, notes = self._form_values()
        if not self._validate_form(account, username, password):
            return
        try:
            self.data.submit(account, username, password, url=url, notes=notes)
            self._clear_form()
            self.refresh_entries()
            self._set_status("Entry saved")
        except (RuntimeError, ValueError) as exc:
            self._set_status(str(exc), error=True)

    def _update_entry(self):
        account, username, password, url, notes = self._form_values()
        if not self._validate_form(account, username, password):
            return
        try:
            if self.selected_entry_id is not None:
                self.data.update_by_id(
                    self.selected_entry_id,
                    account,
                    username,
                    password,
                    url=url,
                    notes=notes,
                )
            else:
                self.data.update(
                    account, username, password, url=url, notes=notes
                )
            self._clear_form()
            self.refresh_entries()
            self._set_status("Entry updated")
        except (RuntimeError, ValueError) as exc:
            self._set_status(str(exc), error=True)

    def _delete_entry(self):
        account = self.account_entry.get().strip()
        if not account:
            self._set_status("Select or enter an account first.", error=True)
            return
        if not messagebox.askyesno("Delete entry", f"Delete '{account}'?"):
            return
        try:
            if (
                self.selected_entry_id is not None
                and account == self.selected_account
            ):
                self.data.delete_by_id(self.selected_entry_id)
            else:
                self.data.delete(account)
            self._clear_form()
            self.refresh_entries()
            self._set_status("Entry deleted")
        except (RuntimeError, ValueError) as exc:
            self._set_status(str(exc), error=True)

    def _form_values(self):
        return (
            self.account_entry.get().strip(),
            self.username_entry.get().strip(),
            self.password_entry.get(),
            self.url_entry.get().strip(),
            self.notes_textbox.get("1.0", "end-1c").strip(),
        )

    def _validate_form(self, account, username, password):
        if not account or not username or not password:
            self._set_status("Account, username, and password are required.", error=True)
            return False
        return True

    def _clear_form(self):
        for entry in (
            self.account_entry,
            self.username_entry,
            self.password_entry,
            self.url_entry,
        ):
            entry.delete(0, tk.END)
        self.notes_textbox.delete("1.0", "end")
        self.updated_at_label.configure(text="")
        self.password_entry.configure(show="*")
        self.password_visible = False
        self.reveal_button.configure(text="Show")
        self.selected_entry_id = None
        self.selected_account = None
        self.entries_table.selection_remove(self.entries_table.selection())
        self._set_status("Editor cleared")

    def _set_status(self, message, error=False):
        self.status_label.configure(
            text=f"  {message}  ",
            text_color=ERROR if error else SUCCESS,
        )

    def _bind_activity_listeners(self):
        for sequence in ("<KeyPress>", "<ButtonPress>", "<MouseWheel>"):
            func_id = self.root.bind(
                sequence, lambda _event: self._reset_autolock(), add="+"
            )
            self._activity_bindings.append((sequence, func_id))

    def _unbind_activity_listeners(self):
        for sequence, func_id in self._activity_bindings:
            try:
                self.root.unbind(sequence, func_id)
            except tk.TclError:
                pass
        self._activity_bindings.clear()

    def _reset_autolock(self):
        if self._autolock_after_id is not None:
            try:
                self.root.after_cancel(self._autolock_after_id)
            except tk.TclError:
                pass
            self._autolock_after_id = None

        delay_ms = AUTO_LOCK_OPTIONS.get(self.autolock_var.get())
        if delay_ms is not None:
            self._autolock_after_id = self.root.after(delay_ms, self._lock_vault)

    def _cleanup_session(self):
        self._cancel_clipboard_timer()
        self._clear_clipboard_if_unchanged(report_status=False)
        if self._autolock_after_id is not None:
            try:
                self.root.after_cancel(self._autolock_after_id)
            except tk.TclError:
                pass
            self._autolock_after_id = None
        self._unbind_activity_listeners()
        self.data = None
        self._all_records = []

    def _lock_vault(self):
        self._exit_action = "lock"
        self._cleanup_session()
        self.root.quit()

    def _close(self):
        self._exit_action = "close"
        self._cleanup_session()
        self.root.quit()

    def gui(self):
        try:
            self.root.mainloop()
        finally:
            self._cleanup_session()
            if self._exit_action != "lock":
                close_window(self.root)
        return self._exit_action
