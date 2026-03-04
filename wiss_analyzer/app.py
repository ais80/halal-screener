"""
WISS Investment Analyzer — Desktop GUI

A tkinter-based desktop app that wraps the WISS analysis pipeline
with visual controls, progress tracking, and a results table.
"""

import glob as globmod
import logging
import os
import queue
import re
import sys
import threading
import tkinter as tk
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

# ---------------------------------------------------------------------------
# Path setup — must happen before any wiss_analyzer imports
# ---------------------------------------------------------------------------
_THIS_DIR = Path(__file__).resolve().parent
_TOOL_DIR = _THIS_DIR.parent

if str(_TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOL_DIR))
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

# ---------------------------------------------------------------------------
# Setup logging to capture into GUI
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)


class QueueHandler(logging.Handler):
    """Sends log records to a queue for the GUI to consume."""

    def __init__(self, log_queue: queue.Queue):
        super().__init__()
        self.log_queue = log_queue

    def emit(self, record):
        try:
            msg = self.format(record)
            self.log_queue.put(("log", msg))
        except Exception:
            pass


# ---------------------------------------------------------------------------
# GICS sectors for the selector
# ---------------------------------------------------------------------------
GICS_SECTORS = [
    "Communication Services",
    "Consumer Discretionary",
    "Consumer Staples",
    "Energy",
    "Financials",
    "Health Care",
    "Industrials",
    "Information Technology",
    "Materials",
    "Real Estate",
    "Utilities",
]

LAYER_NAMES = {
    1: "World View",
    2: "Industry / Sector Analysis",
    3: "Fundamental Screening",
    4: "Halal Screening",
    5: "Sentiment & Catalysts",
    6: "Technical Analysis",
    7: "Correlation Validation",
}

# Cross-platform font selection
if sys.platform == "win32":
    _UI_FONT = "Segoe UI"
    _MONO_FONT = "Consolas"
else:
    _UI_FONT = "Sans"
    _MONO_FONT = "Monospace"

ISM_MFG_URL = "https://www.ismworld.org/supply-management-news-and-reports/reports/ism-pmi-reports"
ISM_SVC_URL = "https://www.ismworld.org/supply-management-news-and-reports/reports/ism-pmi-reports"

# Patterns for auto-finding ISM PDFs in common download locations
_ISM_MFG_PATTERNS = ["*ISM*Mfg*", "*ISM*Manufact*", "*ROB*Mfg*", "*ROB*Manufact*", "*PMI*Report*"]
_ISM_SVC_PATTERNS = ["*ISM*Svc*", "*ISM*Service*", "*ROB*Svc*", "*ROB*Service*", "*NMI*Report*"]


def _get_download_dirs() -> list[Path]:
    """Return common download directories to scan for ISM PDFs."""
    dirs = []
    if sys.platform == "win32":
        profile = os.environ.get("USERPROFILE", "")
        if profile:
            dirs.append(Path(profile) / "Downloads")
        import string
        for letter in string.ascii_uppercase:
            p = Path(f"{letter}:") / "Downloads"
            if p.is_dir() and p not in dirs:
                dirs.append(p)
    else:
        # Linux / macOS
        home = Path.home()
        for name in ("Downloads", "downloads"):
            p = home / name
            if p.is_dir() and p not in dirs:
                dirs.append(p)
        # XDG download dir
        xdg = os.environ.get("XDG_DOWNLOAD_DIR")
        if xdg:
            p = Path(xdg)
            if p.is_dir() and p not in dirs:
                dirs.append(p)
    return [d for d in dirs if d.is_dir()]


def _find_ism_pdfs(patterns: list[str]) -> Path | None:
    """Find most recent ISM PDF matching any pattern in download dirs."""
    candidates: list[Path] = []
    for d in _get_download_dirs():
        for pat in patterns:
            for f in d.glob(pat + ".pdf"):
                candidates.append(f)
            # Also check case-insensitive by lowering
            for f in d.glob(pat.lower() + ".pdf"):
                if f not in candidates:
                    candidates.append(f)
    if not candidates:
        return None
    # Return most recently modified
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0]


