"""PySide6 supervisor console for the holi-frp wizard.

Embeds a live read-only console, runs the ``Wizard`` on a background thread
(bridging its ``print_fn``/``prompt`` hooks into Qt widgets), and can execute
adb/fastboot commands with streaming output. Importing this module does not
instantiate Qt, so ``import holifrp.gui`` works headless.
"""

from __future__ import annotations

import re
import shlex
import shutil
import threading

from PySide6.QtCore import QObject, QProcess, QThread, Signal
from PySide6.QtGui import QColor, QFont, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QStyle,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from holifrp.device import DeviceProbe
from holifrp.registry import Registry
from holifrp.wizard import Wizard

# Rich markup tags emitted by the wizard's print_fn (e.g. ``[red]...[/red]``).
_MARKUP_RE = re.compile(r"\[/?([a-z0-9_]+)\]")

# Maps rich-ish color names -> ANSI/QColor hex for console rendering.
_COLOR_MAP = {
    "red": "#f87171",
    "green": "#4ade80",
    "yellow": "#facc15",
    "cyan": "#22d3ee",
    "bold": None,  # bold is a font-weight toggle, not a color
    "dim": "#9ca3af",
    "blue": "#60a5fa",
    "italic": None,
}

_DARK_QSS = """
QMainWindow, QDialog { background-color: #1e1e2e; }
QWidget { background-color: #1e1e2e; color: #e5e5e5; font-family: DejaVu Sans; font-size: 12pt; }
QToolBar { background-color: #16161e; border: none; padding: 4px; }
QToolBar QLabel { color: #a1a1b5; }
QComboBox, QLineEdit { background-color: #2a2a3d; border: 1px solid #3f3f5b;
    border-radius: 5px; padding: 4px 8px; }
QComboBox::drop-down { border: none; }
QPushButton { background-color: #3f3f5b; border: 1px solid #55557a;
    border-radius: 5px; padding: 6px 14px; }
QPushButton:hover { background-color: #4d4d6d; }
QPushButton:disabled { background-color: #2a2a3d; color: #6a6a85; }
QPlainTextEdit { background-color: #12121a; color: #cdd6f4; border: 1px solid #2a2a3d;
    border-radius: 6px; font-family: "DejaVu Sans Mono"; }
QLineEdit { background-color: #2a2a3d; border: 1px solid #3f3f5b;
    border-radius: 5px; padding: 6px 8px; }
QGroupBox { border: 1px solid #3f3f5b; border-radius: 6px;
    margin-top: 8px; padding-top: 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: #a1a1b5; }
QComboBox { background-color: #2a2a3d; border: 1px solid #3f3f5b;
    border-radius: 5px; padding: 4px 8px; min-height: 20px; }
QComboBox QAbstractItemView { background-color: #2a2a3d;
    selection-background-color: #3f3f5b; }
QStatusBar { background-color: #161825; color: #a1a1b5; }
QSplitter::handle { background-color: #2a2a3d; }
"""

# Commands that can permanently damage the device; must be confirmed first.
_DANGEROUS = (
    "fastboot erase persist",
    "fastboot erase modemst",
    "fastboot erase oem",
    "fastboot flash gpt",
    "fastboot flash boot",
    "fastboot flash vendor_boot",
    "fastboot flash dtbo",
    "fastboot oem unlock",
    "fastboot flashing unlock",
)

# Whitelist of allowed binaries (resolved to absolute paths at startup).
_ALLOWED_BINARIES = ("adb", "fastboot")

# Deny-lists for dangerous subcommands (case-insensitive).
_ADB_DENYLIST: set[str] = set()  # adb shell could be risky but is commonly needed

_FASTBOOT_DENYLIST: set[str] = {
    "erase",
    "format",
    "flash gpt",
    "flash boot",
    "flash vendor_boot",
    "flash dtbo",
    "oem unlock",
    "flashing unlock",
    "flashing unlock_critical",
}

_MONO_FONT = "DejaVu Sans Mono"


