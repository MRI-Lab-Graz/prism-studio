#!/usr/bin/env python3
"""
Web interface for prism
A simple Flask web app that provides a user-friendly interface for dataset validation

This module has been refactored to use modular components from src/web/:
- src/web/utils.py: Utility functions (path handling, error formatting)
- src/web/validation.py: Validation logic and progress tracking
- src/web/upload.py: File upload processing
"""

import os
import sys

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass


def _safe_print(message: str) -> None:
    """print() that can't crash shutdown/atexit paths on a non-UTF-8 stdout.

    Module-loading test harnesses (and some embedded/frozen consoles) can
    leave ``sys.stdout`` on a narrow codec like cp1252 even after the
    reconfigure above, e.g. when something re-imports this module after
    swapping stdout out from under it. Losing the cleanup/exit path to a
    UnicodeEncodeError is worse than dropping a glyph.
    """
    try:
        print(message)
    except UnicodeEncodeError:
        encoding = getattr(sys.stdout, "encoding", None) or "ascii"
        print(message.encode(encoding, errors="replace").decode(encoding))


import time
import webbrowser
import threading
import socket
import uuid
import atexit
import logging
import json
import ipaddress
import http.client
import requests
import secrets
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import TextIO
from typing import Any, Dict, Optional
from flask import (
    Flask,
    abort,
    render_template,
    request,
    jsonify,
    redirect,
    url_for,
    session,
)

# Ensure we can import core validator logic from src
if getattr(sys, "frozen", False):
    # Running in a PyInstaller bundle
    BASE_DIR = Path(sys._MEIPASS)  # type: ignore
else:
    # Running in a normal Python environment
    BASE_DIR = Path(__file__).resolve().parent

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

def _install_dir() -> Path:
    return BASE_DIR if getattr(sys, "frozen", False) else BASE_DIR.parent


def _version_and_location() -> str:
    """The running version and the folder it runs from: tells an old install from the new one."""
    from src import __version__

    return f"{__version__} ({_install_dir()})"


# Browsers --browser-app can target, keyed by the name the user passes.
# macOS is looked up by app-bundle name (launched via `open -a`); Windows/Linux
# by executable path, same style as _find_chromium_browser() above.
_NAMED_BROWSERS: Dict[str, Dict[str, Any]] = {
    "safari": {"mac_app": "Safari"},
    "chrome": {
        "mac_app": "Google Chrome",
        "win_paths": [os.path.join("Google", "Chrome", "Application", "chrome.exe")],
        "linux_names": ["google-chrome-stable", "google-chrome"],
    },
    "brave": {
        "mac_app": "Brave Browser",
        "win_paths": [os.path.join("BraveSoftware", "Brave-Browser", "Application", "brave.exe")],
        "linux_names": ["brave-browser", "brave"],
    },
    "edge": {
        "mac_app": "Microsoft Edge",
        "win_paths": [os.path.join("Microsoft", "Edge", "Application", "msedge.exe")],
        "linux_names": ["microsoft-edge-stable", "microsoft-edge"],
    },
    "firefox": {
        "mac_app": "Firefox",
        "win_paths": [os.path.join("Mozilla Firefox", "firefox.exe")],
        "linux_names": ["firefox"],
    },
    "opera": {
        "mac_app": "Opera",
        "win_paths": [os.path.join("Opera", "launcher.exe")],
        "linux_names": ["opera"],
    },
    "vivaldi": {
        "mac_app": "Vivaldi",
        "win_paths": [os.path.join("Vivaldi", "Application", "vivaldi.exe")],
        "linux_names": ["vivaldi", "vivaldi-stable"],
    },
}


def _build_parser():
    import argparse

    class PrintVersion(argparse.Action):
        """Like action="version", but the line is printed as it is: argparse wraps it at 80 columns, which
        splits a long install path."""

        def __call__(self, parser, namespace, values, option_string=None):
            print(f"PRISM Studio {_version_and_location()}")
            parser.exit()

    parser = argparse.ArgumentParser(
        description="PRISM Studio",
        epilog="Tip: for best performance use a Chromium-based browser (Chrome, Edge, Brave). "
        "Safari can be slow here, especially with iCloud Private Relay enabled.",
    )
    parser.add_argument("-v", "--version", action=PrintVersion, nargs=0, help="show the version and exit")
    parser.add_argument(
        "--host", default="127.0.0.1", help="Host to bind to (default: 127.0.0.1)"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=5001,
        help="Port to bind to (default: 5001, avoiding macOS Control Center on port 5000)",
    )
    parser.add_argument("--debug", action="store_true", help="Run in debug mode")
    parser.add_argument(
        "--public",
        action="store_true",
        help=(
            "Allow external connections (sets host to 0.0.0.0). There is no login: "
            "access needs the one-time token in the printed URL."
        ),
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not automatically open a browser or native window",
    )
    launch_mode_group = parser.add_mutually_exclusive_group()
    launch_mode_group.add_argument(
        "--window",
        action="store_true",
        help=(
            "Open PRISM Studio in a native app window instead of a browser tab "
            "(default when running as a packaged/frozen app)"
        ),
    )
    launch_mode_group.add_argument(
        "--browser",
        action="store_true",
        help=(
            "Open PRISM Studio in the default web browser "
            "(default when running from source)"
        ),
    )
    parser.add_argument(
        "--browser-app",
        metavar="NAME",
        nargs="?",
        const="",
        default=None,
        help=(
            "Open PRISM Studio in a specific browser instead of the OS default "
            f"(supported names: {', '.join(sorted(_NAMED_BROWSERS))}); "
            "without a name: list the browsers installed here and exit"
        ),
    )
    parser.add_argument(
        "-rp",
        "--recent-project",
        metavar="NAME",
        nargs="?",
        const="",
        default=None,
        help=(
            "Open the recent project with this name (case-insensitive, part of a name is enough) "
            "and start on the project page; if there is none, start as usual; "
            "without a name: list the recent projects and exit"
        ),
    )
    parser.add_argument(
        "-lp",
        "--last-project",
        action="store_true",
        help="Open the project you worked on last (the first recent project); if there is none, start as usual",
    )
    parser.add_argument(
        "--force-clean-start",
        action="store_true",
        help="Force-stop any process using the selected port before launch",
    )
    parser.add_argument(
        "--no-dedicated-terminal",
        action="store_true",
        help="Run without opening a dedicated terminal window",
    )
    return parser


def _startup_colorize(text: str, tone: str) -> str:
    from src.cross_platform import supports_ansi_color

    if not supports_ansi_color():
        return text

    tones = {
        "headline": "1;38;5;238",
        "accent": "1;38;5;35",
        "muted": "38;5;245",
        "ready": "1;38;5;35",
        "warning": "1;38;5;178",
        "error": "1;38;5;160",
        "beam": "1;38;5;255",
        "prism": "38;5;67",
        "red": "38;5;196",
        "orange": "38;5;208",
        "yellow": "38;5;226",
        "green": "38;5;40",
        "blue": "38;5;39",
        "violet": "38;5;135",
        "info": "1;38;5;39",
    }
    code = tones.get(tone)
    if not code:
        return text
    return f"\033[{code}m{text}\033[0m"


_RAINBOW = ("red", "orange", "yellow", "green", "blue", "violet")


