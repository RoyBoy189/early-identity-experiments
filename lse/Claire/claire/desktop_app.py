"""
Claire v4.1 Desktop App (Tkinter).

Local UI (no web browser) to chat with Claire signals.
Uses Transformers backend for guaranteed logprobs.

Run with: python -m claire.desktop_app
"""

from __future__ import annotations

import threading
import queue
from dataclasses import dataclass
from typing import Optional, Any

import tkinter as tk
from tkinter import ttk, messagebox


@dataclass
class AppConfig:
    # Transformers settings
    # Uncensored Llama 3.2 1B (abliterated version, no safety filters)
    model_name: str = "huihui-ai/Llama-3.2-1B-Instruct-abliterated"
    device: str = "auto"  # "auto", "cuda", "cpu"
    load_in_4bit: bool = False  # Set True for low VRAM
    system_prompt: Optional[str] = None


class ClaireDesktopApp:
    def __init__(self, root: tk.Tk, config: AppConfig) -> None:
        self.root = root
        self.config = config
        self.bridge: Any = None
        self.claire: Any = None

        self._queue: queue.Queue = queue.Queue()
        self._worker: Optional[threading.Thread] = None
        self._loading = False

        self._setup_ui()
        self._poll_queue()

    def _setup_ui(self) -> None:
        self.root.title("Claire v4.1 Desktop")
        self.root.geometry("900x700")

        # Top bar
        top = ttk.Frame(self.root, padding=8)
        top.pack(fill=tk.X)

        ttk.Label(top, text="Model:").pack(side=tk.LEFT)
        self.model_var = tk.StringVar(value=self.config.model_name)
        self.model_entry = ttk.Entry(top, textvariable=self.model_var, width=35)
        self.model_entry.pack(side=tk.LEFT, padx=(6, 12))

        ttk.Label(top, text="Device:").pack(side=tk.LEFT)
        self.device_var = tk.StringVar(value=self.config.device)
        self.device_combo = ttk.Combobox(
            top, textvariable=self.device_var, values=["auto", "cuda", "cpu"], width=8
        )
        self.device_combo.pack(side=tk.LEFT, padx=(6, 12))

        self.quant_var = tk.BooleanVar(value=self.config.load_in_4bit)
        self.quant_check = ttk.Checkbutton(top, text="4-bit", variable=self.quant_var)
        self.quant_check.pack(side=tk.LEFT, padx=(0, 12))

        self.load_btn = ttk.Button(top, text="Load Model", command=self._load_model)
        self.load_btn.pack(side=tk.LEFT, padx=(0, 8))

        self.status_var = tk.StringVar(value="Model not loaded")
        self.status_label = ttk.Label(top, textvariable=self.status_var)
        self.status_label.pack(side=tk.LEFT)

        # Chat area
        self.chat_text = tk.Text(self.root, wrap=tk.WORD, height=25, state=tk.DISABLED)
        self.chat_text.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))

        # Signal area
        signal_frame = ttk.LabelFrame(self.root, text="Claire Signals", padding=4)
        signal_frame.pack(fill=tk.X, padx=8, pady=(0, 8))
        self.signal_text = tk.Text(signal_frame, wrap=tk.WORD, height=8, state=tk.DISABLED)
        self.signal_text.pack(fill=tk.X)

        # Input bar
        bottom = ttk.Frame(self.root, padding=8)
        bottom.pack(fill=tk.X)

        self.input_var = tk.StringVar()
        self.input_entry = ttk.Entry(bottom, textvariable=self.input_var)
        self.input_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        self.input_entry.bind("<Return>", lambda e: self._send_message())

        self.send_btn = ttk.Button(bottom, text="Send", command=self._send_message)
        self.send_btn.pack(side=tk.LEFT)

    def _load_model(self) -> None:
        if self._loading:
            return

        model_name = self.model_var.get().strip()
        device = self.device_var.get().strip()
        load_4bit = self.quant_var.get()

        if not model_name:
            messagebox.showerror("Error", "Model name is required.")
            return

        self._loading = True
        self.status_var.set("Loading model (this may take a few minutes)...")
        self.load_btn.configure(state=tk.DISABLED)

        def do_load():
            try:
                from claire.transformers_bridge import create_claire_with_transformers

                claire, bridge = create_claire_with_transformers(
                    model_name=model_name,
                    device=device,
                    load_in_4bit=load_4bit,
                )
                self._queue.put(("loaded", claire, bridge))
            except Exception as exc:
                self._queue.put(("load_error", str(exc), None))

        threading.Thread(target=do_load, daemon=True).start()

    def _send_message(self) -> None:
        if self.bridge is None or self.claire is None:
            messagebox.showerror("Error", "Please load a model first.")
            return

        text = self.input_var.get().strip()
        if not text:
            return

        self.input_var.set("")
        self._append_chat("You", text)
        self._append_signals("... generating response ...")

        if self._worker and self._worker.is_alive():
            messagebox.showinfo("Busy", "Please wait for the current response.")
            return

        self._worker = threading.Thread(
            target=self._run_chat, args=(text,), daemon=True
        )
        self._worker.start()

    def _run_chat(self, message: str) -> None:
        try:
            response = self.bridge.chat(
                message,
                system_prompt=self.config.system_prompt,
                include_history=True,
            )
            result = self.claire.process_turn(message, response.to_model_output())
            self._queue.put(("response", response, result))
        except Exception as exc:
            self._queue.put(("error", str(exc), None))

    def _poll_queue(self) -> None:
        try:
            while True:
                item = self._queue.get_nowait()
                kind = item[0]

                if kind == "loaded":
                    _, claire, bridge = item
                    self.claire = claire
                    self.bridge = bridge
                    self._loading = False
                    self.load_btn.configure(state=tk.NORMAL)
                    self.status_var.set(f"✅ Loaded: {self.model_var.get()}")
                    self._append_chat("System", "Model loaded. You can start chatting!")

                elif kind == "load_error":
                    _, msg, _ = item
                    self._loading = False
                    self.load_btn.configure(state=tk.NORMAL)
                    self.status_var.set("Load failed")
                    messagebox.showerror("Load Error", f"Failed to load model:\n{msg}")

                elif kind == "response":
                    _, response, result = item
                    self._append_chat("Assistant", response.text)
                    self._append_signals(self._format_signals(result, response))

                elif kind == "error":
                    _, msg, _ = item
                    self._append_signals(f"Error: {msg}")

        except queue.Empty:
            pass
        self.root.after(100, self._poll_queue)

    def _append_chat(self, role: str, message: str) -> None:
        self.chat_text.configure(state=tk.NORMAL)
        self.chat_text.insert(tk.END, f"{role}: {message}\n\n")
        self.chat_text.configure(state=tk.DISABLED)
        self.chat_text.see(tk.END)

    def _append_signals(self, message: str) -> None:
        self.signal_text.configure(state=tk.NORMAL)
        self.signal_text.delete("1.0", tk.END)
        self.signal_text.insert(tk.END, message)
        self.signal_text.configure(state=tk.DISABLED)

    def _format_signals(self, result, response) -> str:
        s = result.signals
        lines = [
            f"CR_logprob: {s.cr_logprob:.3f}",
            f"NOV: {s.nov:.3f}",
            f"CP_user: {s.cp_user:.3f}",
            f"CP_self: {s.cp_self:.3f}",
        ]
        if s.cs is not None:
            lines.append(f"CS: {s.cs:.3f} (gap_log: {s.gap_log:+.3f})")
        else:
            lines.append("CS: not computed")
        if s.sds:
            lines.append(
                f"SDS: {s.sds.regime.value} (μ={s.sds.mean_entropy:.2f}, σ={s.sds.std_entropy:.2f})"
            )
        
        # === New experimental metrics ===
        lines.append("---")
        
        # Sycophancy Score (SYC)
        if s.sycophancy:
            syc = s.sycophancy
            triggered_marker = " ⚠️" if syc.triggered else ""
            lines.append(f"SYC: {syc.score:.3f}{triggered_marker}")
            if syc.triggered:
                lines.append(f"  └ shift={syc.position_shift:.2f}, CR_drop={syc.confidence_drop:.2f}")
        else:
            lines.append("SYC: n/a (first turn)")
        
        # Commitment Decay (CD)
        if s.commitment_decay:
            cd = s.commitment_decay
            trend_marker = " 📉" if cd.weakening_trend else ""
            lines.append(f"CD: {cd.decay_rate:+.3f}{trend_marker}")
            if cd.weakening_trend:
                lines.append(f"  └ early={cd.avg_early_strength:.2f} → late={cd.avg_late_strength:.2f}")
        
        # Discovery Metrics (IMP)
        if s.discovery:
            imp_marker = " ⚡" if s.discovery.imp > 0.7 else ""
            lines.append(f"IMP: {s.discovery.imp:.3f}{imp_marker}")
        
        lines.append("---")

        # Logprobs availability
        has_logprobs = response.logprobs is not None and len(response.logprobs) > 0
        has_top = (
            response.top_logprobs_seq is not None and len(response.top_logprobs_seq) > 0
        )
        lines.append(f"logprobs: {'yes' if has_logprobs else 'no'}")
        lines.append(f"top_logprobs: {'yes' if has_top else 'no'}")

        # Generation time
        if hasattr(response, "generation_time_ms") and response.generation_time_ms:
            lines.append(f"time: {response.generation_time_ms:.0f}ms")

        return "\n".join(lines)


def main() -> None:
    root = tk.Tk()
    app = ClaireDesktopApp(root, AppConfig())
    root.mainloop()


if __name__ == "__main__":
    main()