def _get_ism_cache_status() -> dict:
    """Check what ISM data is already cached."""
    import config as parent_config
    cache_dir = parent_config.CACHE_DIR
    status = {"manufacturing": [], "services": []}
    if not cache_dir.is_dir():
        return status
    for path in sorted(cache_dir.glob("ism_*.json")):
        name = path.stem  # e.g. ism_manufacturing_2025_01
        parts = name.split("_")
        if len(parts) >= 4:
            rtype = parts[1]
            try:
                year, month = int(parts[2]), int(parts[3])
                if rtype in status:
                    status[rtype].append(f"{year}-{month:02d}")
            except ValueError:
                pass
    return status


# ---------------------------------------------------------------------------
# Main Application
# ---------------------------------------------------------------------------
class WISSApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("WISS Investment Analyzer")
        self.root.geometry("920x780")
        self.root.minsize(800, 650)

        # Set icon
        icon_path = _THIS_DIR / "app_icon.ico"
        if icon_path.exists():
            try:
                if sys.platform == "win32":
                    self.root.iconbitmap(str(icon_path))
                else:
                    # On Linux, try loading .ico as a PhotoImage
                    img = tk.PhotoImage(file=str(icon_path))
                    self.root.iconphoto(True, img)
            except Exception:
                pass

        # Colours
        self.BG = "#f5f7fa"
        self.ACCENT = "#1a5276"
        self.GREEN = "#27ae60"
        self.RED = "#c0392b"
        self.AMBER = "#f39c12"
        self.WHITE = "#ffffff"

        self.root.configure(bg=self.BG)

        # Communication queue
        self.msg_queue: queue.Queue = queue.Queue()
        self.running = False
        self.pipeline_result = None
        self.excel_path: Path | None = None

        self._build_ui()
        self._poll_queue()

    # -----------------------------------------------------------------------
    # UI Construction
    # -----------------------------------------------------------------------
    def _build_ui(self):
        # Title bar
        title_frame = tk.Frame(self.root, bg=self.ACCENT, pady=8)
        title_frame.pack(fill="x")
        tk.Label(
            title_frame, text="  WISS  Investment Analyzer",
            bg=self.ACCENT, fg="white", font=(_UI_FONT, 16, "bold"),
        ).pack(side="left", padx=10)

        # Main content
        main = tk.Frame(self.root, bg=self.BG, padx=15, pady=10)
        main.pack(fill="both", expand=True)

        # ── Settings Frame ──
        settings_lf = tk.LabelFrame(
            main, text=" Settings ", font=(_UI_FONT, 10, "bold"),
            bg=self.BG, padx=10, pady=8,
        )
        settings_lf.pack(fill="x", pady=(0, 8))

        # Row 1: checkboxes + top N
        row1 = tk.Frame(settings_lf, bg=self.BG)
        row1.pack(fill="x", pady=2)

        self.offline_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            row1, text="Offline Mode", variable=self.offline_var,
            style="Big.TCheckbutton",
        ).pack(side="left", padx=(0, 20))

        self.halal_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            row1, text="Halal Screening", variable=self.halal_var,
            style="Big.TCheckbutton",
        ).pack(side="left", padx=(0, 20))

        tk.Label(row1, text="Top results:", bg=self.BG, font=(_UI_FONT, 10)).pack(side="left")
        self.top_n_var = tk.IntVar(value=10)
        ttk.Spinbox(
            row1, from_=5, to=50, width=5, textvariable=self.top_n_var,
            style="Big.TSpinbox",
        ).pack(side="left", padx=(4, 0))

        # ── ISM Reports Section ──
        ism_lf = tk.LabelFrame(
            settings_lf, text=" ISM Reports ", font=(_UI_FONT, 9, "bold"),
            bg=self.BG, padx=8, pady=6,
        )
        ism_lf.pack(fill="x", pady=(4, 4))

        # ISM cache status
        ism_status_row = tk.Frame(ism_lf, bg=self.BG)
        ism_status_row.pack(fill="x", pady=(0, 4))

        self.ism_status_label = tk.Label(
            ism_status_row, text="", bg=self.BG, font=(_UI_FONT, 8),
            fg="#666", anchor="w",
        )
        self.ism_status_label.pack(side="left", fill="x", expand=True)
        self._refresh_ism_status()

        # Row: ISM Mfg PDF
        mfg_row = tk.Frame(ism_lf, bg=self.BG)
        mfg_row.pack(fill="x", pady=1)

        tk.Label(mfg_row, text="Mfg PDF:", bg=self.BG, font=(_UI_FONT, 9), width=8, anchor="e").pack(side="left")
        self.ism_mfg_var = tk.StringVar()
        tk.Entry(mfg_row, textvariable=self.ism_mfg_var, width=45, font=(_UI_FONT, 9)).pack(side="left", padx=4)
        tk.Button(
            mfg_row, text="Browse", command=lambda: self._browse_pdf(self.ism_mfg_var),
            font=(_UI_FONT, 8), width=6,
        ).pack(side="left", padx=2)

        # Row: ISM Svc PDF
        svc_row = tk.Frame(ism_lf, bg=self.BG)
        svc_row.pack(fill="x", pady=1)

        tk.Label(svc_row, text="Svc PDF:", bg=self.BG, font=(_UI_FONT, 9), width=8, anchor="e").pack(side="left")
        self.ism_svc_var = tk.StringVar()
        tk.Entry(svc_row, textvariable=self.ism_svc_var, width=45, font=(_UI_FONT, 9)).pack(side="left", padx=4)
        tk.Button(
            svc_row, text="Browse", command=lambda: self._browse_pdf(self.ism_svc_var),
            font=(_UI_FONT, 8), width=6,
        ).pack(side="left", padx=2)

        # Row: Action buttons
        ism_btn_row = tk.Frame(ism_lf, bg=self.BG)
        ism_btn_row.pack(fill="x", pady=(6, 2))

        tk.Button(
            ism_btn_row, text="Auto-find PDFs", command=self._auto_find_ism,
            bg="#5dade2", fg="white", font=(_UI_FONT, 8, "bold"),
            relief="flat", padx=8, pady=2, cursor="hand2",
        ).pack(side="left", padx=(0, 6))

        tk.Button(
            ism_btn_row, text="Download Mfg Report", command=lambda: webbrowser.open(ISM_MFG_URL),
            bg="#aab7b8", fg="#2c3e50", font=(_UI_FONT, 8),
            relief="flat", padx=6, pady=2, cursor="hand2",
        ).pack(side="left", padx=(0, 4))

        tk.Button(
            ism_btn_row, text="Download Svc Report", command=lambda: webbrowser.open(ISM_SVC_URL),
            bg="#aab7b8", fg="#2c3e50", font=(_UI_FONT, 8),
            relief="flat", padx=6, pady=2, cursor="hand2",
        ).pack(side="left", padx=(0, 4))

        self.ism_find_label = tk.Label(
            ism_btn_row, text="", bg=self.BG, font=(_UI_FONT, 8), fg="#27ae60",
        )
        self.ism_find_label.pack(side="left", padx=6)

        # Row 3: Sector selection
        row3 = tk.Frame(settings_lf, bg=self.BG)
        row3.pack(fill="x", pady=4)

        tk.Label(row3, text="Sectors:", bg=self.BG, font=(_UI_FONT, 9)).pack(side="left", anchor="n", pady=2)

        sector_frame = tk.Frame(row3, bg=self.BG)
        sector_frame.pack(side="left", padx=4, fill="x", expand=True)

        self.sector_listbox = tk.Listbox(
            sector_frame, selectmode="multiple", height=min(len(GICS_SECTORS), 11),
            exportselection=False, font=(_UI_FONT, 9),
        )
        for s in GICS_SECTORS:
            self.sector_listbox.insert("end", s)
        self.sector_listbox.pack(side="left", fill="x", expand=True)

        sb = ttk.Scrollbar(sector_frame, orient="vertical", command=self.sector_listbox.yview)
        sb.pack(side="right", fill="y")
        self.sector_listbox.config(yscrollcommand=sb.set)

        tk.Label(
            row3, text="(Select none = all sectors)", bg=self.BG,
            font=(_UI_FONT, 8), fg="gray",
        ).pack(side="left", padx=8)

        # ── Buttons ──
        btn_frame = tk.Frame(main, bg=self.BG)
        btn_frame.pack(fill="x", pady=6)

        self.run_btn = tk.Button(
            btn_frame, text="  Run Analysis  ", command=self._on_run,
            bg=self.ACCENT, fg="white", font=(_UI_FONT, 11, "bold"),
            relief="flat", padx=16, pady=6, cursor="hand2",
        )
        self.run_btn.pack(side="left")

        self.excel_btn = tk.Button(
            btn_frame, text="  Open Excel  ", command=self._on_open_excel,
            bg="#2e86c1", fg="white", font=(_UI_FONT, 10),
            relief="flat", padx=12, pady=5, cursor="hand2", state="disabled",
        )
        self.excel_btn.pack(side="left", padx=12)

        self.stop_btn = tk.Button(
            btn_frame, text="  Stop  ", command=self._on_stop,
            bg=self.RED, fg="white", font=(_UI_FONT, 10),
            relief="flat", padx=12, pady=5, state="disabled",
        )
        self.stop_btn.pack(side="left")

        # ── Progress ──
        prog_frame = tk.Frame(main, bg=self.BG)
        prog_frame.pack(fill="x", pady=(4, 2))

        self.progress_label = tk.Label(
            prog_frame, text="Ready", bg=self.BG, font=(_UI_FONT, 9),
            anchor="w",
        )
        self.progress_label.pack(fill="x")

        self.progress_bar = ttk.Progressbar(
            prog_frame, maximum=7, mode="determinate", length=400,
        )
        self.progress_bar.pack(fill="x", pady=2)

        # ── Results Table ──
        results_lf = tk.LabelFrame(
            main, text=" Results ", font=(_UI_FONT, 10, "bold"),
            bg=self.BG, padx=5, pady=5,
        )
        results_lf.pack(fill="both", expand=True, pady=(4, 4))

        cols = ("rank", "ticker", "company", "sector", "halal", "entry", "stop", "target", "score", "action")
        self.tree = ttk.Treeview(results_lf, columns=cols, show="headings", height=10)

        col_widths = {
            "rank": 40, "ticker": 60, "company": 160, "sector": 130,
            "halal": 60, "entry": 75, "stop": 75, "target": 75,
            "score": 50, "action": 60,
        }
        col_labels = {
            "rank": "#", "ticker": "Ticker", "company": "Company",
            "sector": "Sector", "halal": "Halal", "entry": "Entry",
            "stop": "Stop", "target": "Target", "score": "Score",
            "action": "Action",
        }
        for c in cols:
            self.tree.heading(c, text=col_labels[c])
            self.tree.column(c, width=col_widths[c], minwidth=30, anchor="center")
        self.tree.column("company", anchor="w")
        self.tree.column("sector", anchor="w")

        # Style tags for action colors
        self.tree.tag_configure("buy", background="#d5f5e3")
        self.tree.tag_configure("watch", background="#fef9e7")
        self.tree.tag_configure("avoid", background="#fadbd8")

        tree_scroll = ttk.Scrollbar(results_lf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=tree_scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        tree_scroll.pack(side="right", fill="y")

        # ── Log Panel ──
        log_lf = tk.LabelFrame(
            main, text=" Log ", font=(_UI_FONT, 9),
            bg=self.BG, padx=5, pady=3,
        )
        log_lf.pack(fill="x", pady=(2, 0))

        self.log_text = tk.Text(
            log_lf, height=5, wrap="word", font=(_MONO_FONT, 8),
            bg="#1e1e1e", fg="#d4d4d4", insertbackground="white",
        )
        self.log_text.pack(fill="x")
        log_scroll = ttk.Scrollbar(log_lf, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=log_scroll.set)

        # ── Status Bar ──
        self.status_var = tk.StringVar(value="Ready")
        status_bar = tk.Label(
            self.root, textvariable=self.status_var, bg="#dfe6e9",
            font=(_UI_FONT, 8), anchor="w", padx=10, pady=3,
        )
        status_bar.pack(fill="x", side="bottom")

    # -----------------------------------------------------------------------
    # Actions
    # -----------------------------------------------------------------------
    def _browse_pdf(self, var: tk.StringVar):
        path = filedialog.askopenfilename(
            title="Select ISM PDF",
            filetypes=[("PDF Files", "*.pdf"), ("All Files", "*.*")],
        )
        if path:
            var.set(path)

    def _refresh_ism_status(self):
        """Update the ISM cache status label."""
        try:
            status = _get_ism_cache_status()
            parts = []
            for rtype in ("manufacturing", "services"):
                months = status.get(rtype, [])
                if months:
                    label = "Mfg" if rtype == "manufacturing" else "Svc"
                    parts.append(f"{label}: {', '.join(months[-3:])}")
                    if len(months) > 3:
                        parts[-1] += f" (+{len(months)-3} more)"
            if parts:
                self.ism_status_label.config(
                    text="Cached: " + "  |  ".join(parts),
                    fg=self.GREEN,
                )
            else:
                self.ism_status_label.config(
                    text="No ISM data cached. Load PDFs or download from ISM website.",
                    fg="#e74c3c",
                )
        except Exception:
            self.ism_status_label.config(text="", fg="#666")

    def _auto_find_ism(self):
        """Scan Downloads folders for recent ISM PDF files."""
        found = 0
        mfg = _find_ism_pdfs(_ISM_MFG_PATTERNS)
        if mfg:
            self.ism_mfg_var.set(str(mfg))
            found += 1

        svc = _find_ism_pdfs(_ISM_SVC_PATTERNS)
        if svc:
            self.ism_svc_var.set(str(svc))
            found += 1

        if found:
            self.ism_find_label.config(
                text=f"Found {found} PDF(s)",
                fg=self.GREEN,
            )
        else:
            self.ism_find_label.config(
                text="No ISM PDFs found in Downloads",
                fg=self.RED,
            )
        # Clear message after 5 seconds
        self.root.after(5000, lambda: self.ism_find_label.config(text=""))

    def _on_run(self):
        if self.running:
            return

        self.running = True
        self.run_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self.excel_btn.config(state="disabled")
        self.progress_bar["value"] = 0
        self.progress_label.config(text="Starting analysis...")
        self.status_var.set("Running...")

        # Clear results
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.log_text.delete("1.0", "end")

        # Collect settings
        settings = {
            "offline": self.offline_var.get(),
            "halal": self.halal_var.get(),
            "top_n": self.top_n_var.get(),
            "ism_mfg": self.ism_mfg_var.get() or None,
            "ism_svc": self.ism_svc_var.get() or None,
            "sectors": self._get_selected_sectors(),
        }

        # Install log handler
        handler = QueueHandler(self.msg_queue)
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S"))
        logging.getLogger().addHandler(handler)

        # Run in background thread
        thread = threading.Thread(target=self._run_pipeline, args=(settings, handler), daemon=True)
        thread.start()

    def _on_stop(self):
        # We can't truly kill the thread, but we signal it
        self.running = False
        self.msg_queue.put(("status", "Stopping... (will finish current operation)"))

    def _on_open_excel(self):
        if self.excel_path and self.excel_path.exists():
            try:
                import subprocess
                if sys.platform == "win32":
                    os.startfile(str(self.excel_path))
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", str(self.excel_path)])
                else:
                    subprocess.Popen(["xdg-open", str(self.excel_path)])
            except OSError as e:
                messagebox.showerror("Error", f"Could not open file: {e}")
        else:
            messagebox.showinfo("Info", "No Excel file generated yet.")

    def _get_selected_sectors(self) -> list[str] | None:
        indices = self.sector_listbox.curselection()
        if not indices:
            return None  # all sectors
        return [self.sector_listbox.get(i) for i in indices]

    # -----------------------------------------------------------------------
    # Pipeline Worker (runs in background thread)
    # -----------------------------------------------------------------------
    def _run_pipeline(self, settings: dict, handler: logging.Handler):
        try:
            self._do_pipeline(settings)
        except Exception as e:
            self.msg_queue.put(("error", str(e)))
        finally:
            logging.getLogger().removeHandler(handler)
            self.msg_queue.put(("done", None))

    def _do_pipeline(self, settings: dict):
        import config as parent_config
        from wiss_analyzer import config as wiss_config
        from wiss_analyzer.layer1_world import run_layer1
        from wiss_analyzer.layer2_industry import run_layer2
        from wiss_analyzer.layer3_fundamentals import run_layer3
        from wiss_analyzer.layer4_halal import run_layer4
        from wiss_analyzer.layer5_sentiment import run_layer5
        from wiss_analyzer.layer6_technicals import run_layer6
        from wiss_analyzer.layer7_correlation import run_layer7
        from wiss_analyzer.universe import fetch_sp500_constituents
        from wiss_analyzer.excel_output import write_workbook
        from wiss_analyzer.models import PipelineResult
        from wiss_analyzer.scoring import build_candidates

        # Validate API key
        if not settings["offline"] and parent_config.FRED_API_KEY == "YOUR_FRED_API_KEY_HERE":
            self.msg_queue.put(("error", "FRED API key not set! Edit config.py or set FRED_API_KEY env variable."))
            return

        # Layer 1
        self.msg_queue.put(("progress", 1, "World View — Leading Indicators"))
        world = run_layer1(
            offline=settings["offline"],
            ism_mfg_path=settings["ism_mfg"],
            ism_svc_path=settings["ism_svc"],
        )
        if not self.running:
            return

        # Layer 2
        self.msg_queue.put(("progress", 2, "Industry / Sector Analysis"))
        industry = run_layer2(world)
        if not self.running:
            return

        # Universe
        universe = fetch_sp500_constituents(offline=settings["offline"])

        # Layer 3
        self.msg_queue.put(("progress", 3, "Fundamental Screening"))
        fundamentals = run_layer3(industry, universe, sectors_override=settings["sectors"])
        passing = [f for f in fundamentals if f.passed]
        if not self.running:
            return

        # Layer 4
        if settings["halal"]:
            self.msg_queue.put(("progress", 4, "Halal Screening"))
            halal_results = run_layer4(passing)
        else:
            self.msg_queue.put(("progress", 4, "Halal Screening (skipped)"))
            halal_results = [(f, None) for f in passing]
        if not self.running:
            return

        # Layer 5
        self.msg_queue.put(("progress", 5, "Sentiment & Catalyst Analysis"))
        sentiment_results = run_layer5(halal_results)
        if not self.running:
            return

        # Layer 6
        self.msg_queue.put(("progress", 6, "Technical Analysis"))
        tech_results = run_layer6(sentiment_results)
        if not self.running:
            return

        # Scoring
        self.msg_queue.put(("progress", 7, "Composite Scoring"))
        candidates = build_candidates(world, industry, tech_results, wiss_config.SCORE_WEIGHTS)
        if not self.running:
            return

        # Layer 7
        self.msg_queue.put(("progress", 7, "Correlation Validation"))
        correlations = run_layer7(world)
        if not self.running:
            return

        # Build result
        result = PipelineResult(
            world_view=world,
            industry_view=industry,
            stock_candidates=candidates,
            correlation_checks=correlations,
            run_timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )

        # Excel
        self.msg_queue.put(("progress", 7, "Generating Excel report"))
        excel_path = write_workbook(result, top_n=settings["top_n"])

        self.msg_queue.put(("result", result, excel_path))

    # -----------------------------------------------------------------------
    # Queue Polling (runs on GUI thread)
    # -----------------------------------------------------------------------
    def _poll_queue(self):
        try:
            while True:
                msg = self.msg_queue.get_nowait()
                self._handle_message(msg)
        except queue.Empty:
            pass
        self.root.after(100, self._poll_queue)

    def _handle_message(self, msg):
        kind = msg[0]

        if kind == "progress":
            _, layer, text = msg
            self.progress_bar["value"] = layer
            self.progress_label.config(text=f"Layer {layer}/7 — {text}")
            self.status_var.set(f"Running Layer {layer}: {text}")

        elif kind == "log":
            _, text = msg
            self.log_text.insert("end", text + "\n")
            self.log_text.see("end")

        elif kind == "result":
            _, result, excel_path = msg
            self.pipeline_result = result
            self.excel_path = Path(excel_path) if excel_path else None
            self._populate_results(result)

        elif kind == "error":
            _, error_msg = msg
            messagebox.showerror("Error", error_msg)
            self.status_var.set(f"Error: {error_msg}")

        elif kind == "done":
            self.running = False
            self.run_btn.config(state="normal")
            self.stop_btn.config(state="disabled")
            if self.excel_path:
                self.excel_btn.config(state="normal")
            if self.pipeline_result:
                n = len(self.pipeline_result.stock_candidates)
                self.progress_label.config(text=f"Complete — {n} candidates analysed")
                self.status_var.set(
                    f"Done. {n} candidates. "
                    f"Excel: {self.excel_path.name if self.excel_path else 'N/A'}"
                )
            elif "Error" not in self.status_var.get():
                self.status_var.set("Stopped.")
            self._refresh_ism_status()

        elif kind == "status":
            _, text = msg
            self.status_var.set(text)

    def _populate_results(self, result):
        """Fill the results Treeview with stock candidates."""
        for item in self.tree.get_children():
            self.tree.delete(item)

        top_n = self.top_n_var.get()
        for i, sc in enumerate(result.stock_candidates[:top_n], 1):
            halal_str = ""
            if sc.halal is None:
                halal_str = "N/A"
            elif sc.halal.verdict == "HALAL":
                halal_str = "YES"
            elif sc.halal.verdict == "DOUBTFUL":
                halal_str = "?"
            else:
                halal_str = "NO"

            entry_str = f"${sc.entry_price:,.0f}" if sc.entry_price else ""
            stop_str = f"${sc.stop_loss:,.0f}" if sc.stop_loss else ""
            target_str = f"${sc.target_price:,.0f}" if sc.target_price else ""

            tag = sc.action.lower() if sc.action in ("BUY", "WATCH", "AVOID") else ""

            self.tree.insert("", "end", values=(
                i, sc.ticker, sc.name[:30], sc.sector[:25],
                halal_str, entry_str, stop_str, target_str,
                f"{sc.composite_score:.0f}", sc.action,
            ), tags=(tag,))


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main():
    root = tk.Tk()

    # Use a modern theme
    style = ttk.Style()
    preferred = ["vista", "clam", "alt"] if sys.platform == "win32" else ["clam", "alt"]
    for theme in preferred:
        try:
            style.theme_use(theme)
            break
        except Exception:
            continue

    # Larger checkbutton indicators and spinbox arrows
    style.configure("Big.TCheckbutton", indicatorsize=18, font=("Sans", 10))
    style.configure("Big.TSpinbox", arrowsize=18, font=("Sans", 10))

    app = WISSApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
