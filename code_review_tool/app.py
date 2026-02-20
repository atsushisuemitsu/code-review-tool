"""GUI main window using customtkinter + tkinterdnd2."""
import logging
import os
import queue
import threading
import traceback
from datetime import datetime
from tkinter import filedialog

import customtkinter as ctk

from .config import Config
from .diff_engine import find_changed_files
from .markdown_writer import MarkdownWriter
from .plantuml_writer import PlantUMLWriter
from .review_generator import ReviewGenerator
from .static_analyzer import analyze_all
from .ai_client import AIError

logger = logging.getLogger(__name__)

# ── Log message types for colored output ──
LOG_INFO = "INFO"
LOG_AI = "AI"
LOG_ERROR = "ERROR"
LOG_DEBUG = "DEBUG"
LOG_WARN = "WARN"
LOG_SUCCESS = "SUCCESS"


class CodeReviewApp(ctk.CTk):
    """Main application window."""

    def __init__(self):
        super().__init__()

        # Try to enable drag-and-drop via tkinterdnd2
        self._dnd_available = False
        try:
            from tkinterdnd2 import TkinterDnD, DND_FILES
            # Register as DnD-aware by evaluating the Tcl package
            self.tk.eval('package require tkdnd')
            self._dnd_available = True
            self._DND_FILES = DND_FILES
        except Exception:
            logger.warning("tkinterdnd2 not available, drag-and-drop disabled")

        self.title("Code Review Tool")
        self.geometry("780x820")
        self.minsize(700, 700)

        # Configuration
        env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
        self.config = Config.from_env(env_path)

        # Message queue for thread-safe GUI updates
        self._queue: queue.Queue = queue.Queue()
        self._running = False

        self._build_ui()
        self._load_config_to_ui()

        # Start queue polling
        self.after(100, self._poll_queue)

    # ────────────────────────────────────────────
    # UI Construction
    # ────────────────────────────────────────────

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        row = 0

        # ── Folder Selection Frame ──
        folder_frame = ctk.CTkFrame(self)
        folder_frame.grid(row=row, column=0, padx=10, pady=(10, 5), sticky="ew")
        folder_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(folder_frame, text="フォルダ指定", font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=0, column=0, columnspan=3, padx=10, pady=(5, 2), sticky="w"
        )

        labels = [("変更前:", "old_dir"), ("変更後:", "new_dir"), ("出力先:", "output_dir")]
        self._dir_entries = {}
        for i, (label_text, key) in enumerate(labels, 1):
            ctk.CTkLabel(folder_frame, text=label_text).grid(row=i, column=0, padx=(10, 5), pady=3, sticky="w")
            entry = ctk.CTkEntry(folder_frame, placeholder_text="D&D or Browse...")
            entry.grid(row=i, column=1, padx=5, pady=3, sticky="ew")
            btn = ctk.CTkButton(folder_frame, text="参照", width=60,
                                command=lambda e=entry: self._browse_dir(e))
            btn.grid(row=i, column=2, padx=(5, 10), pady=3)
            self._dir_entries[key] = entry
            # Enable DnD if available
            if self._dnd_available:
                self._setup_dnd(entry)

        row += 1

        # ── AI Settings Frame ──
        ai_frame = ctk.CTkFrame(self)
        ai_frame.grid(row=row, column=0, padx=10, pady=5, sticky="ew")
        ai_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(ai_frame, text="AI設定", font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=0, column=0, columnspan=3, padx=10, pady=(5, 2), sticky="w"
        )

        # Provider radio buttons
        self._provider_var = ctk.StringVar(value="openrouter")
        prov_frame = ctk.CTkFrame(ai_frame, fg_color="transparent")
        prov_frame.grid(row=1, column=0, columnspan=3, padx=10, pady=3, sticky="w")
        ctk.CTkLabel(prov_frame, text="Provider:").pack(side="left", padx=(0, 10))
        ctk.CTkRadioButton(prov_frame, text="OpenRouter", variable=self._provider_var,
                           value="openrouter", command=self._on_provider_change).pack(side="left", padx=5)
        ctk.CTkRadioButton(prov_frame, text="Ollama", variable=self._provider_var,
                           value="ollama", command=self._on_provider_change).pack(side="left", padx=5)

        # Model
        ctk.CTkLabel(ai_frame, text="Model:").grid(row=2, column=0, padx=(10, 5), pady=3, sticky="w")
        self._model_entry = ctk.CTkEntry(ai_frame)
        self._model_entry.grid(row=2, column=1, columnspan=2, padx=(5, 10), pady=3, sticky="ew")

        # Endpoint
        ctk.CTkLabel(ai_frame, text="Endpoint:").grid(row=3, column=0, padx=(10, 5), pady=3, sticky="w")
        self._endpoint_entry = ctk.CTkEntry(ai_frame)
        self._endpoint_entry.grid(row=3, column=1, columnspan=2, padx=(5, 10), pady=3, sticky="ew")

        # API Key
        ctk.CTkLabel(ai_frame, text="API Key:").grid(row=4, column=0, padx=(10, 5), pady=3, sticky="w")
        self._apikey_entry = ctk.CTkEntry(ai_frame, show="*")
        self._apikey_entry.grid(row=4, column=1, columnspan=2, padx=(5, 10), pady=(3, 8), sticky="ew")

        row += 1

        # ── Execute Button ──
        self._run_btn = ctk.CTkButton(
            self, text="========== 実行 ==========",
            font=ctk.CTkFont(size=15, weight="bold"),
            height=40,
            command=self._on_run_click,
        )
        self._run_btn.grid(row=row, column=0, padx=10, pady=8, sticky="ew")
        row += 1

        # ── Progress ──
        prog_frame = ctk.CTkFrame(self, fg_color="transparent")
        prog_frame.grid(row=row, column=0, padx=10, pady=2, sticky="ew")
        prog_frame.grid_columnconfigure(1, weight=1)

        self._progress_label = ctk.CTkLabel(prog_frame, text="進捗: 待機中")
        self._progress_label.grid(row=0, column=0, padx=(0, 10), sticky="w")
        self._progress_bar = ctk.CTkProgressBar(prog_frame)
        self._progress_bar.grid(row=0, column=1, sticky="ew")
        self._progress_bar.set(0)
        row += 1

        # ── Log Output ──
        log_frame = ctk.CTkFrame(self)
        log_frame.grid(row=row, column=0, padx=10, pady=(5, 10), sticky="nsew")
        log_frame.grid_columnconfigure(0, weight=1)
        log_frame.grid_rowconfigure(1, weight=1)
        self.grid_rowconfigure(row, weight=1)

        ctk.CTkLabel(log_frame, text="ログ出力", font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=0, column=0, padx=10, pady=(5, 2), sticky="w"
        )
        self._log_text = ctk.CTkTextbox(log_frame, font=ctk.CTkFont(family="Consolas", size=12))
        self._log_text.grid(row=1, column=0, padx=10, pady=(2, 10), sticky="nsew")
        self._log_text.configure(state="disabled")

        # Configure text tags for colored output
        # customtkinter CTkTextbox wraps a tk.Text internally
        inner = self._log_text._textbox
        inner.tag_configure("INFO", foreground="#FFFFFF")
        inner.tag_configure("AI", foreground="#64B5F6")       # light blue
        inner.tag_configure("DEBUG", foreground="#90A4AE")     # grey
        inner.tag_configure("WARN", foreground="#FFB74D")      # orange
        inner.tag_configure("ERROR", foreground="#EF5350")     # red
        inner.tag_configure("SUCCESS", foreground="#66BB6A")   # green

    def _setup_dnd(self, entry: ctk.CTkEntry):
        """Setup drag-and-drop for an entry widget."""
        try:
            entry.drop_target_register(self._DND_FILES)
            entry.dnd_bind('<<Drop>>', lambda e, ent=entry: self._on_drop(e, ent))
        except Exception:
            pass

    def _on_drop(self, event, entry: ctk.CTkEntry):
        """Handle drag-and-drop event."""
        path = event.data
        # Remove curly braces that tkdnd adds for paths with spaces
        if path.startswith("{") and path.endswith("}"):
            path = path[1:-1]
        entry.delete(0, "end")
        entry.insert(0, path)

    # ────────────────────────────────────────────
    # Config <-> UI
    # ────────────────────────────────────────────

    def _load_config_to_ui(self):
        """Populate UI fields from config."""
        self._set_entry(self._dir_entries["old_dir"], self.config.old_dir)
        self._set_entry(self._dir_entries["new_dir"], self.config.new_dir)
        self._set_entry(self._dir_entries["output_dir"], self.config.output_dir)

        self._provider_var.set(self.config.ai_provider)
        self._on_provider_change()

    def _on_provider_change(self):
        """Update AI fields when provider radio changes."""
        provider = self._provider_var.get()
        if provider == "ollama":
            self._set_entry(self._model_entry, self.config.ollama_model)
            self._set_entry(self._endpoint_entry, self.config.ollama_endpoint)
            self._set_entry(self._apikey_entry, "ollama")
            self._apikey_entry.configure(state="disabled")
        else:
            self._set_entry(self._model_entry, self.config.openrouter_model)
            self._set_entry(self._endpoint_entry, self.config.openrouter_endpoint)
            self._set_entry(self._apikey_entry, self.config.openrouter_api_key)
            self._apikey_entry.configure(state="normal")

    def _read_ui_to_config(self):
        """Read UI field values into config."""
        self.config.old_dir = self._dir_entries["old_dir"].get().strip()
        self.config.new_dir = self._dir_entries["new_dir"].get().strip()
        self.config.output_dir = self._dir_entries["output_dir"].get().strip()
        self.config.ai_provider = self._provider_var.get()

        if self.config.ai_provider == "ollama":
            self.config.ollama_model = self._model_entry.get().strip()
            self.config.ollama_endpoint = self._endpoint_entry.get().strip()
        else:
            self.config.openrouter_model = self._model_entry.get().strip()
            self.config.openrouter_endpoint = self._endpoint_entry.get().strip()
            self.config.openrouter_api_key = self._apikey_entry.get().strip()

    @staticmethod
    def _set_entry(entry: ctk.CTkEntry, value: str):
        was_disabled = entry.cget("state") == "disabled"
        if was_disabled:
            entry.configure(state="normal")
        entry.delete(0, "end")
        entry.insert(0, value)
        if was_disabled:
            entry.configure(state="disabled")

    def _browse_dir(self, entry: ctk.CTkEntry):
        path = filedialog.askdirectory(title="フォルダを選択")
        if path:
            self._set_entry(entry, path)

    # ────────────────────────────────────────────
    # Execution
    # ────────────────────────────────────────────

    def _on_run_click(self):
        if self._running:
            return
        self._read_ui_to_config()

        # Validate
        errors = self.config.validate()
        if errors:
            for err in errors:
                self._log(LOG_ERROR, err)
            self._show_error("設定エラー", "\n".join(errors))
            return

        self._running = True
        self._run_btn.configure(state="disabled")
        self._log_text.configure(state="normal")
        self._log_text.delete("1.0", "end")
        self._log_text.configure(state="disabled")
        self._progress_bar.set(0)

        thread = threading.Thread(target=self._run_review, daemon=True)
        thread.start()

    def _run_review(self):
        """Background review execution."""
        try:
            self._log(LOG_INFO, "レビュー処理を開始します...")
            self._log(LOG_INFO, f"変更前: {self.config.old_dir}")
            self._log(LOG_INFO, f"変更後: {self.config.new_dir}")
            self._log(LOG_INFO, f"出力先: {self.config.output_dir}")
            self._log(LOG_INFO, f"AI Provider: {self.config.ai_provider} / {self.config.active_model}")

            # Step 1: Find changed files
            self._log(LOG_INFO, "差分ファイルを検索中...")
            file_changes = find_changed_files(
                self.config.old_dir,
                self.config.new_dir,
                self.config.source_extensions,
                self.config.exclude_dirs,
            )

            if not file_changes:
                self._log(LOG_WARN, "変更ファイルが見つかりませんでした")
                self._finish()
                return

            self._log(LOG_SUCCESS, f"{len(file_changes)}個の変更ファイルを検出")
            for fc in file_changes:
                self._log(LOG_DEBUG, f"  {fc.change_type.value}: {fc.relative_path}")

            # Step 2: Static analysis
            self._log(LOG_INFO, "静的解析を実行中...")
            from .static_analyzer import analyze_all
            static_result = analyze_all(file_changes)
            if static_result.issues:
                self._log(LOG_WARN, f"静的解析: {len(static_result.issues)}件の指摘を検出")
                for issue in static_result.issues:
                    tag = LOG_ERROR if issue.severity == "CRITICAL" else LOG_WARN
                    self._log(tag, f"  [{issue.severity}] {issue.file_path} {issue.line_hint}: {issue.message}")
            else:
                self._log(LOG_SUCCESS, "静的解析: 問題なし")

            # Step 3: AI Review
            self._log(LOG_INFO, "AIレビューを開始...")
            generator = ReviewGenerator(self.config)

            def progress_cb(current, total, message):
                self._update_progress(current, total, message)
                self._log(LOG_AI, message)

            result = generator.generate(file_changes, progress_callback=progress_cb)

            # Step 4: Write outputs
            os.makedirs(self.config.output_dir, exist_ok=True)

            # Markdown
            old_name = os.path.basename(self.config.old_dir.rstrip("/\\"))
            new_name = os.path.basename(self.config.new_dir.rstrip("/\\"))
            md_filename = f"CodeReview-{new_name}.md"
            md_path = os.path.join(self.config.output_dir, md_filename)

            static_md = static_result.to_markdown()
            MarkdownWriter.write(result, md_path, static_analysis_md=static_md)
            self._log(LOG_SUCCESS, f"Markdownレビュー出力: {md_path}")

            # PlantUML
            diagrams_dir = os.path.join(self.config.output_dir, "diagrams")
            saved = PlantUMLWriter.extract_and_save(result, diagrams_dir)
            if saved:
                self._log(LOG_SUCCESS, f"PlantUML図 {len(saved)}個を出力: {diagrams_dir}")
                for p in saved:
                    self._log(LOG_DEBUG, f"  {os.path.basename(p)}")
            else:
                self._log(LOG_WARN, "PlantUML図は生成されませんでした")

            # Debug log file
            self._save_debug_log()

            self._log(LOG_SUCCESS, "===== レビュー処理が完了しました =====")
            self._update_progress(1, 1, "完了")

        except AIError as e:
            self._log(LOG_ERROR, f"AIエラー: {e.display_text()}")
            self._queue.put(("error_dialog", f"AIエラー\n\n{e.display_text()}"))
        except Exception as e:
            tb = traceback.format_exc()
            self._log(LOG_ERROR, f"予期しないエラー: {e}")
            self._log(LOG_DEBUG, tb)
            self._queue.put(("error_dialog", f"エラー\n\n{e}\n\n{tb}"))
        finally:
            self._finish()

    def _finish(self):
        self._running = False
        self._queue.put(("enable_button", None))

    # ────────────────────────────────────────────
    # Thread-safe GUI updates via queue
    # ────────────────────────────────────────────

    def _log(self, level: str, message: str):
        """Thread-safe log message."""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        formatted = f"[{level}] {timestamp} - {message}"
        self._queue.put(("log", (formatted, level)))
        logger.info(f"[{level}] {message}")

    def _update_progress(self, current: int, total: int, message: str):
        if total > 0:
            self._queue.put(("progress", (current / total, f"進捗: {message} ({current}/{total})")))

    def _show_error(self, title: str, message: str):
        """Show error dialog (must be called from main thread)."""
        dialog = ctk.CTkToplevel(self)
        dialog.title(title)
        dialog.geometry("500x300")
        dialog.transient(self)
        dialog.grab_set()

        ctk.CTkLabel(dialog, text=title, font=ctk.CTkFont(size=16, weight="bold"),
                      text_color="#EF5350").pack(padx=20, pady=(15, 5))
        text = ctk.CTkTextbox(dialog, font=ctk.CTkFont(size=12))
        text.pack(padx=20, pady=5, fill="both", expand=True)
        text.insert("1.0", message)
        text.configure(state="disabled")
        ctk.CTkButton(dialog, text="OK", command=dialog.destroy).pack(padx=20, pady=(5, 15))

    def _poll_queue(self):
        """Process messages from the background thread."""
        try:
            while True:
                msg_type, data = self._queue.get_nowait()

                if msg_type == "log":
                    text, level = data
                    self._log_text.configure(state="normal")
                    inner = self._log_text._textbox
                    inner.insert("end", text + "\n", level)
                    self._log_text.configure(state="disabled")
                    self._log_text.see("end")

                elif msg_type == "progress":
                    value, label = data
                    self._progress_bar.set(value)
                    self._progress_label.configure(text=label)

                elif msg_type == "enable_button":
                    self._run_btn.configure(state="normal")

                elif msg_type == "error_dialog":
                    self._show_error("エラー", data)

        except queue.Empty:
            pass

        self.after(100, self._poll_queue)

    def _save_debug_log(self):
        """Save debug log to output directory."""
        try:
            log_path = os.path.join(self.config.output_dir, "review_debug.log")
            inner = self._log_text._textbox
            content = inner.get("1.0", "end")
            with open(log_path, "w", encoding="utf-8") as f:
                f.write(content)
            self._log(LOG_DEBUG, f"デバッグログ保存: {log_path}")
        except Exception as e:
            logger.error(f"Failed to save debug log: {e}")