def _startup_logo(columns: Optional[int] = None) -> str:
    """The PRISM logo: a beam enters the prism on the left and fans out as a rainbow. The name sits on the
    prism's base and the version in the white beam. `columns` is how far the light has travelled (animation);
    None is the finished logo."""
    from src import __version__

    version = f" v{__version__} "
    base = max(13, len(version) + 11)  # columns left of the apex; wide enough for the version in the beam
    beam_width = base - 5  # the beam row's length: how far the light travels before it splits
    rows = []
    for r in range(9):
        left = base - r
        inside = "_ PRISM Studio _" if r == 8 else " " * (2 * r)
        face = "/" + inside + "\\"
        row = " " * left
        if r == 5:
            pad = left - len(version)
            beam = "=" * (pad // 2) + version + "=" * (pad - pad // 2)
            row = _startup_colorize(beam[:columns].ljust(left), "beam")
        row += _startup_colorize(face, "prism")
        if r >= 3:
            ray = 4 + 2 * (r - 3)
            if columns is not None:  # each colour leaves the prism two steps after the one above it
                ray = max(0, min(ray, columns - beam_width - 2 * (r - 3)))
            row += _startup_colorize("=" * ray, _RAINBOW[r - 3])
        rows.append(row)
    return "\n".join(rows)


def _startup_logo_frames() -> list[str]:
    """The logo column by column, until it is the finished one."""
    finished = _startup_logo()
    frames = [_startup_logo(0)]
    while frames[-1] != finished:
        frames.append(_startup_logo(len(frames)))
    return frames


def _print_startup_logo() -> None:
    """Print the logo, drawn in place once if this is a colour terminal in which no row wraps and
    all 9 rows fit above the cursor."""
    import re
    import shutil
    import time

    from src.cross_platform import supports_ansi_color

    logo = _startup_logo()
    widest = len(re.sub(r"\x1b\[[0-9;]*m", "", logo.splitlines()[-1]))
    size = shutil.get_terminal_size()
    if not supports_ansi_color() or size.columns <= widest or size.lines < 10:
        print(logo)
        return
    for number, frame in enumerate(_startup_logo_frames()):
        if number:
            sys.stdout.write("\033[9F")  # back to the first of the 9 rows; rows only ever grow
        print(frame, flush=True)
        time.sleep(0.025)


# Answer -v/--help at once: before the banner, pre-flight checks and app setup below.
if __name__ == "__main__" and {"-v", "--version", "-h", "--help"} & set(sys.argv[1:]):
    if {"-v", "--version"} & set(sys.argv[1:]):
        print(_startup_logo())
    _build_parser().parse_args()  # prints the version or the usage and exits

os.environ.setdefault("PRISM_STARTUP_HIDE_DETAILS", "1")

from src.cross_platform import ensure_user_bin_on_path

ensure_user_bin_on_path()

from src.dedicated_terminal import should_stream_frozen_logs_to_attached_terminal

# Setup logging for compiled version (no console on Windows)
if getattr(sys, "frozen", False):
    import logging

    log_file = Path.home() / "prism_studio.log"
    logging.basicConfig(
        filename=str(log_file),
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
    )

    # Redirect stdout/stderr to log file for compiled version
    class LogWriter:
        def __init__(self, logger, level, stream: Optional[TextIO] = None):
            self.logger = logger
            self.level = level
            self.stream = stream

        def write(self, message):
            if message.strip():
                self.logger.log(self.level, message.strip())
                if self.stream is not None:
                    self.stream.write(message)

        def flush(self):
            if self.stream is not None:
                self.stream.flush()

    def _open_attached_console_stream() -> Optional[TextIO]:
        if not should_stream_frozen_logs_to_attached_terminal(
            frozen=True,
            env=os.environ,
            attached_env_name="PRISM_DEDICATED_TERMINAL_ATTACHED",
        ):
            return None
        if not sys.platform.startswith("win"):
            return None

        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            attach_parent_process = -1
            if kernel32.AttachConsole(attach_parent_process) == 0:
                error_code = kernel32.GetLastError()
                # ERROR_ACCESS_DENIED means the process is already attached.
                if error_code != 5:
                    return None

            return open("CONOUT$", "w", encoding="utf-8", buffering=1)
        except Exception:
            return None

    logger = logging.getLogger()
    console_stream = _open_attached_console_stream()
    sys.stdout = LogWriter(logger, logging.INFO, stream=console_stream)
    sys.stderr = LogWriter(logger, logging.ERROR, stream=console_stream)

    # Startup summary is printed later in a structured form.


def _startup_module_check() -> None:
    """Warn early if critical modules are not importable in this runtime layout."""
    import importlib.util

    required_modules = [
        "src.participants_converter",
        "src.web.blueprints.conversion",
    ]

    missing = [m for m in required_modules if importlib.util.find_spec(m) is None]
    if missing:
        print("[WARN]  Missing critical modules: " + ", ".join(missing))
        print(
            "[WARN]  Please run setup and verify app/src contains required modules for this build."
        )


def _print_startup_intro() -> None:
    print()
    print(_startup_colorize("MRI-LAB Graz", "accent"))
    print(_startup_colorize("Structured research data, without the friction.", "muted"))
    print()
    _print_startup_logo()
    print()
    print(_startup_colorize("You need friction to walk. Not to work.", "muted"))
    print()


def _print_startup_step(label: str, state: str = "ready", detail: str = "") -> None:
    """Report a pre-flight step; a step that is ready says nothing."""
    if state == "ready":
        return
    icon = {"warning": "!", "error": "✗", "info": "•"}.get(
        state, "•"
    )
    state_label = {
        "warning": "attention",
        "error": "failed",
        "info": "in progress",
    }.get(state, state)
    base = f"  {icon} {label:<22} {state_label}"
    if detail:
        base = f"{base}  {detail}"
    print(_startup_colorize(base, state if state in {"ready", "warning", "error", "info"} else "muted"))


def _print_startup_dependency_step(label: str, binary: str) -> None:
    """Print a concise dependency status line for optional launcher tools."""
    available = bool(shutil.which(binary))
    if available:
        _print_startup_step(label)
        return

    _print_startup_step(label, "warning", "not installed (optional)")


def _print_startup_ready(url: str, *, public: bool, log_file: Path | None = None) -> None:
    print()
    print(_startup_colorize(f"Version: {_version_and_location()}", "accent"))
    print(_startup_colorize(f"Open in browser: {url}", "info"))
    if public:
        print(_startup_colorize("Mode: public access enabled for this session.", "warning"))
    if log_file is not None:
        print(_startup_colorize(f"Startup log: {log_file}", "muted"))
    print(_startup_colorize("Status: ready. Launching the interface now.", "ready"))
    print(_startup_colorize("Press Ctrl+C to stop the server", "muted"))
    print()


_print_startup_intro()
_startup_module_check()
_print_startup_dependency_step("DataLad", "datalad")
_print_startup_dependency_step("git-annex", "git-annex")


def _print_startup_welcome(url: str, *, public: bool, log_file: Path | None = None) -> None:
    """Print a concise, friendlier startup summary for terminal launches."""
    _print_startup_ready(url, public=public, log_file=log_file)


def _show_startup_dialog(url: str) -> None:
    """Show a small startup window with progress for compiled desktop builds."""
    try:
        import tkinter as tk
        from tkinter import ttk

        root = tk.Tk()
        root.title("PRISM Studio")
        root.configure(bg="#f6f8f5")
        root.geometry("460x230")
        root.resizable(False, False)
        root.attributes("-topmost", True)

        container = tk.Frame(root, bg="#f6f8f5", padx=24, pady=20)
        container.pack(fill="both", expand=True)

        tk.Label(
            container,
            text="PRISM Studio",
            font=("Segoe UI", 18, "bold"),
            anchor="w",
            bg="#f6f8f5",
            fg="#24313f",
        ).pack(fill="x")

        tk.Label(
            container,
            text="Structured research data, without the friction.",
            font=("Segoe UI", 11),
            anchor="w",
            bg="#f6f8f5",
            fg="#52616f",
            pady=(6, 0),
        ).pack(fill="x")

        tk.Label(
            container,
            text="You need friction to walk.",
            font=("Segoe UI", 11),
            anchor="w",
            bg="#f6f8f5",
            fg="#52616f",
        ).pack(fill="x")

        tk.Label(
            container,
            text="Not to work.",
            font=("Segoe UI", 11),
            anchor="w",
            bg="#f6f8f5",
            fg="#52616f",
            pady=(0, 6),
        ).pack(fill="x")

        tk.Label(
            container,
            text="MRI-LAB GRAZ",
            font=("Segoe UI", 10, "bold"),
            anchor="w",
            bg="#f6f8f5",
            fg="#1a744d",
            pady=2,
        ).pack(fill="x")

        status_frame = tk.Frame(container, bg="#eaf4ee", padx=14, pady=12)
        status_frame.pack(fill="x", pady=(14, 0))

        tk.Label(
            status_frame,
            text="Running pre-flight checks",
            font=("Segoe UI", 11, "bold"),
            anchor="w",
            bg="#eaf4ee",
            fg="#24313f",
        ).pack(fill="x")

        ttk.Progressbar(status_frame, mode="indeterminate", length=360).pack(
            fill="x", pady=(10, 8)
        )
        progressbar = status_frame.winfo_children()[-1]
        progressbar.start(12)

        tk.Label(
            status_frame,
            text="Opening your workspace in the browser. Details stay in the terminal.",
            font=("Segoe UI", 9),
            anchor="w",
            justify="left",
            bg="#eaf4ee",
            fg="#52616f",
        ).pack(fill="x")

        tk.Label(
            container,
            text=url,
            font=("Consolas", 9),
            anchor="w",
            bg="#f6f8f5",
            fg="#52616f",
            pady=14,
        ).pack(fill="x")

        root.after(3200, root.destroy)
        root.mainloop()
    except Exception as e:
        print(f"Could not show startup notification: {e}")

# Import refactored web modules
get_error_description: Any = None
get_error_documentation_url: Any = None
shorten_path: Any = None
get_filename_from_path: Any = None
endpoint_exists: Any = None
run_validation: Any = None

from src.cross_platform import safe_path_join
from src.dedicated_terminal import (
    build_unix_dedicated_terminal_command,
    build_windows_dedicated_terminal_command,
    should_relaunch_in_dedicated_terminal,
)
from src.project_manager import ProjectManager
from src.project_session_logging import close_project_session, get_active_project_session_root
from src.version_utils import is_newer_release_available
from src.web.rawdata_lock import install_rawdata_guard, rawdata_lock_context

try:
    from src.web.utils import (
        get_error_description as _get_error_description,
        get_error_documentation_url as _get_error_documentation_url,
        shorten_path as _shorten_path,
        get_filename_from_path as _get_filename_from_path,
        endpoint_exists as _endpoint_exists,
    )
    from src.web.validation import run_validation as _run_validation

    get_error_description = _get_error_description
    get_error_documentation_url = _get_error_documentation_url
    shorten_path = _shorten_path
    get_filename_from_path = _get_filename_from_path
    endpoint_exists = _endpoint_exists
    run_validation = _run_validation

    _print_startup_step("Web modules")
except ImportError as e:
    print(f"[WARN]  Could not import web modules: {e}")
    endpoint_exists = lambda _endpoint: False
    # Fallback definitions will be provided inline if needed

# Legacy alias for backwards compatibility
if run_validation:
    run_main_validator = run_validation
else:
    run_main_validator = None

# Import core components
compute_survey_recipes: Any = None
try:
    from src.recipes_surveys import compute_survey_recipes as _compute_survey_recipes

    compute_survey_recipes = _compute_survey_recipes
except ImportError as e:
    compute_survey_recipes = None
    print(f"[WARN]  Could not import compute_survey_recipes: {e}")


if getattr(sys, "frozen", False):
    template_folder = os.path.join(sys._MEIPASS, "templates")  # type: ignore
    static_folder = os.path.join(sys._MEIPASS, "static")  # type: ignore
    app = Flask(__name__, template_folder=template_folder, static_folder=static_folder)
else:
    app = Flask(__name__)

# Avoid stale ES-module subresources after page-shell/controller refactors.
# The HTML entrypoint is versioned, but nested JS/CSS imports can still be cached
# independently by the browser if Flask serves them with a positive max-age.
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0

# Global shutdown flag to signal graceful termination
_shutdown_requested = threading.Event()
_shutdown_project_manager = ProjectManager()


def cleanup_and_exit(exit_code=0):
    """Cleanup resources and exit the entire process (not just Flask)."""
    try:
        _safe_print("🛑 Cleaning up resources...")
        active_project_root = get_active_project_session_root()
        if active_project_root is not None:
            autosave_result = _shutdown_project_manager.autosave_datalad_snapshot(
                active_project_root,
                reason="prism_closed",
            )
            if autosave_result.get("attempted") and not autosave_result.get("success"):
                print(
                    "[WARN]  DataLad auto-save failed during shutdown: "
                    f"{autosave_result.get('error') or autosave_result.get('message') or 'Unknown error'}"
                )
        close_project_session(reason="prism_closed")
        # Signal shutdown
        _shutdown_requested.set()
        # Give threads a moment to clean up
        time.sleep(0.5)
    except Exception as e:
        print(f"[WARN]  Error during cleanup: {e}")
    finally:
        # Force exit the entire Python process
        # This is necessary for the compiled exe and Waitress server to fully terminate
        # os._exit() immediately terminates all threads and child processes
        _safe_print("🛑 Force exiting process...")
        os._exit(exit_code)


def _handle_uncaught_exception(exc_type, exc_value, exc_traceback):
    """Exit non-zero on crashes instead of letting atexit mask them as a clean exit.

    cleanup_and_exit() always calls os._exit(), which bypasses any exit code
    the interpreter would otherwise have produced for an unhandled exception -
    without this hook every crash looked like a normal exit(0) in logs/launchers.
    """
    if issubclass(exc_type, KeyboardInterrupt):
        cleanup_and_exit(0)
        return
    logging.getLogger().error(
        "Uncaught exception", exc_info=(exc_type, exc_value, exc_traceback)
    )
    cleanup_and_exit(1)


# Secret key for session management.
# Set PRISM_SECRET_KEY to pin sessions across restarts (e.g. reverse-proxy
# deployments); otherwise fall back to a fresh random key per launch so
# session cookies can never be forged by anyone who has read the source.
app.secret_key = os.environ.get("PRISM_SECRET_KEY") or secrets.token_hex(32)
app.config["MAX_CONTENT_LENGTH"] = (
    1024 * 1024 * 1024
)  # 1GB max file size (metadata only)
app.config["MAX_FORM_PARTS"] = 20000  # Allow up to 20000 files/fields in upload
app.config["BASE_DIR"] = BASE_DIR  # Make BASE_DIR available to blueprints

# Track app startup for session management
app.config["PRISM_STARTUP_ID"] = uuid.uuid4().hex

# Populated by main() once args are parsed; used to reject DNS-rebinding /
# cross-origin requests before a server is actually listening publicly.
app.config["PRISM_PUBLIC"] = False
app.config["PRISM_BIND_PORT"] = None

# Load app settings and clear last project on startup (no autoload)
from src.config import load_app_settings, save_app_settings
from src.web.backend_monitoring import emit_backend_request_action

_app_settings = load_app_settings(app_root=str(BASE_DIR))
_app_settings.last_project_path = None
_app_settings.last_project_name = None
save_app_settings(_app_settings, app_root=str(BASE_DIR))
app.config["LAST_PROJECT_PATH"] = None
app.config["LAST_PROJECT_NAME"] = None

# Register JSON Editor blueprint if available
try:
    from src.json_editor_blueprint import create_json_editor_blueprint

    json_editor_bp = create_json_editor_blueprint(bids_folder=None)
    app.register_blueprint(json_editor_bp)
    _print_startup_step("JSON editor")
except ImportError as e:
    print(f"[INFO]  JSON Editor not available: {e}")
except Exception as e:
    print(f"[WARN]  Error registering JSON Editor blueprint: {e}")

# Register REST API blueprint
try:
    from src.api import create_api_blueprint

    schema_dir = str(BASE_DIR / "schemas")
    api_bp = create_api_blueprint(schema_dir=schema_dir)
    app.register_blueprint(api_bp)
    _print_startup_step("REST API")
except ImportError as e:
    print(f"[INFO]  REST API not available: {e}")
except Exception as e:
    print(f"[WARN]  Error registering REST API blueprint: {e}")

# Register Modular Blueprints (individually so one failure doesn't block others)
modular_blueprints = [
    ("src.web.blueprints.neurobagel", "neurobagel_bp", "neurobagel"),
    ("src.web.blueprints.conversion", "conversion_bp", "conversion"),
    (
        "src.web.blueprints.conversion_survey_blueprint",
        "conversion_survey_bp",
        "conversion_survey",
    ),
    (
        "src.web.blueprints.conversion_participants_blueprint",
        "conversion_participants_bp",
        "conversion_participants",
    ),
    (
        "src.web.blueprints.session_map_blueprint",
        "session_map_bp",
        "session_map",
    ),
    (
        "src.web.blueprints.run_map_blueprint",
        "run_map_bp",
        "run_map",
    ),
    (
        "src.web.blueprints.rawdata_blueprint",
        "rawdata_bp",
        "rawdata",
    ),
    (
        "src.web.blueprints.item_map_blueprint",
        "item_map_bp",
        "item_map",
    ),
    (
        "src.web.blueprints.session_assignments_blueprint",
        "session_assignments_bp",
        "session_assignments",
    ),
    (
        "src.web.blueprints.session_order_blueprint",
        "session_order_bp",
        "session_order",
    ),
    ("src.web.blueprints.validation", "validation_bp", "validation"),
    ("src.web.blueprints.tools", "tools_bp", "tools"),
    (
        "src.web.blueprints.tools_template_editor_blueprint",
        "tools_template_editor_bp",
        "tools_template_editor",
    ),
    ("src.web.blueprints.projects", "projects_bp", "projects"),
    (
        "src.web.blueprints.projects_library_blueprint",
        "projects_library_bp",
        "projects_library",
    ),
    (
        "src.web.blueprints.projects_export_blueprint",
        "projects_export_bp",
        "projects_export",
    ),
    (
        "src.web.blueprints.projects_rsync_server_blueprint",
        "projects_rsync_server_bp",
        "projects_rsync_server",
    ),
    (
        "src.web.blueprints.projects_remote_browse_blueprint",
        "projects_remote_browse_bp",
        "projects_remote_browse",
    ),
    (
        "src.web.blueprints.specification_contribute",
        "specification_contribute_bp",
        "specification_contribute",
    ),
]

registered_modular_blueprints: list[str] = []
for module_name, blueprint_attr, label in modular_blueprints:
    try:
        module = __import__(module_name, fromlist=[blueprint_attr])
        blueprint = getattr(module, blueprint_attr)
        app.register_blueprint(blueprint)
        registered_modular_blueprints.append(label)
    except ImportError as e:
        print(f"[WARN]  Could not import modular blueprint '{label}': {e}")
    except Exception as e:
        print(f"[WARN]  Could not register modular blueprint '{label}': {e}")

if registered_modular_blueprints:
    _print_startup_step("Workflow routes")
else:
    print("[WARN]  No modular blueprints were registered")

# Note: METADATA_EXTENSIONS and SKIP_EXTENSIONS are now imported from src.web.upload
# Note: format_validation_results, get_error_description, get_error_documentation_url
#       are now imported from src.web.utils


# Global storage for validation results
validation_results: Dict[str, Any] = {}
app.config["VALIDATION_RESULTS"] = validation_results


GITHUB_TAG_CACHE_TTL_SECONDS = 1800
_github_tag_cache: Dict[str, Any] = {"value": "unknown", "expires_at": 0.0}
GITHUB_LATEST_RELEASE_CACHE_TTL_SECONDS = 21600
_latest_release_cache: Dict[str, Any] = {
    "value": "unknown",
    "url": "https://github.com/MRI-Lab-Graz/prism-studio/releases/latest",
    "expires_at": 0.0,
}

DEDICATED_TERMINAL_ATTACHED_ENV = "PRISM_DEDICATED_TERMINAL_ATTACHED"
DEDICATED_TERMINAL_DISABLED_ENV = "PRISM_DISABLE_DEDICATED_TERMINAL"
DEDICATED_TERMINAL_FORCE_ENV = "PRISM_FORCE_DEDICATED_TERMINAL"


def _build_dedicated_terminal_command() -> str:
    return build_unix_dedicated_terminal_command(
        executable=sys.executable,
        argv_tail=sys.argv[1:],
        attached_env_name=DEDICATED_TERMINAL_ATTACHED_ENV,
    )


def _launch_dedicated_terminal_for_frozen_app() -> bool:
    try:
        if sys.platform == "darwin":
            command = _build_dedicated_terminal_command()
            subprocess.Popen(  # noqa: S603
                [
                    "osascript",
                    "-e",
                    f'tell application "Terminal" to do script {json.dumps(command)}',
                    "-e",
                    'tell application "Terminal" to activate',
                ]
            )
            return True

        if sys.platform.startswith("win"):
            cmd_chain = build_windows_dedicated_terminal_command(
                executable=sys.executable,
                argv_tail=sys.argv[1:],
                attached_env_name=DEDICATED_TERMINAL_ATTACHED_ENV,
            )
            command_with_title = f"title PRISM Studio Backend && {cmd_chain}"
            child_env = os.environ.copy()
            child_env[DEDICATED_TERMINAL_ATTACHED_ENV] = "1"
            subprocess.Popen(  # noqa: S603
                [
                    "cmd.exe",
                    "/k",
                    command_with_title,
                ],
                env=child_env,
                creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
            )
            return True

        command = _build_dedicated_terminal_command()
        terminal_candidates = [
            (
                "x-terminal-emulator",
                ["x-terminal-emulator", "-e", "bash", "-lc", command],
            ),
            ("gnome-terminal", ["gnome-terminal", "--", "bash", "-lc", command]),
            ("konsole", ["konsole", "-e", "bash", "-lc", command]),
            (
                "xfce4-terminal",
                ["xfce4-terminal", "-e", f"bash -lc {shlex.quote(command)}"],
            ),
            ("xterm", ["xterm", "-e", command]),
        ]
        for binary, launch_cmd in terminal_candidates:
            if shutil.which(binary):
                subprocess.Popen(launch_cmd)  # noqa: S603
                return True
    except Exception as exc:
        print(f"[WARN]  Could not launch dedicated terminal window: {exc}")

    return False


def _should_relaunch_in_dedicated_terminal(args: Any) -> bool:
    return should_relaunch_in_dedicated_terminal(
        frozen=bool(getattr(sys, "frozen", False)),
        platform=sys.platform,
        no_dedicated_terminal=bool(getattr(args, "no_dedicated_terminal", False)),
        env=os.environ,
        show_dedicated_terminal=bool(
            getattr(_app_settings, "show_dedicated_terminal", True)
        ),
        attached_env_name=DEDICATED_TERMINAL_ATTACHED_ENV,
        disabled_env_name=DEDICATED_TERMINAL_DISABLED_ENV,
        force_env_name=DEDICATED_TERMINAL_FORCE_ENV,
    )


def get_prism_studio_version() -> str:
    """Return cached PRISM Studio version (the shipped package version)."""
    now = time.time()
    cached_value = _github_tag_cache.get("value")
    expires_at = _github_tag_cache.get("expires_at", 0.0)
    if isinstance(cached_value, str) and now < float(expires_at):
        return cached_value

    try:
        from src import __version__ as prism_version

        if isinstance(prism_version, str) and prism_version.strip():
            _github_tag_cache["value"] = prism_version.strip()
            _github_tag_cache["expires_at"] = now + GITHUB_TAG_CACHE_TTL_SECONDS
            return prism_version.strip()
    except Exception as error:
        print(f"[WARN]  Local package version lookup failed: {error}")

    _github_tag_cache["expires_at"] = now + GITHUB_TAG_CACHE_TTL_SECONDS
    fallback = _github_tag_cache.get("value")
    return fallback if isinstance(fallback, str) else "unknown"


def _fetch_latest_github_release() -> tuple[Optional[str], Optional[str]]:
    """Return latest GitHub release tag and URL for prism-studio, or (None, None).

    Uses `requests` (not `http.client.HTTPSConnection`) so TLS verification
    goes through `requests`/certifi's bundled CA file rather than the stdlib
    `ssl` module's default verify paths. In a PyInstaller-frozen macOS app
    those default paths are baked in from the build machine and don't exist
    on the end user's Mac, so `http.client` HTTPS requests silently fail
    verification there while everything else in this codebase (which already
    goes through `requests`) works fine.
    """
    try:
        response = requests.get(
            "https://api.github.com/repos/MRI-Lab-Graz/prism-studio/releases/latest",
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "prism-studio-update-check",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            timeout=3,
        )
        if response.status_code != 200:
            return None, None

        data = response.json()
        tag_name = data.get("tag_name")
        release_url = data.get("html_url")

        tag_value = tag_name.strip() if isinstance(tag_name, str) else None
        url_value = release_url.strip() if isinstance(release_url, str) else None

        if tag_value:
            return tag_value, url_value
        return None, url_value
    except Exception as error:
        print(f"[WARN]  Latest release check failed: {error}")
        return None, None


def get_latest_prism_studio_version() -> tuple[str, str]:
    """Return cached latest public release tag and URL from GitHub."""
    now = time.time()
    cached_value = _latest_release_cache.get("value")
    cached_url = _latest_release_cache.get("url")
    expires_at = _latest_release_cache.get("expires_at", 0.0)
    if (
        isinstance(cached_value, str)
        and isinstance(cached_url, str)
        and now < float(expires_at)
    ):
        return cached_value, cached_url

    latest_tag, latest_url = _fetch_latest_github_release()
    if latest_tag:
        _latest_release_cache["value"] = latest_tag
    if latest_url:
        _latest_release_cache["url"] = latest_url

    _latest_release_cache["expires_at"] = now + GITHUB_LATEST_RELEASE_CACHE_TTL_SECONDS
    value = _latest_release_cache.get("value")
    url = _latest_release_cache.get("url")
    return (
        value if isinstance(value, str) else "unknown",
        (
            url
            if isinstance(url, str)
            else "https://github.com/MRI-Lab-Graz/prism-studio/releases/latest"
        ),
    )


def _project_has_subjects(project_path: str | None) -> bool:
    """Cheap, early-exit check for at least one sub-* directory.

    Only lists the project root (no recursion into subject/session
    contents), so this stays fast even on projects with many subjects -
    unlike a full project summary scan.
    """
    if not project_path:
        return False
    try:
        with os.scandir(project_path) as entries:
            for entry in entries:
                if entry.name.startswith("sub-") and entry.is_dir():
                    return True
    except OSError:
        return False
    return False


@app.context_processor
def inject_utilities():
    """Inject utility functions into all templates"""
    from flask import session
    from src.project_manager import ProjectManager

    current_version = get_prism_studio_version()
    latest_version, latest_release_url = get_latest_prism_studio_version()
    project_path = session.get("current_project_path")
    # This context processor runs on every template render across the whole
    # app (every navbar page, not just the Projects page), so it must use the
    # fast path: the full scan does a `git annex find` per nested subdataset
    # and can take 5-10+ seconds on a project with 100+ subjects/subdatasets.
    current_project_datalad = ProjectManager().get_datalad_status(
        project_path, fast=True
    )

    return {
        "get_filename_from_path": get_filename_from_path,
        "shorten_path": shorten_path,
        "get_error_description": get_error_description,
        "get_error_documentation_url": get_error_documentation_url,
        "endpoint_exists": endpoint_exists,
        "current_project": {
            "path": project_path,
            "name": session.get("current_project_name"),
            "icon": session.get("current_project_icon"),
            "datalad": current_project_datalad,
            "has_data": _project_has_subjects(project_path),
        },
        "rawdata_lock": rawdata_lock_context(project_path, request.endpoint),
        "prism_studio_version": current_version,
        "latest_prism_studio_version": latest_version,
        "latest_prism_studio_release_url": latest_release_url,
        "prism_studio_update_available": is_newer_release_available(
            current_version,
            latest_version,
        ),
        "prism_api_origin": request.host_url.rstrip("/"),
        "wcag_enhanced_view": load_app_settings(app_root=str(BASE_DIR)).wcag_enhanced_view,
        "prism_static_asset_token": app.config.get("PRISM_STARTUP_ID", "dev"),
    }


@app.after_request
def disable_static_js_css_cache(response):
    """Prevent stale JS/CSS bundles after updates in desktop/browser sessions.

    Third-party vendor libraries under /static/vendor/ are version-pinned and
    never change in place, so they're exempt and get long-lived caching
    instead - otherwise every page load re-fetches them from disk with no
    browser cache, which is exactly what CDN-hosted copies never suffered.
    """
    request_path = str(request.path or "").lower()
    if request_path.startswith("/static/vendor/"):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response
    if request_path.startswith("/static/") and (
        request_path.endswith(".js")
        or request_path.endswith(".mjs")
        or request_path.endswith(".css")
    ):
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


_LOOPBACK_ONLY_PATHS = {
    "/api/fs/browse",
}


def _is_loopback_remote_addr(remote_addr: Optional[str]) -> bool:
    if not remote_addr:
        return False
    try:
        return ipaddress.ip_address(remote_addr).is_loopback
    except ValueError:
        return False


from src.web.project_ready_guard import install_project_ready_guard
from src.web.request_guard import (
    install_cross_site_guard,
    install_public_token_guard,
    install_security_headers,
)

install_security_headers(app)
install_public_token_guard(app)
install_cross_site_guard(app)


@app.before_request
def guard_against_remote_requests():
    """Reject DNS-rebinding requests and keep filesystem browsing local-only.

    A malicious external webpage cannot spoof the Host header a real browser
    tab sends, so validating it against the actual bind address defeats DNS
    rebinding against the default 127.0.0.1 deployment. Filesystem-listing
    endpoints expose the host machine's directory tree to any client that can
    reach them, so they stay loopback-only even when ``--public`` is used to
    share the UI on a LAN.
    """
    if request.path in _LOOPBACK_ONLY_PATHS and not _is_loopback_remote_addr(
        request.remote_addr
    ):
        return jsonify({"error": "Forbidden"}), 403

    if app.config.get("PRISM_PUBLIC"):
        return None

    bind_port = app.config.get("PRISM_BIND_PORT")
    if bind_port is None:
        return None

    host_header = (request.host or "").split(",")[0].strip().lower()
    allowed_hosts = {f"127.0.0.1:{bind_port}", f"localhost:{bind_port}"}
    if bind_port == 80:
        allowed_hosts |= {"127.0.0.1", "localhost"}
    if host_header not in allowed_hosts:
        return jsonify({"error": "Forbidden"}), 403
    return None


@app.before_request
def ensure_project_selected_first():
    """Force users to pick a project first in Prism Studio.

    This keeps all features consistently anchored to the active project path
    (stored in session as current_project_path/current_project_name).
    """
    emit_backend_request_action(request, app_root=str(BASE_DIR))

    # If this is a new browser session, clear any prior project selection
    if session.get("_prism_startup_id") != app.config.get("PRISM_STARTUP_ID"):
        session["_prism_startup_id"] = app.config.get("PRISM_STARTUP_ID")
        session.pop("current_project_path", None)
        session.pop("current_project_name", None)
        session.pop("current_project_icon", None)

    if session.get("current_project_path"):
        return None

    path = request.path or "/"

    # Always allow static assets and the project manager itself.
    if path.startswith("/static/"):
        return None
    if path == "/favicon.ico":
        return None
    if path in ("/shutdown", "/health"):
        return None
    if path == "/projects" or path.startswith("/api/projects/"):
        return None
    if path == "/settings":
        return None
    if path == "/projects/datalad":  # "Open from server..." needs no project
        return None
    if path == "/assets/prism-logo" or path == "/assets/prism-logo.png":
        return None

    # Allow utility endpoints needed before a project is selected (used on /projects).
    if path == "/api/config":  # static constants the create flow needs (BIDSVersion, field lists)
        return None
    if path.startswith("/api/settings/"):
        return None

    # Allow documentation/specs and embedded editor/API tools without a project.
    if path == "/specifications" or path.startswith("/specifications/"):
        return None
    if path.startswith("/api/v1/"):
        return None
    if path == "/editor" or path.startswith("/editor/"):
        return None
    if path.startswith("/api/template-editor/"):
        return None
    if path.startswith("/api/spec/"):  # the routes answer "Open a project first" themselves (JSON, for the page)
        return None

    # Allow tool landing pages (GET) even without a project
    # This avoids the "clicking link does nothing" behavior (silent redirects)
    # The tools themselves handle the absence of a project UI-wise.
    if request.method == "GET" and path in (
        "/",
        "/converter",
        "/validate",
        "/recipes",
        "/survey-generator",
        "/survey-customizer",
        "/template-editor",
    ):
        return None

    # Allow API endpoints needed by tools that work without a project
    if path in (
        "/api/list-library-files",
        "/api/runtime-capabilities",
        "/api/survey-customizer/load",
        "/api/survey-customizer/export",
        "/api/survey-customizer/formats",
        "/api/generate-lss",
        "/api/generate-boilerplate",
        "/api/template-editor/export-questionnaire",
        "/api/fs/browse",
    ):
        return None

    # Allow validation API and results even without a project
    # This enables one-off validation of uploaded ZIPs or folders.
    if (
        path == "/upload"
        or path == "/validate_folder"
        or path.startswith("/api/progress/")
        or path.startswith("/results/")
        or path.startswith("/download_report/")
        or path.startswith("/cleanup/")
        or path == "/api/validate"
        or path == "/api/validation/default-library-path"  # the validate page asks on load, project or not
    ):
        return None

    # For pages, redirect to the project selector.
    if request.method == "GET" and not path.startswith("/api/"):
        return redirect(url_for("projects.projects_page"))

    # For API calls and non-GET requests, return a structured error (a page calling an API with
    # response.json() cannot read the HTML of a redirect).
    return jsonify({"success": False, "error": "No current project selected"}), 400


# After ensure_project_selected_first: a stale session project is cleared first.
install_project_ready_guard(app)
install_rawdata_guard(app)


@app.route("/")
def index():
    """Home page with tool selection"""
    # With the global guard, we only get here if a project is already selected.
    return render_template("home.html")


@app.route("/favicon.ico")
def favicon_ico():
    """Serve favicon directly with caching"""
    from flask import send_from_directory

    return send_from_directory(
        app.static_folder,
        "prism2026.ico",
        mimetype="image/png",
        max_age=86400,  # Cache for 24 hours
    )


@app.route("/assets/prism-logo")
def prism_logo():
    """Serve PRISM logo from docs/img (transparent PNG)"""
    from flask import send_file, Response

    candidates = [
        safe_path_join(BASE_DIR.parent, "docs", "img", "prism_logo.png"),
        safe_path_join(BASE_DIR, "static", "img", "prism_logo.png"),
        safe_path_join(BASE_DIR.parent, "docs", "img", "prism_logo.jpg"),
        safe_path_join(BASE_DIR, "static", "img", "prism_logo.jpg"),
    ]

    for path in candidates:
        file_path = Path(path)
        if file_path.exists():
            mimetype = "image/png" if str(path).endswith(".png") else "image/jpeg"
            # No positive max-age: SEND_FILE_MAX_AGE_DEFAULT=0 above is a
            # deliberate site-wide no-cache policy so asset updates (like the
            # logo crop) show up immediately instead of surviving app rebuilds
            # via a stale disk cache in the Windows app-mode browser profile
            # (see _launch_app_mode_window's persistent --user-data-dir).
            return send_file(
                str(file_path),
                mimetype=mimetype,
                max_age=0,
            )

    fallback_svg = """<?xml version=\"1.0\" encoding=\"UTF-8\"?>
<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"560\" height=\"160\" viewBox=\"0 0 560 160\">
  <rect width=\"100%\" height=\"100%\" fill=\"#f8f9fa\"/>
  <rect x=\"12\" y=\"12\" width=\"536\" height=\"136\" rx=\"12\" fill=\"#ffffff\" stroke=\"#dee2e6\"/>
  <text x=\"280\" y=\"95\" text-anchor=\"middle\" font-family=\"Arial, sans-serif\" font-size=\"48\" fill=\"#0d6efd\" font-weight=\"700\">PRISM</text>
  <text x=\"280\" y=\"125\" text-anchor=\"middle\" font-family=\"Arial, sans-serif\" font-size=\"16\" fill=\"#6c757d\">Studio</text>
</svg>"""
    return Response(
        fallback_svg,
        mimetype="image/svg+xml",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.route("/specifications", defaults={"slug": "overview"})
@app.route("/specifications/<slug>")
def specifications(slug):
    """The PRISM specifications, rendered offline from the shipped docs/"""
    from src.web.spec_docs import SPEC_GROUPS, SPEC_PAGES, render_spec_page

    if slug == "contribute":  # the one page that is not a document: local metrics and sharing them
        return render_template("specifications_contribute.html", pages=SPEC_PAGES, groups=SPEC_GROUPS, slug=slug)
    if slug not in SPEC_PAGES:
        abort(404)
    return render_template(
        "specifications.html",
        pages=SPEC_PAGES,
        groups=SPEC_GROUPS,
        slug=slug,
        body=render_spec_page(slug),
    )


@app.route("/health", methods=["GET"])
def health_check():
    """Health check endpoint - returns 200 if server is running."""
    from src import __version__

    return jsonify({"status": "ok", "running": True, "version": __version__, "location": str(_install_dir())}), 200


@app.route("/shutdown", methods=["POST"])
def shutdown():
    """Shutdown the server and exit the entire application process."""

    def terminate_app():
        """Terminate the Flask server and exit the process."""
        # Brief delay to allow response to be sent
        time.sleep(0.3)

        try:
            _safe_print("🛑 Shutdown request received, terminating application...")

            # Try Werkzeug shutdown first (works in Flask dev server)
            func = request.environ.get("werkzeug.server.shutdown")
            if callable(func):
                try:
                    print("  → Stopping Werkzeug server...")
                    func()
                    time.sleep(0.2)
                except Exception as e:
                    print(f"  [INFO]  Werkzeug shutdown: {e}")
        except Exception as e:
            print(f"  [INFO]  Could not access werkzeug shutdown: {e}")
        finally:
            # Force exit the entire process
            # This ensures the exe/process completely terminates, not just the server
            cleanup_and_exit(0)

    # Start termination in a background thread so we can send the response first
    term_thread = threading.Thread(target=terminate_app, daemon=False)
    term_thread.start()

    return jsonify({"success": True, "message": "Application is shutting down..."})


# Note: Validation, Conversion, Library, and Tools routes are now handled by blueprints.
# See src/web/blueprints/ for details.


def is_port_in_use(host, port):
    """Check if a port is already in use."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        # Windows retries a refused loopback connect for ~1-2 s unless cut off;
        # a live local listener accepts in well under a millisecond.
        s.settimeout(0.25)
        try:
            return s.connect_ex((host, port)) == 0
        except Exception:
            return False


def try_kill_existing_process(port):
    """Try to kill any existing process using the specified port."""
    try:
        if sys.platform == "win32":
            # Windows: use taskkill with netstat to find PID
            import subprocess

            result = subprocess.run(
                ["netstat", "-ano"],
                capture_output=True,
                text=True,
                check=False,
            )
            for line in result.stdout.split("\n"):
                if f":{port}" in line and "LISTENING" in line:
                    parts = line.split()
                    if parts:
                        pid = parts[-1]
                        try:
                            subprocess.run(
                                ["taskkill", "/PID", pid, "/F"],
                                capture_output=True,
                                check=False,
                            )
                            print(f"[INFO]  Stopped process {pid} on port {port}")
                            time.sleep(0.5)
                            return True
                        except Exception as e:
                            print(f"[WARN]  Could not kill process {pid}: {e}")
        else:
            # Unix: use lsof to find and kill process
            import subprocess

            # LISTEN only: plain `lsof -i :port` also lists the browser connected to the port.
            try:
                result = subprocess.run(
                    ["lsof", "-t", f"-iTCP:{port}", "-sTCP:LISTEN"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
            except FileNotFoundError:
                print(
                    "[INFO]  `lsof` is not installed, so the old process cannot be found. "
                    "Stop it with: pkill -f prism-studio.py"
                )
                return False
            for pid in result.stdout.split():
                try:
                    subprocess.run(
                        ["kill", "-9", pid],
                        capture_output=True,
                        check=False,
                    )
                    print(f"[INFO]  Stopped process {pid} on port {port}")
                    time.sleep(0.5)
                    return True
                except Exception as e:
                    print(f"[WARN]  Could not kill process {pid}: {e}")
    except Exception as e:
        print(f"[INFO]  Could not attempt to kill existing process: {e}")
    return False


def request_existing_instance_shutdown(host: str, port: int) -> bool:
    """Ask an existing PRISM Studio instance to stop itself cleanly."""
    try:
        # Convert wildcard bind addresses to loopback for local shutdown requests.
        shutdown_host = (
            "127.0.0.1" if ipaddress.ip_address(host).is_unspecified else host
        )
    except ValueError:
        shutdown_host = host

    shutdown_url = f"{'http'}://{shutdown_host}:{port}/shutdown"
    conn = None

    try:
        conn = http.client.HTTPConnection(shutdown_host, port, timeout=2.5)
        conn.request(
            "POST",
            "/shutdown",
            body=b"{}",
            headers={"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        response.read()

        if 200 <= response.status < 300:
            print(f"[INFO]  Requested graceful shutdown at {shutdown_url}")
            return True

        print(
            f"[INFO]  Graceful shutdown endpoint returned {response.status}"
            f" {response.reason}"
        )
        return False
    except (OSError, http.client.HTTPException) as err:
        print(f"[INFO]  Graceful shutdown request failed: {err}")
        return False
    except Exception as err:
        print(f"[INFO]  Could not request graceful shutdown: {err}")
        return False
    finally:
        if conn is not None:
            conn.close()


def _probe_health(host: str, port: int) -> Optional[dict]:
    """The /health answer of a PRISM Studio instance on this port, else None."""
    try:
        probe_host = "127.0.0.1" if ipaddress.ip_address(host).is_unspecified else host
    except ValueError:
        probe_host = host

    if not is_port_in_use(probe_host, port):
        return None

    conn = None
    try:
        conn = http.client.HTTPConnection(probe_host, port, timeout=1.2)
        conn.request("GET", "/health")
        response = conn.getresponse()
        payload_raw = response.read()
        if response.status != 200:
            return None
        try:
            payload = json.loads(payload_raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None
        if isinstance(payload, dict) and payload.get("status") == "ok" and payload.get("running") is True:
            return payload
        return None
    except (OSError, http.client.HTTPException):
        return None
    finally:
        if conn is not None:
            conn.close()


def is_prism_studio_instance(host: str, port: int) -> bool:
    """Check whether the service on a port looks like PRISM Studio."""
    return _probe_health(host, port) is not None


def is_current_instance(host: str, port: int) -> bool:
    """A running PRISM Studio of this very version (an older one, or one that does not
    say its version, is not: it must be replaced, not reused)."""
    from src import __version__

    health = _probe_health(host, port)
    return health is not None and health.get("version") == __version__


def find_next_available_port(host: str, start_port: int, max_attempts: int = 20) -> int:
    """Return the next available port, or -1 when no candidate is free."""
    for candidate_port in range(start_port, start_port + max_attempts):
        if not is_port_in_use(host, candidate_port):
            return candidate_port
    return -1


def was_port_explicitly_requested(argv: list[str]) -> bool:
    """Detect whether --port was passed by the caller."""
    return any(arg == "--port" or arg.startswith("--port=") for arg in argv)


def wait_for_port_release(host: str, port: int, timeout_seconds: float = 8.0) -> bool:
    """Wait until the target port is no longer in use."""
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        if not is_port_in_use(host, port):
            return True
        time.sleep(0.25)
    return not is_port_in_use(host, port)


def ensure_clean_start(host: str, port: int, force: bool = False) -> None:
    """Ensure no previous process occupies the target port before startup."""
    if not is_port_in_use(host, port):
        return

    print(f"[WARN]  Port {port} is already in use")
    if is_prism_studio_instance(host, port):
        print("[INFO]  Attempting graceful shutdown of existing instance...")
        graceful_stop_requested = request_existing_instance_shutdown(host, port)
        if graceful_stop_requested and wait_for_port_release(host, port):
            print(f"[INFO]  Previous instance stopped gracefully, reusing port {port}")
            return
    else:
        print(
            "[INFO]  Existing service on this port is not a PRISM Studio instance; "
            "skipping graceful shutdown request."
        )

    # Our own stuck/old instance is safe to kill; only a stranger needs --force.
    if not force and not is_prism_studio_instance(host, port):
        print(
            f"[ERROR] Port {port} is occupied by another process."
            f"\n        Re-run with --force-clean-start to force termination,"
            f"\n        or use --port to specify a different port."
        )
        sys.exit(1)

    if not is_prism_studio_instance(host, port):
        print(
            f"[WARN]  --force-clean-start will kill whatever process is bound to "
            f"port {port}, which is not identifiable as PRISM Studio. If this is "
            f"an unrelated process, use --port to pick a different one instead."
        )

    print("[INFO]  Graceful shutdown unavailable; forcing clean start...")
    if not try_kill_existing_process(port):
        print(
            f"[ERROR] Could not stop existing process on port {port}."
            f"\n        Please close the existing PRISM Studio instance or use --port to specify a different port."
        )
        sys.exit(1)

    if not wait_for_port_release(host, port):
        print(
            f"[ERROR] Port {port} is still busy after stop attempt."
            f"\n        Please wait a few seconds and try again, or use --port to specify a different port."
        )
        sys.exit(1)

    print(f"[INFO]  Previous process stopped, reusing port {port}")


def _find_chromium_browser() -> Optional[str]:
    """Locate a Chromium-based browser executable for app-mode windows.

    On Windows and Linux, pywebview's native backends (pythonnet/.NET on
    Windows, GTK/WebKit on Linux) do not survive PyInstaller freezing
    reliably. Instead we open the local server in a Chromium browser's "app
    mode" (``--app=URL``): a borderless, tab-less window that looks like a
    native app. On Windows, Edge ships with every supported version and uses
    the same WebView2 engine; on Linux we look for Chrome/Chromium/Edge/Brave.
    Chrome/Chromium are accepted as fallbacks everywhere.

    Returns the executable path, or None if no suitable browser was found.
    """
    if sys.platform.startswith("win"):
        pf = os.environ.get("PROGRAMFILES", r"C:\Program Files")
        pf_x86 = os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")
        candidates = [
            os.path.join(pf_x86, "Microsoft", "Edge", "Application", "msedge.exe"),
            os.path.join(pf, "Microsoft", "Edge", "Application", "msedge.exe"),
            os.path.join(pf, "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(pf_x86, "Google", "Chrome", "Application", "chrome.exe"),
        ]
        for path in candidates:
            if path and os.path.isfile(path):
                return path
        path_names = ("msedge", "chrome", "chromium")
    else:
        # Linux (and any other non-macOS platform).
        path_names = (
            "google-chrome-stable",
            "google-chrome",
            "chromium-browser",
            "chromium",
            "microsoft-edge-stable",
            "microsoft-edge",
            "brave-browser",
        )

    for name in path_names:
        found = shutil.which(name)
        if found:
            return found
    return None


def _resolve_named_browser(name: str) -> Optional[str]:
    """Resolve a --browser-app name to a launch target actually installed here.

    Returns an app-bundle name on macOS (for `open -a`), an executable path on
    Windows/Linux, or None if that browser isn't installed on this machine.
    """
    spec = _NAMED_BROWSERS.get(name.lower())
    if not spec:
        return None
    if sys.platform == "darwin":
        app_name = spec.get("mac_app")
        if not app_name:
            return None
        for base in (Path("/Applications"), Path.home() / "Applications"):
            if (base / f"{app_name}.app").exists():
                return app_name
        return None
    if sys.platform.startswith("win"):
        roots = [
            os.environ.get("PROGRAMFILES", r"C:\Program Files"),
            os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
            os.environ.get("LOCALAPPDATA", ""),
        ]
        for rel in spec.get("win_paths", []):
            for root in roots:
                if root and os.path.isfile(os.path.join(root, rel)):
                    return os.path.join(root, rel)
        return None
    for cmd in spec.get("linux_names", []):
        found = shutil.which(cmd)
        if found:
            return found
    return None


def _list_installed_browser_names() -> list:
    """Names from _NAMED_BROWSERS that --browser-app can actually find here."""
    return sorted(name for name in _NAMED_BROWSERS if _resolve_named_browser(name))


def _open_url_with_browser_app(name: str, target: str, url: str) -> bool:
    """Open url in the resolved browser app/executable. Returns success."""
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-a", target, url])
        else:
            subprocess.Popen([target, url])
        return True
    except Exception as e:
        print(f"[WARN]  Could not open {name}: {e}")
        return False


def _browser_app_listing() -> str:
    """What `--browser-app` (no name) prints: the browsers it can open here."""
    installed = _list_installed_browser_names()
    if not installed:
        return "No supported browser found on this machine (supported: " + ", ".join(sorted(_NAMED_BROWSERS)) + ")"
    return f"Browsers on this machine: {', '.join(installed)}\nOpen Studio in one with: prism-studio.py --browser-app NAME"


def _require_named_browser(name: str) -> str:
    """Resolve --browser-app NAME or exit(1) listing what's installed here."""
    resolved = _resolve_named_browser(name)
    if resolved:
        return resolved
    installed = _list_installed_browser_names()
    available = ", ".join(installed) if installed else "none detected"
    print(f"[ERROR] Browser '{name}' not found. On this machine available: {available}")
    sys.exit(1)


def _launch_app_mode_window(url: str) -> Optional[subprocess.Popen]:
    """Open ``url`` in a Chromium app-mode window (Windows/Linux).

    A dedicated ``--user-data-dir`` profile is used so the window opens as its
    own standalone process (rather than attaching a tab to an already-running
    browser instance, which would make the returned handle exit immediately)
    and so PRISM Studio never touches the user's real browsing profile. The
    caller can ``wait()`` on the returned process to block until the window is
    closed.

    Returns the running process, or None if no browser could be launched.
    """
    browser = _find_chromium_browser()
    if not browser:
        return None

    profile_dir = Path.home() / ".prism_studio" / "app_window_profile"
    try:
        profile_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        # A non-writable home is unusual, but fall back to a temp profile
        # rather than failing the launch outright.
        import tempfile

        profile_dir = Path(tempfile.gettempdir()) / "prism_studio_app_window_profile"
        profile_dir.mkdir(parents=True, exist_ok=True)

    try:
        proc = subprocess.Popen(
            [
                browser,
                f"--app={url}",
                f"--user-data-dir={profile_dir}",
                "--no-first-run",
                "--no-default-browser-check",
                "--window-size=1280,860",
            ]
        )
        print(f"✅ Opened PRISM Studio in an app window via {Path(browser).name}")
        return proc
    except Exception as e:
        print(f"[WARN]  Could not launch app-mode browser window: {e}")
        return None


def _install_exit_handlers() -> None:
    """Only when run as the program: in an importer, or an in-process caller of
    main(), this forces exit code 0 (it hid every failing test)."""
    atexit.register(lambda: cleanup_and_exit(0))
    sys.excepthook = _handle_uncaught_exception


def main():
    """Run the web application"""
    from src.save_gate import ensure_prism_tools_env
    from src.share_publish import apply_env_identity

    def configure_debug_logging() -> None:
        logging.basicConfig(
            level=logging.DEBUG,
            format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            force=True,
        )
        logging.getLogger("werkzeug").setLevel(logging.DEBUG)
        logging.getLogger("waitress").setLevel(logging.DEBUG)
        logging.getLogger("src").setLevel(logging.DEBUG)
        app.logger.setLevel(logging.DEBUG)
        app.config["PROPAGATE_EXCEPTIONS"] = True

    parser = _build_parser()
    args = parser.parse_args()

    if args.last_project and not args.recent_project:
        from src.recent_projects import last_recent_name
        from src.web.blueprints.projects_helpers import _load_recent_projects

        args.recent_project = last_recent_name(_load_recent_projects()) or None

    if args.recent_project == "" or args.browser_app == "":  # the flag without a name: list, then exit
        if args.recent_project == "":
            from src.recent_projects import recent_project_listing
            from src.web.blueprints.projects_helpers import _load_recent_projects

            print(recent_project_listing(_load_recent_projects()))
        if args.browser_app == "":
            print(_browser_app_listing())
        sys.exit(0)

    apply_env_identity()  # attribute all PRISM edits before any git/datalad call
    ensure_prism_tools_env()  # the save-gate hook needs the tool for PRISM's own saves

    resolved_browser_app = (
        _require_named_browser(args.browser_app) if args.browser_app else None
    )

    host = "0.0.0.0" if args.public else args.host  # nosec B104

    # A second launch (e.g. double-clicking the desktop shortcut again) reuses
    # the running instance instead of piling up servers and terminal windows.
    if not args.force_clean_start and is_current_instance(host, args.port):
        url = f"http://127.0.0.1:{args.port}" if args.public else f"http://{host}:{args.port}"
        print(f"[INFO]  PRISM Studio is already running at {url}")
        if not args.no_browser:
            if resolved_browser_app:
                _open_url_with_browser_app(args.browser_app, resolved_browser_app, url)
            else:
                webbrowser.open(url)
        return

    if _should_relaunch_in_dedicated_terminal(args):
        if _launch_dedicated_terminal_for_frozen_app():
            print("[INFO]  Relaunching PRISM Studio in dedicated terminal window...")
            return
        print("[WARN]  Dedicated terminal launch failed; continuing in current process")

    # Use the specified port and optionally enforce a force-clean startup.
    port = args.port
    explicit_port = was_port_explicitly_requested(sys.argv[1:])

    if (
        not args.force_clean_start
        and not explicit_port
        and is_port_in_use(host, port)
        and not is_prism_studio_instance(host, port)
    ):
        fallback_port = find_next_available_port(host, port + 1)
        if fallback_port != -1:
            print(f"[WARN]  Default port {port} is occupied by a non-PRISM process.")
            print(f"[INFO]  Automatically using next available port {fallback_port}.")
            print("[INFO]  Use --port to choose a specific port.")
            port = fallback_port

    ensure_clean_start(host, port, force=args.force_clean_start)

    app.config["PRISM_PUBLIC"] = bool(args.public)
    app.config["PRISM_BIND_PORT"] = port

    # Use the literal bind address rather than "localhost" - Safari resolves
    # "localhost" and tries IPv6 (::1) first, which times out (multi-second
    # delay) since the server only binds IPv4, before falling back to IPv4.
    display_host = host
    scheme = "http"
    url = f"{scheme}://{display_host}:{port}"
    if args.public:
        # No login exists: share this token-bearing URL only with people you trust.
        token = secrets.token_urlsafe(24)
        app.config["PRISM_ACCESS_TOKEN"] = token
        url += f"/?token={token}"

    if args.recent_project:
        # The page that opens the project is the start URL; the name is used once (see projects.open_recent_from_launch)
        app.config["PRISM_OPEN_RECENT"] = args.recent_project
        from src.recent_projects import recent_project_notice
        from src.web.blueprints.projects_helpers import _load_recent_projects

        print(f"[INFO]  {recent_project_notice(_load_recent_projects(), args.recent_project)}")
        url = f"{scheme}://{display_host}:{port}/api/projects/open-recent"
        if args.public:
            url += f"?token={token}"

    from src.prism_marker import mark_recent_projects

    # In the background: a recent project on a slow network drive must not hold up the start.
    threading.Thread(target=mark_recent_projects, daemon=True).start()

    startup_log_file = Path.home() / "prism_studio.log" if getattr(sys, "frozen", False) else None
    _print_startup_welcome(url, public=bool(args.public), log_file=startup_log_file)

    # Decide how the UI should be presented: a native app window, the default
    # browser, or neither. Packaged/frozen builds default to a native window
    # (pywebview) for an app-like feel; source/dev runs keep opening the
    # browser by default so hot-reload-style dev workflows are unaffected.
    if args.no_browser:
        launch_mode = "none"
    elif args.window:
        launch_mode = "window"
    elif args.browser or resolved_browser_app:
        launch_mode = "browser"
    else:
        launch_mode = "window" if getattr(sys, "frozen", False) else "browser"

    # On Windows compiled version, show a startup notification
    if (
        getattr(sys, "frozen", False)
        and sys.platform.startswith("win")
        and launch_mode != "none"
    ):
        threading.Thread(target=lambda: _show_startup_dialog(url), daemon=True).start()

    def open_browser():
        import time
        import subprocess

        time.sleep(1.5)  # Wait for server to start (increased for compiled version)
        if resolved_browser_app:
            if _open_url_with_browser_app(args.browser_app, resolved_browser_app, url):
                print(f"✅ Opened in {args.browser_app}")
                return
            print("[INFO]  Falling back to default browser")
        try:
            # Try standard webbrowser module first
            if webbrowser.open(url):
                print("✅ Browser opened automatically")
            else:
                # If webbrowser.open() returns False, try platform-specific fallback
                raise Exception("webbrowser.open() returned False")
        except Exception as e:
            print(f"[INFO]  Standard browser open failed: {e}")

            # Platform-specific fallback
            try:
                if sys.platform.startswith("win"):
                    # Windows fallback: use start command
                    subprocess.Popen(["cmd", "/c", "start", "", url])
                    print("✅ Browser opened via Windows fallback")
                elif sys.platform == "darwin":
                    # macOS fallback
                    subprocess.Popen(["open", url])
                    print("✅ Browser opened via macOS fallback")
                else:
                    # Linux fallback
                    subprocess.Popen(["xdg-open", url])
                    print("✅ Browser opened via Linux fallback")
            except Exception as fallback_err:
                print(
                    f"[WARN]  Could not open browser automatically: {fallback_err}"
                )
                print(f"   Please visit {url} manually")

    def run_server():
        if args.debug:
            configure_debug_logging()
            print("[DEBUG] Debug mode enabled (verbose logging, Flask debugger active)")
            # threaded=True: Flask's dev server otherwise handles one request
            # at a time, so a long-running mutation (e.g. DataLad nested
            # subdataset registration, which can run for tens of seconds per
            # call) blocks every other request -- including the frontend's
            # own status poll for that same operation, which needs to run
            # concurrently to show live progress instead of appearing frozen.
            app.run(
                host=host,
                port=port,
                debug=args.debug,
                use_reloader=False,
                use_evalex=False,
                threaded=True,
            )
        else:
            try:
                from waitress import serve

                print(f"Running with Waitress server on {host}:{port}")
                # Use 8 threads so that a blocking OS file-picker dialog on one
                # thread does not starve the rest of the UI.
                serve(app, host=host, port=port, threads=8)
            except ImportError:
                print(
                    "[WARN]  Waitress not installed, falling back to Flask development server"
                )
                # threaded=True: see the debug-mode app.run() call above --
                # same reasoning applies to this fallback path.
                app.run(host=host, port=port, debug=False, threaded=True)

    if launch_mode == "window":
        # In window mode the server runs on a background daemon thread so the
        # main thread is free to own the native window's event loop (required
        # by Cocoa/pywebview on macOS) or to wait on the app-window process
        # (Windows). When the window closes, main() returns and the daemon
        # server thread is torn down with the interpreter.
        server_thread = threading.Thread(target=run_server, daemon=True)
        server_thread.start()

        # Wait for the server to actually be listening before opening the
        # window, otherwise the window would briefly show a connection error.
        # 45s (not ~10s) because the *first* launch of a freshly installed
        # Windows exe is far slower than later ones: Defender real-time
        # scanning + SmartScreen reputation check on a brand-new binary, plus
        # cold DLL/file-cache reads, can eat the interpreter startup time
        # before Waitress ever binds. A too-short cap here silently opened
        # the window anyway, showing ERR_CONNECTION_REFUSED on first run
        # while later runs (Defender verdict cached, warm disk cache) came
        # up in time.
        for _ in range(450):  # up to ~45s
            if is_port_in_use(host, port):
                break
            time.sleep(0.1)
        else:
            print(
                f"[WARN]  Server did not start listening on {host}:{port} within 45s; "
                "opening window anyway, it may show a connection error."
            )

        if sys.platform == "darwin":
            # macOS: pywebview's Cocoa/WebKit backend (pyobjc) freezes cleanly
            # and needs no external browser, so it gives the best native window.
            try:
                import webview

                webview.create_window(
                    "PRISM Studio",
                    url,
                    width=1280,
                    height=860,
                    min_size=(960, 640),
                )
                webview.start()
            except Exception as e:
                print(
                    f"[WARN]  Could not open native window ({e}); falling back to browser."
                )
                open_browser()
                server_thread.join()
        else:
            # Windows/Linux: pywebview's native backends are unreliable once
            # frozen with PyInstaller, so use a Chromium app-mode window
            # instead. Same app-like result (no tabs/address bar), nothing
            # extra to bundle — Edge/WebView2 already ship with Windows.
            app_proc = _launch_app_mode_window(url)
            if app_proc is not None:
                app_proc.wait()  # block until the user closes the window
            else:
                print(
                    "[WARN]  No Chromium browser found for app-mode window; "
                    "falling back to the default browser."
                )
                open_browser()
                server_thread.join()
    else:
        if launch_mode == "browser":
            # Open browser in a separate thread to avoid blocking the Flask server
            browser_thread = threading.Thread(target=open_browser, daemon=True)
            browser_thread.start()

        run_server()


if __name__ == "__main__":
    _install_exit_handlers()
    main()
