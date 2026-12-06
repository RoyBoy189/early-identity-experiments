"""Desktop GUI for driving Mercy v2 (the chat -> build mode switch).

UI SHELL ONLY — it does not build, fix, or judge anything. Mercy does all of that
on ollama (qwen builder, glm guidance, deterministic output-schema witness). The
GUI relays what you type to mercy_server._run_message and shows Mercy's reply.

Builds run on a BACKGROUND THREAD so the window stays responsive while qwen works
(a build can take several minutes). The whole session is logged to
runtime_state/human_trial/<stamp>.log so the transcript is on disk for analysis.

Run:
    python mercy_chat_gui.py
    (or double-click run_mercy.bat)
"""

from __future__ import annotations

import os
import queue
import threading
import time
import tkinter as tk
from tkinter import scrolledtext

os.environ.setdefault("MERCY_V2_EXECUTOR_MODEL", "qwen3-coder:480b-cloud")
os.environ.setdefault("MERCY_V2_STAGE4_AUDITOR_MODEL", "glm-4.6:cloud")

_HERE = os.path.dirname(os.path.abspath(__file__))
_LOG_DIR = os.path.join(_HERE, "runtime_state", "human_trial")

_BG = "#1e1e1e"
_FG = "#d4d4d4"
_YOU = "#4fc1ff"
_MERCY = "#73c991"
_SYS = "#808080"
_BUILDING = "#e2b93d"


class MercyChatApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.ms = None
        self.project_session_id = ""
        self.busy = False
        self.q: "queue.Queue[tuple[str, str]]" = queue.Queue()

        os.makedirs(_LOG_DIR, exist_ok=True)
        self.log_path = os.path.join(_LOG_DIR, time.strftime("%Y%m%d_%H%M%S", time.gmtime()) + ".log")

        root.title("Mercy v2")
        root.geometry("860x640")
        root.configure(bg=_BG)
        root.minsize(560, 380)

        self.transcript = scrolledtext.ScrolledText(
            root, wrap=tk.WORD, bg=_BG, fg=_FG, insertbackground=_FG,
            font=("Consolas", 11), borderwidth=0, padx=12, pady=10, state=tk.DISABLED,
        )
        self.transcript.pack(fill=tk.BOTH, expand=True, padx=2, pady=(2, 0))
        self.transcript.tag_config("you", foreground=_YOU, font=("Consolas", 11, "bold"))
        self.transcript.tag_config("mercy", foreground=_MERCY)
        self.transcript.tag_config("system", foreground=_SYS, font=("Consolas", 10, "italic"))
        self.transcript.tag_config("body", foreground=_FG)

        bottom = tk.Frame(root, bg=_BG)
        bottom.pack(fill=tk.X, padx=10, pady=8)
        self.entry = tk.Entry(
            bottom, bg="#2d2d2d", fg=_FG, insertbackground=_FG,
            font=("Consolas", 12), relief=tk.FLAT,
        )
        self.entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=6, padx=(0, 8))
        self.entry.bind("<Return>", lambda _e: self._on_send())
        self.send_btn = tk.Button(
            bottom, text="Send", command=self._on_send, bg="#0e639c", fg="white",
            activebackground="#1177bb", activeforeground="white", relief=tk.FLAT,
            font=("Segoe UI", 10, "bold"), padx=16, pady=4,
        )
        self.send_btn.pack(side=tk.RIGHT)

        self.status = tk.Label(
            root, text="Starting Mercy… (loading the models bridge)", anchor="w",
            bg="#252526", fg=_BUILDING, font=("Segoe UI", 9), padx=12, pady=4,
        )
        self.status.pack(fill=tk.X, side=tk.BOTTOM)

        self._append("system", f"Session log: {self.log_path}")
        self._log(f"# Mercy v2 human trial — {time.strftime('%Y-%m-%d %H:%M:%SZ', time.gmtime())}")
        self._set_busy(True)
        threading.Thread(target=self._init_backend, daemon=True).start()
        self.root.after(120, self._poll)
        self.entry.focus_set()

    # ── backend (off the UI thread) ──────────────────────────────────────────
    def _init_backend(self) -> None:
        try:
            import run_iteration_loop_validation as val  # noqa: PLC0415
            val._reset_server_state()
            import mercy_server as ms  # noqa: PLC0415
            self.ms = ms
            self.q.put(("ready", ""))
        except Exception as exc:  # noqa: BLE001
            self.q.put(("fatal", f"startup failed: {type(exc).__name__}: {exc}"))

    def _worker(self, text: str) -> None:
        try:
            result = self.ms._run_message(text, "", project_session_id=self.project_session_id)
            self.q.put(("reply", str(result.get("response", "") or "")))
        except Exception as exc:  # noqa: BLE001
            self.q.put(("reply", f"[error] {type(exc).__name__}: {exc}"))

    # ── UI thread ─────────────────────────────────────────────────────────────
    def _poll(self) -> None:
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "ready":
                    self._set_busy(False)
                    self._append("system", "Ready. Type a goal; reply 'yes' to build a proposal.")
                elif kind == "fatal":
                    self._set_busy(False)
                    self._append("system", payload)
                    self.status.config(text="Backend failed to start.", fg="#f48771")
                elif kind == "reply":
                    self._set_busy(False)
                    self._append("mercy", payload)
        except queue.Empty:
            pass
        self.root.after(120, self._poll)

    def _on_send(self) -> None:
        if self.busy or self.ms is None:
            return
        text = self.entry.get().strip()
        if not text:
            return
        self.entry.delete(0, tk.END)
        self._append("you", text)
        building = text.lower() in ("yes", "y", "build it", "go ahead", "do it", "sure")
        self._set_busy(True, building)
        threading.Thread(target=self._worker, args=(text,), daemon=True).start()

    def _set_busy(self, busy: bool, building: bool = False) -> None:
        self.busy = busy
        state = tk.DISABLED if busy else tk.NORMAL
        self.send_btn.config(state=state)
        self.entry.config(state=state)
        if busy:
            msg = ("Mercy is building… qwen is working, this can take several minutes."
                   if building else "Mercy is thinking…")
            self.status.config(text=msg, fg=_BUILDING)
        else:
            self.status.config(text="Ready.", fg=_MERCY)
            self.entry.focus_set()

    def _append(self, role: str, text: str) -> None:
        prefix = {"you": "you  > ", "mercy": "mercy > ", "system": ""}.get(role, "")
        self.transcript.config(state=tk.NORMAL)
        if self.transcript.index("end-1c") != "1.0":
            self.transcript.insert(tk.END, "\n")
        if prefix:
            self.transcript.insert(tk.END, prefix, role)
        self.transcript.insert(tk.END, text + "\n", "body" if role != "system" else "system")
        self.transcript.see(tk.END)
        self.transcript.config(state=tk.DISABLED)
        self._log(f"{prefix}{text}")

    def _log(self, line: str) -> None:
        try:
            with open(self.log_path, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass


def main() -> None:
    root = tk.Tk()
    MercyChatApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