def _append_rich(console: QPlainTextEdit, text: str) -> None:
    """Append ``text`` to ``console``, rendering ``[color]...[/color]`` tags."""
    stack: list[str] = []
    cursor = console.textCursor()
    cursor.movePosition(QTextCursor.End)
    i = 0
    while i < len(text):
        m = _MARKUP_RE.match(text, i)
        if m:
            tag = m.group(1)
            if text[i] == "[" and text[i + 1] == "/":
                if stack:
                    stack.pop()
            else:
                stack.append(tag)
            i = m.end()
            continue
        # Find the next tag boundary, render the plain segment with current style.
        nxt = _MARKUP_RE.search(text, i)
        end = nxt.start() if nxt else len(text)
        seg = text[i:end]
        if seg:
            fmt = QTextCharFormat()
            for t in reversed(stack):
                color = _COLOR_MAP.get(t)
                if color:
                    fmt.setForeground(QColor(color))
                if t == "bold":
                    fmt.setFontWeight(QFont.Bold)
            cursor.insertText(seg, fmt)
        i = end
    console.setTextCursor(cursor)
    console.ensureCursorVisible()


class PromptBridge:
    """Thread-safe rendezvous between the wizard worker and the GUI thread.

    The worker calls :meth:`request` (blocking) when the wizard asks a
    question; the GUI thread later calls :meth:`submit` with the answer.
    """

    def __init__(self) -> None:
        self._cv = threading.Condition()
        self._pending = 0
        self._answered = False
        self._answer = ""

    def request(self, question: str) -> str:
        """Block until the GUI submits an answer, then return it."""
        with self._cv:
            self._pending += 1
            self._answered = False
            while self._pending > 0 and not self._answered:
                self._cv.wait()
            return self._answer

    def submit(self, answer: str) -> None:
        """Deliver the answer to the waiting worker thread."""
        with self._cv:
            self._answer = answer
            self._answered = True
            self._pending -= 1
            self._cv.notify_all()


class WizardWorker(QThread):
    """Runs the Wizard on a background thread, bridging its hooks to signals."""

    output = Signal(str)
    promptRequested = Signal(str)
    finishedJob = Signal()
    error = Signal(str)

    def __init__(
        self,
        probe: DeviceProbe,
        registry: Registry,
        bridge: PromptBridge,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._probe = probe
        self._registry = registry
        self._bridge = bridge
        self._aborted = False

    def abort(self) -> None:
        """Stop emitting output; the wizard keeps running silently."""
        self._aborted = True

    def run(self) -> None:
        try:
            wizard = Wizard(
                probe=self._probe,
                registry=self._registry,
                prompt=self._prompt,
                print_fn=self._print,
            )
            wizard.run()
        except SystemExit:
            pass
        except Exception as exc:  # noqa: BLE001 - surfaced to the GUI
            self.error.emit(str(exc))
        finally:
            self.finishedJob.emit()

    def _print(self, text: str) -> None:
        if self._aborted:
            return
        for line in text.splitlines():
            if line.strip():
                self.output.emit(line)

    def _prompt(self, question: str) -> str:
        if self._aborted:
            return ""
        self.promptRequested.emit(question)
        return self._bridge.request(question)


class SerialScanner(QThread):
    """Collects attached adb/fastboot serials off the GUI thread.

    Uses the registry serial-allowlist so the combo can visually distinguish
    registered units from unregistered ones.
    """

    found = Signal(list)

    def __init__(self, registry: Registry, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._registry = registry

    def run(self) -> None:
        probe = DeviceProbe()
        serials = sorted(
            {s for s, _ in probe.fastboot_devices()} | {s for s, _ in probe.adb_devices()}
        )
        registered = self._registry.registered_serials
        self.found.emit([s if s in registered else f"{s} (unregistered)" for s in serials])


class CommandRunner(QObject):
    """Streams an adb/fastboot subprocess into the console via QProcess."""

    output = Signal(str)
    finished = Signal()
    error = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._proc = QProcess(self)
        self._proc.readyReadStandardOutput.connect(self._read_stdout)
        self._proc.readyReadStandardError.connect(self._read_stderr)
        self._proc.finished.connect(self._on_finished)
        self._proc.errorOccurred.connect(self._on_error)

    def run(self, program: str, args: list[str]) -> None:
        self._proc.start(program, args)

    def _read_stdout(self) -> None:
        data = bytes(self._proc.readAllStandardOutput()).decode(errors="replace")
        self._emit_lines(data)

    def _read_stderr(self) -> None:
        data = bytes(self._proc.readAllStandardError()).decode(errors="replace")
        self._emit_lines(data)

    def _emit_lines(self, data: str) -> None:
        for line in data.splitlines():
            if line.strip():
                self.output.emit(line)

    def _on_finished(self, _code: int, _status: QProcess.ExitStatus) -> None:
        self.finished.emit()

    def _on_error(self, err: QProcess.ProcessError) -> None:
        self.error.emit(str(err))


class MainWindow(QMainWindow):
    """Supervisor console for a repair-shop technician."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("holi-frp — FRP Recovery Console")
        self._bridge: PromptBridge | None = None
        self._worker: WizardWorker | None = None
        self._runner: CommandRunner | None = None
        self._scanner: SerialScanner | None = None
        self._registry = Registry()
        self._awaiting_prompt = False
        self._job_running = False
        self._command_running = False
        # Resolve allowed binaries to absolute paths at startup.
        self._allowed_binaries: dict[str, str] = {}
        for name in _ALLOWED_BINARIES:
            path = shutil.which(name)
            if path:
                self._allowed_binaries[name] = path
        self._build_ui()
        self._refresh_serials()

    def closeEvent(self, event) -> None:
        """Wait for background threads so they are not destroyed mid-run."""
        if self._worker is not None and self._worker.isRunning():
            self._worker.abort()
            self._unblock_prompt()
        for thread in (self._scanner, self._worker):
            if thread is not None and thread.isRunning() and not thread.wait(10000):
                # Worker is mid-adb and won't stop in time; keep the
                # window open rather than destroying a running thread.
                event.ignore()
                return
        super().closeEvent(event)

    # -- UI construction ------------------------------------------------------
    def _build_ui(self) -> None:
        toolbar = QToolBar("Main", self)
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        toolbar.addWidget(QLabel("Serial:"))
        self._serial_combo = QComboBox()
        self._serial_combo.setMinimumWidth(180)
        self._serial_combo.addItem("")  # empty = auto-detect
        toolbar.addWidget(self._serial_combo)

        refresh_btn = QPushButton("Refresh")
        refresh_btn.setIcon(self.style().standardIcon(QStyle.SP_BrowserReload))
        refresh_btn.clicked.connect(self._refresh_serials)
        toolbar.addWidget(refresh_btn)

        self._start_btn = QPushButton("Start")
        self._start_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
        self._start_btn.clicked.connect(self._start_job)
        toolbar.addWidget(self._start_btn)

        self._abort_btn = QPushButton("Abort")
        self._abort_btn.setEnabled(False)
        self._abort_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaStop))
        self._abort_btn.clicked.connect(self._abort_job)
        toolbar.addWidget(self._abort_btn)

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        splitter = QSplitter()
        splitter.addWidget(self._build_status_pane())
        splitter.addWidget(self._build_console())
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([260, 900])
        layout.addWidget(splitter, 1)

        layout.addLayout(self._build_input_row())

    def _build_status_pane(self) -> QWidget:
        box = QGroupBox("Status")
        form = QFormLayout(box)
        self._state_label = QLabel("—")
        self._product_label = QLabel("—")
        self._model_label = QLabel("—")
        self._tier_label = QLabel("—")
        self._route_label = QLabel("—")
        form.addRow("State:", self._state_label)
        form.addRow("Product:", self._product_label)
        form.addRow("Model:", self._model_label)
        form.addRow("Tier:", self._tier_label)
        form.addRow("Route:", self._route_label)
        return box

    def _build_console(self) -> QWidget:
        self._console = QPlainTextEdit()
        self._console.setReadOnly(True)
        self._console.setFont(QFont(_MONO_FONT))
        self._console.setLineWrapMode(QPlainTextEdit.NoWrap)
        return self._console

    def _build_input_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        self._input = QLineEdit()
        self._input.setPlaceholderText("adb/fastboot command...")
        self._input.returnPressed.connect(self._on_input)
        self._run_btn = QPushButton("Run")
        self._run_btn.setIcon(self.style().standardIcon(QStyle.SP_ArrowRight))
        self._run_btn.clicked.connect(self._on_input)
        row.addWidget(self._input, 1)
        row.addWidget(self._run_btn)
        return row

    # -- serial handling ------------------------------------------------------
    def _refresh_serials(self) -> None:
        if self._scanner is not None and self._scanner.isRunning():
            return
        self._scanner = SerialScanner(self._registry, self)
        self._scanner.found.connect(self._on_serials)
        self._scanner.start()

    def _on_serials(self, serials: list[str]) -> None:
        current = self._serial_combo.currentText()
        self._serial_combo.clear()
        self._serial_combo.addItem("")
        for serial in serials:
            self._serial_combo.addItem(serial)
        if current in serials:
            self._serial_combo.setCurrentText(current)
        if len(serials) > 1 and not current:
            self._append("[yellow]Multiple devices detected - select one in the toolbar.[/yellow]")
        for serial in serials:
            if serial.endswith(" (unregistered)"):
                self._append(f"[red]{serial} - not in the registered device set.[/red]")

    def _selected_serial(self) -> str | None:
        serial = self._serial_combo.currentText().strip()
        if serial.endswith(" (unregistered)"):
            serial = serial[: -len(" (unregistered)")]
        return serial or None

    # -- wizard job -----------------------------------------------------------
    def _start_job(self) -> None:
        if self._job_running:
            return
        serial = self._selected_serial()
        if serial and serial not in self._registry.registered_serials:
            self._append(f"[red]Serial {serial} is not a registered device.[/red]")
            if not self._confirm_unregistered(serial):
                self._append(
                    "[yellow]Start cancelled - unregistered device not confirmed.[/yellow]"
                )
                return
        self._console.clear()
        self._reset_status_labels()
        bridge = PromptBridge()
        probe = DeviceProbe(
            serial=serial, registered_serials=self._registry.registered_serials
        )
        registry = self._registry
        worker = WizardWorker(probe, registry, bridge, self)
        worker.output.connect(self._on_output)
        worker.promptRequested.connect(self._on_prompt_requested)
        worker.finishedJob.connect(self._on_job_finished)
        worker.error.connect(self._on_job_error)
        self._bridge = bridge
        self._worker = worker
        self._job_running = True
        self._start_btn.setEnabled(False)
        self._abort_btn.setEnabled(True)
        worker.start()

    def _abort_job(self) -> None:
        if self._worker:
            self._worker.abort()
        self._unblock_prompt()
        self._append("--- wizard aborted; output stopped ---")

    def _unblock_prompt(self) -> None:
        """Release a worker blocked on the prompt bridge (if any)."""
        if self._awaiting_prompt and self._bridge:
            self._bridge.submit("")
            self._awaiting_prompt = False
            self._input.setPlaceholderText("adb/fastboot command...")

    def _on_job_finished(self) -> None:
        self._job_running = False
        self._worker = None
        self._bridge = None
        self._awaiting_prompt = False
        self._input.setPlaceholderText("adb/fastboot command...")
        self._start_btn.setEnabled(True)
        self._abort_btn.setEnabled(False)
        self._append("--- wizard finished ---")

    def _on_job_error(self, message: str) -> None:
        self._append(f"[red]Wizard error: {message}[/red]")

    def _on_prompt_requested(self, question: str) -> None:
        self._append(question)
        # Special handling for unlock key prompt: show a dialog with copy-to-clipboard
        if "UNIQUE_KEY" in question:
            self._show_key_input_dialog(question)
            return
        self._awaiting_prompt = True
        self._input.setPlaceholderText("Answer the prompt, then press Enter")
        self._input.setFocus()

    def _show_key_input_dialog(self, question: str) -> None:
        """Show a dialog for entering the unlock key with copy-to-clipboard support."""
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtWidgets import (
            QDialog,
            QDialogButtonBox,
            QHBoxLayout,
            QLabel,
            QLineEdit,
            QPushButton,
            QVBoxLayout,
        )

        dialog = QDialog(self)
        dialog.setWindowTitle("Unlock Key")
        dialog.setModal(True)
        layout = QVBoxLayout(dialog)

        layout.addWidget(QLabel(question))

        key_input = QLineEdit()
        key_input.setPlaceholderText("Paste the 20-character UNIQUE_KEY here")
        key_input.setEchoMode(QLineEdit.Password)
        layout.addWidget(key_input)

        # Copy-to-clipboard button (for when key is visible)
        btn_row = QHBoxLayout()
        show_btn = QPushButton("Show Key")
        show_btn.setCheckable(True)
        copy_btn = QPushButton("Copy to Clipboard")
        copy_btn.setEnabled(False)

        def toggle_show(checked: bool) -> None:
            key_input.setEchoMode(QLineEdit.Normal if checked else QLineEdit.Password)
            show_btn.setText("Hide Key" if checked else "Show Key")
            copy_btn.setEnabled(checked)

        def copy_to_clipboard() -> None:
            text = key_input.text().strip()
            if text:
                QGuiApplication.clipboard().setText(text)
                self._append("[green]Key copied to clipboard.[/green]")

        show_btn.toggled.connect(toggle_show)
        copy_btn.clicked.connect(copy_to_clipboard)
        btn_row.addWidget(show_btn)
        btn_row.addWidget(copy_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        answer = key_input.text().strip() if dialog.exec() == QDialog.Accepted else ""
        # Clear the key from the input widget memory
        key_input.clear()
        # Submit answer to the wizard worker
        if self._bridge:
            self._bridge.submit(answer)

    # -- output ---------------------------------------------------------------
    def _on_output(self, line: str) -> None:
        self._append(line)
        self._update_status(line)

    def _append(self, text: str) -> None:
        _append_rich(self._console, text)

    def _update_status(self, line: str) -> None:
        if line.startswith("State :"):
            self._state_label.setText(line[len("State :") :].strip())
        elif line.startswith("Product:"):
            self._product_label.setText(line[len("Product:") :].strip())
        elif line.startswith("Model :"):
            self._model_label.setText(line[len("Model :") :].strip())
        elif line.startswith("Tier  :"):
            self._tier_label.setText(line[len("Tier  :") :].strip())
        elif line.startswith("Route :"):
            self._route_label.setText(line[len("Route :") :].strip())

    def _reset_status_labels(self) -> None:
        for label in (
            self._state_label,
            self._product_label,
            self._model_label,
            self._tier_label,
            self._route_label,
        ):
            label.setText("—")

    # -- command execution ----------------------------------------------------
    def _on_input(self) -> None:
        text = self._input.text()
        if self._awaiting_prompt and self._bridge:
            self._bridge.submit(text)
            self._awaiting_prompt = False
            self._input.clear()
            self._input.setPlaceholderText("adb/fastboot command...")
            return
        self._run_command(text)
        self._input.clear()

    def _run_command(self, command: str) -> None:
        command = command.strip()
        if not command or self._command_running:
            return
        if self._is_dangerous(command) and not self._confirm_dangerous(command):
            return
        tokens = shlex.split(command)
        if not tokens:
            return

        # Strip leading sudo if present
        if tokens[0].lower() == "sudo":
            tokens = tokens[1:]
            if not tokens:
                return

        # Resolve binary against whitelist
        binary_token = tokens[0]
        binary_name = binary_token.lower()
        if "/" in binary_token:
            binary_name = binary_token.split("/")[-1].lower()

        if binary_name not in self._allowed_binaries:
            self._append(
                "[red]Error: '{binary_token}' is not an allowed command (only adb/fastboot)[/red]"
            )
            return

        # Use the resolved absolute path
        program = self._allowed_binaries[binary_name]
        args = tokens[1:]
        serial = self._selected_serial()
        if serial and "-s" not in args:
            args = ["-s", serial, *args]
        self._append(f"$ {command}")
        self._command_running = True
        self._run_btn.setEnabled(False)
        self._runner = CommandRunner(self)
        self._runner.output.connect(self._on_output)
        self._runner.finished.connect(self._on_command_finished)
        self._runner.error.connect(self._on_command_error)
        self._runner.run(program, args)

    def _on_command_finished(self) -> None:
        self._command_running = False
        self._run_btn.setEnabled(True)
        self._append("--- command finished ---")

    def _on_command_error(self, message: str) -> None:
        self._command_running = False
        self._run_btn.setEnabled(True)
        self._append(f"[red]Command error: {message}[/red]")

    def _is_dangerous(self, command: str) -> bool:
        """Check if a command is dangerous based on deny-lists.

        Parses the command as: [sudo] <binary> [subcommand...] [args...]
        Strips -s <serial> args. Resolves binary against whitelist.
        Checks subcommand (including multi-word like "flash gpt") against deny-list.
        """
        tokens = shlex.split(command)
        if not tokens:
            return False

        # Strip leading sudo if present
        if tokens[0].lower() == "sudo":
            tokens = tokens[1:]
            if not tokens:
                return False

        # Resolve binary: handle absolute paths and case-insensitive names
        binary_token = tokens[0]
        binary_name = binary_token.lower()
        # If it's an absolute path, get the basename
        if "/" in binary_token:
            binary_name = binary_token.split("/")[-1].lower()

        # Check whitelist
        if binary_name not in self._allowed_binaries:
            # Unknown binary - treat as dangerous to be safe
            return True

        # Strip -s <serial> args
        cleaned: list[str] = []
        i = 0
        while i < len(tokens):
            if tokens[i] == "-s" and i + 1 < len(tokens):
                i += 2
                continue
            cleaned.append(tokens[i])
            i += 1

        if len(cleaned) < 2:
            # No subcommand
            return False

        # The subcommand starts at index 1 (after binary)
        subcommand_tokens = cleaned[1:]

        # Check deny-list for this binary
        if binary_name == "adb":
            # Check single-word subcommands
            if subcommand_tokens[0].lower() in _ADB_DENYLIST:
                return True
        elif binary_name == "fastboot":
            # Check multi-word subcommands first (e.g., "flash gpt")
            for deny in _FASTBOOT_DENYLIST:
                deny_parts = deny.split()
                if len(deny_parts) <= len(subcommand_tokens) and all(
                    subcommand_tokens[j].lower() == deny_parts[j] for j in range(len(deny_parts))
                ):
                    return True

        return False

    def _confirm_dangerous(self, command: str) -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("Confirm dangerous command")
        box.setText(f"'{command}' can permanently damage the device.")
        box.setInformativeText(
            "This can erase IMEI/identity or trip anti-rollback and brick the device. Continue?"
        )
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.setDefaultButton(QMessageBox.No)
        return box.exec() == QMessageBox.Yes

    def _confirm_unregistered(self, serial: str) -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("Unregistered device")
        box.setText(f"Serial '{serial}' is not in the registered device set.")
        box.setInformativeText(
            "Proceeding treats this unit as a per-device job, subject to "
            "explicit confirmation inside the wizard. Continue?"
        )
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.setDefaultButton(QMessageBox.No)
        return box.exec() == QMessageBox.Yes


def build_app() -> QApplication:
    """Return the running QApplication, creating one if needed."""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    app.setStyleSheet(_DARK_QSS)
    return app


def main() -> int:
    """Create the application and main window, then run the event loop."""
    app = build_app()
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
