"""
Wrapper Desktop App (no external dependencies)
==============================================
One-click UI for the Organism wrapper:
  - Uses OrganismWrapper for routing and style policy.
  - Calls OpenAI-compatible endpoints (DeepSeek/OpenRouter/Groq).
  - Supports local mock mode when no API key is available.
  - Supports automatic implicit feedback so the wrapper learns from normal chat flow.
"""

import json
import math
import os
import re
import sqlite3
import threading
import time
import html
import tkinter as tk
import base64
import mimetypes
import tempfile
import zipfile
import shutil
import atexit
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from tkinter import filedialog, messagebox, scrolledtext, ttk
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import numpy as np

from organism_wrapper import (
    AUGMENT,
    CONTEXT,
    FRAMING,
    GATE,
    MEMORY,
    POSTPROCESS,
    OrganismWrapper,
)


STRATEGY_MAP = {
    "framing": FRAMING,
    "context": CONTEXT,
    "augment": AUGMENT,
    "gate": GATE,
    "postprocess": POSTPROCESS,
    "memory": MEMORY,
}

FIELD_LOG_GUIDED_QUESTIONS = {
    1: "(A)(ii) How did the teacher effectively communicate the goals, expectations and lesson objectives?",
    2: "(A)iii What real world experiences did the teacher incorporate to connect to the lesson objectives and content?",
    3: "(B)(ii) What types of instructional strategies did the teacher utilize to ensure that the content was accessible to all students?",
    4: "(C)(iii) How did the teacher integrate oral, written, graphic, kinesthetic, and/or tactile methods for teaching the lesson objectives?",
    5: "(D)(ii) How did the teacher validate students' comments and questions?",
    6: "(A)(ii) What evidence did you observe that indicates that the teacher has created a community of respectful learners in an inclusive environment?",
    7: "(C)(iii) What types of adjustments did the teacher make in order to support the learning needs of each student?",
    8: "(A)(iii) What new approaches and/or methods of instructional delivery did you observe that demonstrates that the teacher is keeping current?",
    9: "(C)(ii) How did the teacher make connections across disciplines, subjects, and students' real world experiences?",
    10: "(B)(i) How was the physical classroom set up to be flexible and accommodate individual learning needs of students?",
    11: "(C)(i) What behavior management systems were established to maintain an environment where all students can learn effectively?",
    12: "(D)(ii) How did the teacher maximize instructional time, including managing transitions?",
    13: "(D)(iii) How did the teacher manage and facilitate groupings to maximize participation?",
    14: "(A)(ii) What varied types of learning assessments did the teacher implement to accommodate students' individual needs, linguistic differences, and background knowledge?",
    15: "(B)(ii) What evidence did you observe that demonstrates that the teacher involves all students in self-assessment?",
    16: "(B)(ii) What evidence did you note indicating that the teacher actively participate in professional learning communities?",
    17: "(C)(1) While observing, how did the teacher communicate the mission, vision and goals of the school to students?",
    18: "(D)(iii) During your observation, how did the teacher serve as an advocate for the students and focus on their needs and concerns?",
}


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


class WrapperDesktopApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Organism Wrapper Console")
        self.root.geometry("1080x760")

        self.wrapper = OrganismWrapper()  # deploy-safe defaults are inside class
        self.rng = np.random.RandomState(int(time.time()) % 2_000_000_000)
        self.turn = 0
        self.last_decisions = None
        self.last_route = "L1"
        self.last_response = ""
        self.last_user_prompt = ""
        self.attached_files = []
        self.feedback_events = 0
        self.awaiting_followup_feedback = False
        self._attachment_temp_dir = tempfile.mkdtemp(prefix="wrapper_attach_")
        self.last_grounding_report = ""
        self.batch_running = False
        self.batch_total = 0
        self.batch_done = 0
        self.batch_errors = 0
        self.batch_last_save = ""
        self.batch_last_error = ""
        atexit.register(self._cleanup_temp_dir)

        self._configure_style()
        self._build_ui()
        self._set_status("Ready")

    def _cleanup_temp_dir(self):
        try:
            shutil.rmtree(self._attachment_temp_dir, ignore_errors=True)
        except Exception:
            pass

    def _configure_style(self):
        self.root.configure(bg="#eef4ff")
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("TLabel", background="#eef4ff")
        style.configure("TFrame", background="#eef4ff")
        style.configure("TLabelframe", background="#eef4ff")
        style.configure("TLabelframe.Label", background="#eef4ff", foreground="#16324f")

    def _build_ui(self):
        main = ttk.Frame(self.root, padding=10)
        main.pack(fill=tk.BOTH, expand=True)

        controls = ttk.LabelFrame(main, text="Runtime", padding=8)
        controls.pack(fill=tk.X)

        ttk.Label(controls, text="Provider").grid(row=0, column=0, sticky="w")
        self.provider_var = tk.StringVar(value="openrouter")
        provider = ttk.Combobox(
            controls,
            textvariable=self.provider_var,
            values=["openrouter", "anthropic", "ollama", "deepseek", "groq", "mock"],
            state="readonly",
            width=14,
        )
        provider.grid(row=0, column=1, padx=6, pady=2, sticky="w")

        l1_default_model = os.getenv("WRAPPER_MODEL_L1", "meta-llama/llama-3.1-70b-instruct:free")
        l2_default_model = os.getenv("WRAPPER_MODEL_L2", "deepseek/deepseek-r1:free")

        ttk.Label(controls, text="L1 model").grid(row=0, column=2, sticky="w")
        self.l1_model_var = tk.StringVar(value=l1_default_model)
        ttk.Entry(controls, textvariable=self.l1_model_var, width=42).grid(
            row=0, column=3, padx=6, pady=2, sticky="ew"
        )

        ttk.Label(controls, text="L2/L3 model").grid(row=1, column=2, sticky="w")
        self.l23_model_var = tk.StringVar(value=l2_default_model)
        ttk.Entry(controls, textvariable=self.l23_model_var, width=42).grid(
            row=1, column=3, padx=6, pady=2, sticky="ew"
        )

        ttk.Label(controls, text="Temperature").grid(row=1, column=0, sticky="w")
        self.temp_var = tk.DoubleVar(value=0.35)
        ttk.Spinbox(
            controls,
            from_=0.0,
            to=1.2,
            increment=0.05,
            textvariable=self.temp_var,
            width=8,
        ).grid(row=1, column=1, padx=6, pady=2, sticky="w")

        controls.columnconfigure(3, weight=1)

        route_frame = ttk.LabelFrame(main, text="Wrapper State", padding=8)
        route_frame.pack(fill=tk.X, pady=(8, 0))

        self.route_var = tk.StringVar(value="Route: L1")
        ttk.Label(route_frame, textvariable=self.route_var, font=("Segoe UI", 11, "bold")).pack(
            side=tk.LEFT
        )
        self.disagreement_var = tk.StringVar(value="Disagreement: 0.00")
        ttk.Label(route_frame, textvariable=self.disagreement_var).pack(side=tk.LEFT, padx=16)
        self.margin_var = tk.StringVar(value="Avg margin: 0.00")
        ttk.Label(route_frame, textvariable=self.margin_var).pack(side=tk.LEFT, padx=16)
        self.turn_var = tk.StringVar(value="Turn: 0")
        ttk.Label(route_frame, textvariable=self.turn_var).pack(side=tk.RIGHT)
        self.batch_progress_var = tk.StringVar(value="Batch: idle")
        ttk.Label(route_frame, textvariable=self.batch_progress_var).pack(side=tk.RIGHT, padx=16)

        prompt_frame = ttk.LabelFrame(main, text="Input", padding=8)
        prompt_frame.pack(fill=tk.BOTH, expand=False, pady=(8, 0))

        self.prompt_text = scrolledtext.ScrolledText(prompt_frame, height=8, wrap=tk.WORD)
        self.prompt_text.pack(fill=tk.BOTH, expand=True)

        btn_row = ttk.Frame(prompt_frame)
        btn_row.pack(fill=tk.X, pady=(6, 0))
        ttk.Button(btn_row, text="Send", command=self.on_generate).pack(side=tk.LEFT)
        ttk.Button(btn_row, text="Attach File(s)", command=self.on_attach_images).pack(side=tk.LEFT, padx=6)
        ttk.Button(btn_row, text="Clear Attachments", command=self.on_clear_images).pack(side=tk.LEFT, padx=6)
        ttk.Button(btn_row, text="Clear Chat", command=self.on_clear).pack(side=tk.LEFT, padx=6)
        ttk.Button(btn_row, text="Save Session", command=self.on_save_session).pack(side=tk.LEFT, padx=6)
        ttk.Button(btn_row, text="Load Session", command=self.on_load_session).pack(side=tk.LEFT, padx=6)
        ttk.Button(btn_row, text="Save Last Doc", command=self.on_save_last_document).pack(side=tk.LEFT, padx=6)

        batch_row = ttk.Frame(prompt_frame)
        batch_row.pack(fill=tk.X, pady=(6, 0))
        ttk.Label(batch_row, text="Batch count").pack(side=tk.LEFT)
        self.batch_count_var = tk.IntVar(value=int(os.getenv("WRAPPER_BATCH_COUNT", "50")))
        ttk.Spinbox(
            batch_row,
            from_=1,
            to=200,
            textvariable=self.batch_count_var,
            width=6,
        ).pack(side=tk.LEFT, padx=6)
        ttk.Label(batch_row, text="Prefix").pack(side=tk.LEFT)
        self.batch_prefix_var = tk.StringVar(value=os.getenv("WRAPPER_DOC_PREFIX", "essay"))
        ttk.Entry(batch_row, textvariable=self.batch_prefix_var, width=18).pack(side=tk.LEFT, padx=6)
        ttk.Button(batch_row, text="Generate Batch Docs", command=self.on_generate_batch_documents).pack(
            side=tk.LEFT, padx=6
        )

        self.image_var = tk.StringVar(value="Attachments: none")
        ttk.Label(prompt_frame, textvariable=self.image_var).pack(anchor="w", pady=(6, 0))

        output_frame = ttk.LabelFrame(main, text="Chat", padding=8)
        output_frame.pack(fill=tk.BOTH, expand=True, pady=(8, 0))

        self.output_text = scrolledtext.ScrolledText(output_frame, height=16, wrap=tk.WORD)
        self.output_text.pack(fill=tk.BOTH, expand=True)
        self.output_text.configure(bg="#f8fbff", relief=tk.FLAT)
        self.output_text.tag_configure("role_user", foreground="#0f172a", font=("Segoe UI", 10, "bold"))
        self.output_text.tag_configure("role_assistant", foreground="#1d4ed8", font=("Segoe UI", 10, "bold"))
        self.output_text.tag_configure("meta", foreground="#64748b", font=("Segoe UI", 9, "italic"))
        self.output_text.tag_configure("content", foreground="#111827", font=("Segoe UI", 10))

        feedback_row = ttk.Frame(output_frame)
        feedback_row.pack(fill=tk.X, pady=(8, 0))
        ttk.Label(feedback_row, text="Feedback:").pack(side=tk.LEFT)
        self.auto_feedback_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            feedback_row,
            text="Auto",
            variable=self.auto_feedback_var,
        ).pack(side=tk.LEFT, padx=6)
        ttk.Button(feedback_row, text="Good", command=lambda: self.on_feedback(+1.0)).pack(
            side=tk.LEFT, padx=6
        )
        ttk.Button(feedback_row, text="Bad", command=lambda: self.on_feedback(-0.3)).pack(
            side=tk.LEFT, padx=6
        )
        ttk.Button(feedback_row, text="Neutral", command=lambda: self.on_feedback(0.0)).pack(
            side=tk.LEFT, padx=6
        )

        self.status_var = tk.StringVar(value="")
        ttk.Label(main, textvariable=self.status_var, foreground="#2d6a4f").pack(
            anchor="w", pady=(8, 0)
        )

    def _set_status(self, msg):
        self.status_var.set(msg)

    def _set_batch_progress(self, msg):
        self.batch_progress_var.set(msg)

    def _append_chat(self, role, content, route=None, image_count=0):
        self.output_text.insert(tk.END, "\n")
        if role == "user":
            self.output_text.insert(tk.END, "You\n", "role_user")
        else:
            self.output_text.insert(tk.END, "Assistant\n", "role_assistant")
        if route:
            self.output_text.insert(tk.END, f"Route: {route}\n", "meta")
        if image_count:
            self.output_text.insert(tk.END, f"Images: {image_count}\n", "meta")
        self.output_text.insert(tk.END, content.strip() + "\n", "content")
        self.output_text.see(tk.END)

    def _guess_media_type(self, path):
        media_type, _ = mimetypes.guess_type(path)
        return media_type or "application/octet-stream"

    def _encode_image_b64(self, path):
        with open(path, "rb") as f:
            return base64.b64encode(f.read()).decode("ascii")

    def _openai_image_part(self, path):
        media_type = self._guess_media_type(path)
        b64 = self._encode_image_b64(path)
        return {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{b64}"}}

    def _anthropic_image_part(self, path):
        media_type = self._guess_media_type(path)
        b64 = self._encode_image_b64(path)
        return {
            "type": "image",
            "source": {"type": "base64", "media_type": media_type, "data": b64},
        }

    def on_attach_images(self):
        paths = filedialog.askopenfilenames(
            title="Select files",
            filetypes=[
                (
                    "Supported",
                    "*.png;*.jpg;*.jpeg;*.webp;*.gif;*.bmp;*.docx;*.xlsx;*.txt;*.md;*.csv;*.json;*.db;*.sqlite;*.sqlite3",
                ),
                ("Images", "*.png;*.jpg;*.jpeg;*.webp;*.gif;*.bmp"),
                ("Office", "*.docx;*.xlsx"),
                ("Text", "*.txt;*.md;*.csv;*.json"),
                ("SQLite", "*.db;*.sqlite;*.sqlite3"),
                ("All files", "*.*"),
            ],
        )
        if not paths:
            return
        for path in paths:
            if path not in self.attached_files:
                self.attached_files.append(path)
        self.image_var.set("Attachments: " + ", ".join(os.path.basename(p) for p in self.attached_files))
        self._set_status(f"Attached {len(self.attached_files)} file(s)")

    def on_clear_images(self):
        self.attached_files = []
        self.image_var.set("Attachments: none")
        self._set_status("Attachments cleared")

    def _is_image_file(self, path):
        media_type = self._guess_media_type(path).lower()
        if media_type.startswith("image/"):
            return True
        ext = os.path.splitext(path)[1].lower()
        return ext in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}

    def _safe_read_text(self, path, max_chars):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                return f.read(max_chars)
        except Exception:
            return ""

    def _text_word_paragraph_stats(self, text):
        words = len(re.findall(r"\b\w+\b", text or ""))
        paragraphs = len([p for p in re.split(r"\n\s*\n", text or "") if p.strip()])
        return words, max(1, paragraphs) if words > 0 else 0

    def _derive_style_profile(self, texts):
        pairs = [self._text_word_paragraph_stats(t) for t in texts if (t or "").strip()]
        if not pairs:
            return {
                "word_range": (350, 700),
                "paragraph_range": (4, 8),
                "avg_words": 500,
                "avg_paragraphs": 6,
            }

        words = [w for w, _ in pairs if w > 0]
        paragraphs = [p for _, p in pairs if p > 0]
        avg_words = int(sum(words) / max(1, len(words)))
        avg_paragraphs = int(sum(paragraphs) / max(1, len(paragraphs)))
        w_lo = max(120, int(min(words) * 0.9))
        w_hi = max(w_lo + 80, int(max(words) * 1.1))
        p_lo = max(2, int(min(paragraphs)))
        p_hi = max(p_lo + 1, int(max(paragraphs) + 1))
        return {
            "word_range": (w_lo, w_hi),
            "paragraph_range": (p_lo, p_hi),
            "avg_words": avg_words,
            "avg_paragraphs": avg_paragraphs,
        }

    def _extract_grounded_facts(self, text, max_items=24):
        lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
        key_fields = [
            "name",
            "date",
            "time start",
            "time end",
            "video website",
            "title of video",
            "teacher",
            "class",
            "school",
            "classroom",
            "standard",
        ]
        facts = []
        for line in lines:
            low = line.lower()
            if ":" in line and any(k in low for k in key_fields):
                facts.append(line)
                if len(facts) >= max_items:
                    break
        return facts

    def _fact_value(self, facts, key):
        key_l = key.lower().strip()
        for item in facts or []:
            if ":" not in item:
                continue
            k, v = item.split(":", 1)
            if k.strip().lower() == key_l:
                return v.strip()
        return ""

    def _extract_titled_names(self, text):
        return set(re.findall(r"\b(?:Mr|Mrs|Ms|Dr)\.\s+[A-Z][a-zA-Z'-]+\b", text or ""))

    def _cleanup_model_output(self, text, user_prompt=""):
        out = text or ""
        prompt = (user_prompt or "").strip()
        if prompt and out.strip().lower().startswith(prompt.lower()):
            out = out.strip()[len(prompt) :].lstrip()

        # Remove common chat transcript labels if they leak into model output.
        out = re.sub(r"^\s*You\s*$", "", out, flags=re.IGNORECASE | re.MULTILINE)
        out = re.sub(r"^\s*User\s*$", "", out, flags=re.IGNORECASE | re.MULTILINE)
        out = re.sub(r"^\s*Assistant\s*$", "", out, flags=re.IGNORECASE | re.MULTILINE)
        out = re.sub(r"^\s*Route:\s*L[123]\s*$", "", out, flags=re.IGNORECASE | re.MULTILINE)
        out = re.sub(
            r"Please note that this is just a sample essay,?.*?$",
            "",
            out,
            flags=re.IGNORECASE | re.MULTILINE,
        )
        out = re.sub(r"\n{3,}", "\n\n", out).strip()
        return out

    def _enforce_na_fields(self, text):
        required = [
            "Name",
            "Date",
            "Time Start",
            "Time End",
            "Video Website",
            "Title of Video",
            "Teacher 1",
            "Teacher 2",
            "Teacher 3",
            "Teacher 4",
            "Teacher 5",
        ]
        out = text or ""
        for key in required:
            pattern = rf"(\*{{0,2}}{re.escape(key)}\*{{0,2}}\s*:\s*)(.*)$"
            m = re.search(pattern, out, flags=re.IGNORECASE | re.MULTILINE)
            if m and not m.group(2).strip():
                out = re.sub(pattern, r"\1N/A", out, flags=re.IGNORECASE | re.MULTILINE)
            elif not m:
                out = f"{key}: N/A\n" + out
        return out

    def _hybrid_template_enabled(self):
        return os.getenv("WRAPPER_HYBRID_TEMPLATE", "1").strip() != "0"

    def _fact_map(self, grounding):
        out = {}
        for item in (grounding or {}).get("facts", []):
            if ":" not in item:
                continue
            k, v = item.split(":", 1)
            k = k.strip().lower()
            if k and k not in out and v.strip():
                out[k] = v.strip()
        return out

    def _record_fact_lines(self, record):
        rec = record or {}
        ordered = [
            ("name", rec.get("name", "")),
            ("date", rec.get("date", "")),
            ("time start", rec.get("time", "")),
            ("time end", rec.get("time_end", "") or rec.get("time", "")),
            ("title of video", rec.get("class_or_video", "")),
            ("class or video", rec.get("class_or_video", "")),
            ("campus", rec.get("campus", "")),
            ("district", rec.get("district", "")),
            ("grade level", rec.get("grade_level", "")),
            ("content teacher", rec.get("content_teacher", "")),
            ("best practices", rec.get("best_practices", "")),
            ("written reflection", rec.get("written_reflection", "")),
        ]
        facts = []
        for k, v in ordered:
            val = str(v or "").strip()
            if val:
                facts.append(f"{k}: {val}")
        return facts

    def _extract_section(self, text, start_marker, end_markers):
        src = text or ""
        m = re.search(rf"(?im)^\s*{re.escape(start_marker)}\s*$", src)
        if not m:
            return ""
        body = src[m.end() :]
        end_idx = len(body)
        for em in end_markers:
            mm = re.search(rf"(?im)^\s*{re.escape(em)}\s*$", body)
            if mm:
                end_idx = min(end_idx, mm.start())
        return body[:end_idx].strip()

    def _split_paragraphs(self, text):
        blocks = [b.strip() for b in re.split(r"\n\s*\n", text or "") if b.strip()]
        return [b for b in blocks if self._word_count(b) >= 25]

    def _tf_cosine_similarity(self, a, b):
        ta = re.findall(r"\b[a-z]{3,}\b", (a or "").lower())
        tb = re.findall(r"\b[a-z]{3,}\b", (b or "").lower())
        if not ta or not tb:
            return 0.0
        ca = Counter(ta)
        cb = Counter(tb)
        shared = set(ca).intersection(cb)
        dot = float(sum(ca[t] * cb[t] for t in shared))
        na = math.sqrt(sum(v * v for v in ca.values()))
        nb = math.sqrt(sum(v * v for v in cb.values()))
        if na <= 0 or nb <= 0:
            return 0.0
        return float(dot / (na * nb))

    def _report_core_text(self, text):
        src = (text or "").strip()
        if not src:
            return ""
        best = self._extract_section(
            src,
            "Best Practices Noted:",
            ["Written Reflections for Guided Questions:", "Guided Questions:"],
        )
        reflections = self._extract_section(
            src,
            "Written Reflections for Guided Questions:",
            ["Guided Questions:"],
        )
        answers = self._extract_guided_answers(src)
        answer_blob = " ".join(answers.get(i, "") for i in range(1, 19))
        return "\n".join([best.strip(), reflections.strip(), answer_blob.strip()]).strip()

    def _max_similarity_to_recent(self, candidate_text, recent_texts):
        if not recent_texts:
            return 0.0
        c_core = self._report_core_text(candidate_text)
        if not c_core:
            return 0.0
        sims = [self._tf_cosine_similarity(c_core, self._report_core_text(t)) for t in recent_texts]
        return max(sims) if sims else 0.0

    def _build_header_from_grounding(self, grounding):
        fm = self._fact_map(grounding)
        rec = (grounding or {}).get("record", {}) or {}
        # Prefer explicit record fields for xlsx-driven runs; then extracted facts.
        def pick(*keys, default="N/A"):
            for k in keys:
                v = rec.get(k.lower().replace(" ", "_"), "")
                if v:
                    return v
            for k in keys:
                v = fm.get(k.lower(), "")
                if v:
                    return v
            return default

        def split_date_time(val):
            raw = (val or "").strip()
            if not raw:
                return "", ""
            # Handles lines like: "November 26, 2025 Time Start: 4:33 pm"
            m = re.search(r"(?i)\btime\s*start\s*:\s*(.+)$", raw)
            if m:
                return raw[: m.start()].strip(" -|"), m.group(1).strip()
            return raw, ""

        content_teacher = pick("content teacher", default="")
        date_raw = pick("date")
        date_only, embedded_start = split_date_time(date_raw)
        time_start = pick("time start", "time")
        if embedded_start and (not time_start or time_start == "N/A"):
            time_start = embedded_start
        return {
            "Name": pick("name", default=os.getenv("WRAPPER_DEFAULT_NAME", "N/A").strip() or "N/A"),
            "Date": date_only or "N/A",
            "Time Start": time_start,
            "Time End": pick("time end", "time"),
            "Video Website": pick("video website", default="www.texastlaconline.org"),
            "Title of Video": pick("title of video", "class or video", default="N/A"),
            "Teacher 1": pick("teacher 1", default=content_teacher or "N/A"),
            "Teacher 2": pick("teacher 2"),
            "Teacher 3": pick("teacher 3"),
            "Teacher 4": pick("teacher 4"),
            "Teacher 5": pick("teacher 5"),
        }

    def _best_practices_fallback(self, grounding):
        rec = (grounding or {}).get("record", {}) or {}
        bp = (rec.get("best_practices") or "").strip()
        if bp:
            return bp
        facts = (grounding or {}).get("facts", [])
        standards = [f for f in facts if f.lower().startswith("standard ")]
        if standards:
            return standards[0]
        return (
            "The teacher used clear directions, proactive scanning, and consistent transitions to maintain engagement "
            "and support a safe, focused learning environment."
        )

    def _anchor_terms(self, grounding):
        rec = (grounding or {}).get("record", {}) or {}
        record_terms = []
        for key in ("content_teacher", "campus", "district", "best_practices", "time", "grade_level"):
            val = str(rec.get(key, "") or "").strip()
            if val:
                record_terms.append(val)

        title = (
            self._fact_value((grounding or {}).get("facts", []), "title of video")
            or rec.get("class_or_video", "")
        )
        title_l = (title or "").lower()
        generic_titles = {"class", "lesson", "video", "n/a", ""}
        if title_l in generic_titles:
            title = ""
        if "what to do" in title_l or "planning" in title_l:
            return [
                "What To Do",
                "Planning & Delivering Directions",
                "step-by-step",
                "clear directions",
            ]
        if "radar" in title_l or "be seen looking" in title_l:
            return [
                "Radar",
                "Swivel",
                "Invisible Column",
                "Disco Finger",
                "Politician",
                "Quarterback",
            ]

        known = [
            "Radar",
            "Swivel",
            "Invisible Column",
            "Disco Finger",
            "Politician",
            "Quarterback",
            "What To Do",
            "Planning and Delivering Directions",
            "Planning & Delivering Directions",
            "Be Seen Looking",
        ]
        corpus = []
        corpus.extend((grounding or {}).get("facts", []))
        for k in ("best_practices", "written_reflection", "class_or_video", "content_teacher"):
            if rec.get(k):
                corpus.append(str(rec.get(k)))
        text_blob = " ".join(corpus)
        found = [k for k in known if re.search(rf"\b{re.escape(k)}\b", text_blob, flags=re.IGNORECASE)]
        if found:
            return record_terms + found
        title = self._fact_value((grounding or {}).get("facts", []), "title of video")
        if title:
            t_l = title.strip().lower()
            if t_l and t_l not in generic_titles:
                return record_terms + [title]
        if record_terms:
            return record_terms
        return ["proactive monitoring"]

    def _is_generic_answer(self, text):
        t = (text or "").strip().lower()
        generic_markers = [
            "the teacher used technology",
            "promoted engagement",
            "supported all learners",
            "created a positive environment",
            "effective teaching practices",
            "instructional strategies",
        ]
        short = self._word_count(t) < 16
        marker_hit = any(m in t for m in generic_markers)
        return short or marker_hit

    def _is_offtopic_for_question(self, answer, q_num):
        t = (answer or "").strip().lower()
        patterns = {
            13: ["did not use technology", "technology to support instruction"],
            17: ["did not use data", "data to inform instruction"],
            18: ["did not reflect on the lesson", "identify areas for improvement"],
        }
        return any(p in t for p in patterns.get(q_num, []))

    def _sanitize_answer_text(self, text):
        ans = (text or "").strip()
        # Remove clipped tails that appear from compressed fact snippets.
        ans = re.sub(r"\s+must be explici\.\s*$", "", ans, flags=re.IGNORECASE)
        ans = re.sub(r"\s+This aligns with observed best practice:\s*Standard 1:.*$", "", ans, flags=re.IGNORECASE)
        ans = re.sub(r"\s{2,}", " ", ans).strip()
        return ans

    def _is_weak_guided_answer(self, answer, q_num):
        t = (answer or "").strip().lower()
        weak_markers = [
            "this is evidenced by class in the observed lesson",
            "there is no evidence",
            "not provided",
            "not specified",
            "difficult to assess",
            "it can be inferred",
            "although the specific",
        ]
        if any(m in t for m in weak_markers):
            return True
        # High-risk questions where we reject meta/generic responses aggressively.
        strict_qs = {1, 2, 13, 16, 18}
        if q_num in strict_qs:
            if self._word_count(t) < 18:
                return True
            generic_hits = [
                "effective teacher",
                "positive environment",
                "class was observed",
                "the observation took place",
            ]
            if any(g in t for g in generic_hits):
                return True
        return False

    def _has_anchor(self, text, anchors):
        t = text or ""
        return any(re.search(rf"\b{re.escape(a)}\b", t, flags=re.IGNORECASE) for a in anchors if a)

    def _ground_answer(self, answer, q_num, grounding):
        anchors = self._anchor_terms(grounding)
        ans = self._sanitize_answer_text(answer or "")
        if (not ans) or ans.upper() == "N/A":
            ans = self._question_fallback_answer(q_num, grounding)

        if self._is_generic_answer(ans) and not self._has_anchor(ans, anchors):
            ans = self._question_fallback_answer(q_num, grounding)

        if self._is_offtopic_for_question(ans, q_num):
            ans = self._question_fallback_answer(q_num, grounding)

        if self._is_weak_guided_answer(ans, q_num):
            ans = self._question_fallback_answer(q_num, grounding)

        if anchors and not self._has_anchor(ans, anchors):
            ans += f" This is evidenced by {anchors[0]} in the observed lesson."
        return ans

    def _render_hybrid_field_log(self, generated_text, grounding):
        cleaned = self._cleanup_model_output(generated_text or "", user_prompt=self.last_user_prompt)
        header = self._build_header_from_grounding(grounding)

        best = self._extract_section(
            cleaned,
            "Best Practices Noted:",
            ["Written Reflections for Guided Questions:", "Guided Questions:"],
        ).strip()
        if not best:
            best = self._best_practices_fallback(grounding)

        reflections = self._extract_section(
            cleaned,
            "Written Reflections for Guided Questions:",
            ["Guided Questions:"],
        )
        reflection_blocks = self._split_paragraphs(reflections)
        if len(reflection_blocks) < 3:
            needed = 3 - len(reflection_blocks)
            reflection_blocks.extend(self._reflection_fallback_paragraphs(grounding)[:needed])
        if len(reflection_blocks) > 4:
            reflection_blocks = reflection_blocks[:4]

        answers = self._extract_guided_answers(cleaned)
        guided_lines = []
        for q_num in range(1, 19):
            prompt = FIELD_LOG_GUIDED_QUESTIONS[q_num]
            ans = self._ground_answer((answers.get(q_num, "") or "").strip(), q_num, grounding)
            guided_lines.append(f"{q_num}. {prompt}")
            guided_lines.append(ans)
            guided_lines.append("")

        lines = [
            "Field-Based Experience Log",
            "",
            f"Name: {header['Name']}",
            f"Date: {header['Date']}",
            f"Time Start: {header['Time Start']}",
            f"Time End: {header['Time End']}",
            "",
            f"Video Website: {header['Video Website']}",
            f"Title of Video: {header['Title of Video']}",
            "",
            f"Teacher 1: {header['Teacher 1']}",
            f"Teacher 2: {header['Teacher 2']}",
            f"Teacher 3: {header['Teacher 3']}",
            f"Teacher 4: {header['Teacher 4']}",
            f"Teacher 5: {header['Teacher 5']}",
            "",
            "Best Practices Noted:",
            "",
            best,
            "",
            "Written Reflections for Guided Questions:",
            "",
            "\n\n".join(reflection_blocks),
            "",
            "Guided Questions:",
            "",
            "\n".join(guided_lines).strip(),
        ]
        return "\n".join(lines).strip()

    def _question_fallback_answer(self, q_num, grounding):
        rec = (grounding or {}).get("record", {}) or {}
        facts = (grounding or {}).get("facts", [])
        title = (
            rec.get("class_or_video")
            or self._fact_value(facts, "title of video")
            or "the observed lesson"
        )
        school = (
            rec.get("campus")
            or self._fact_value(facts, "school")
            or self._fact_value(facts, "campus")
            or "the observed classroom context"
        )
        bp = (rec.get("best_practices") or "").strip()
        bp_hint = re.sub(r"\s+", " ", bp)[:140] if bp else ""
        time_range = (rec.get("time") or "").strip()
        grade = (rec.get("grade_level") or "").strip()
        teacher = (rec.get("content_teacher") or "").strip() or "the teacher"
        templates = {
            1: (
                f"In {title}, {teacher} communicated goals and expectations through clear directions, "
                "modeled procedures, and quick checks for understanding at key transition points."
            ),
            2: (
                f"{teacher} connected the lesson to real classroom routines - time management, participation norms, "
                "and accountability - so students could apply the objective to everyday school situations."
            ),
            3: f"The teacher used step-by-step modeling, pacing cues, and repeated prompts so content remained accessible to students with different readiness levels.",
            4: f"The instruction combined oral explanations with visible modeling and movement-based participation, supporting multiple learning modalities.",
            5: f"The teacher validated student input by acknowledging responses, redirecting respectfully, and reinforcing participation with clear feedback.",
            6: f"The learning environment in {school} reflected respectful norms: predictable routines, clear expectations, and consistent teacher presence.",
            7: f"The teacher adjusted support through pacing, prompts, and targeted redirection when students needed clarification or refocus.",
            8: f"A current instructional approach was the use of proactive monitoring strategies and concise direction protocols to reduce disruption.",
            9: f"The lesson linked behavior, communication, and task completion, showing how classroom routines connect across subjects and real-world collaboration.",
            10: "The physical setup functioned flexibly by allowing teacher movement, broad visibility, and quick support for different learners.",
            11: f"Behavior systems were maintained through proactive scanning, immediate redirection, and consistent expectation reminders in {title}.",
            12: "Instructional time was maximized through efficient transitions, concise directives, and minimal interruption to lesson flow.",
            13: (
                f"{teacher} used intentional grouping moves - partner checks, brief turn-and-talks, and active circulation - "
                "to keep participation balanced and hold students accountable for contributing."
            ),
            14: "The teacher used ongoing observation and formative checks to gauge understanding and adjust support during instruction.",
            15: "Students were involved in self-assessment through behavioral and task-completion expectations that made performance visible in real time.",
            16: (
                f"Professional learning was reflected in {teacher}'s consistent routines, classroom-management precision, and "
                "use of instructional moves aligned with campus expectations."
            ),
            17: "The teacher communicated school goals by reinforcing respectful behavior, responsibility, and consistent academic expectations.",
            18: (
                f"{teacher} advocated for students by giving timely support, redirecting respectfully, and maintaining an environment "
                "where all learners could stay engaged and successful."
            ),
        }
        base = templates.get(
            q_num,
            "Based on observed instruction, the teacher used clear expectations, proactive monitoring, and supportive guidance to advance student learning.",
        )
        if bp_hint and len(base) < 230:
            base += f" This aligns with observed best practice: {bp_hint}."
        if grade and q_num in {1, 2, 13, 18} and "grade" not in base.lower():
            base += f" This was observed in the {grade} grade context."
        if time_range and q_num in {1, 2} and time_range not in base:
            base += f" The observed time window was {time_range}."
        return base

    def _reflection_fallback_paragraphs(self, grounding):
        rec = (grounding or {}).get("record", {}) or {}
        facts = (grounding or {}).get("facts", [])
        title = rec.get("class_or_video") or self._fact_value(facts, "title of video") or "the observed lesson"
        school = (
            rec.get("campus")
            or self._fact_value(facts, "school")
            or self._fact_value(facts, "campus")
            or "the observed classroom"
        )
        teacher = (
            rec.get("content_teacher")
            or self._fact_value(facts, "content teacher")
            or self._fact_value(facts, "teacher 1")
            or "the teacher"
        )
        standard_facts = [f for f in facts if f.lower().startswith("standard ")]
        bp = (rec.get("best_practices") or "").strip()
        standard_hint = (
            re.sub(r"\s+", " ", bp)[:180]
            if bp
            else (standard_facts[0] if standard_facts else "clear routines, proactive monitoring, and explicit directions")
        )

        return [
            (
                f"In {title}, {teacher} establishes a focused learning climate by making expectations visible and consistent. "
                "The strongest pattern is proactive guidance: directions are explicit, transitions are planned, and students are "
                "kept on-task through continuous teacher presence. This reduces confusion and protects instructional momentum."
            ),
            (
                f"From an instructional perspective, the lesson aligns with what we would expect in {school}: goals are communicated, "
                "procedures are modeled, and students receive immediate redirection when attention drifts. Rather than waiting for "
                "misbehavior to escalate, the teacher intervenes early with calm, low-disruption cues that preserve classroom flow."
            ),
            (
                f"A key takeaway is that classroom management and instructional clarity are functioning together, not separately. "
                f"The observed best-practice thread - {standard_hint} - supports both engagement and accountability. "
                "Students appear to understand what to do, why it matters, and how to recover quickly when they lose focus."
            ),
            (
                "Overall, this observation reinforces that effective teaching is built on repeatable systems: clear communication, "
                "active monitoring, and predictable routines. These moves create a safer and more inclusive environment, maximize "
                "learning time, and make it easier for all students to participate successfully."
            ),
        ]

    def _enforce_written_reflection_paragraphs(self, text, grounding):
        src = (text or "").strip()
        if not src:
            return src

        min_ref_paras = max(1, int(os.getenv("WRAPPER_REFLECTION_MIN_PARAS", "3")))
        max_ref_paras = max(min_ref_paras, int(os.getenv("WRAPPER_REFLECTION_MAX_PARAS", "4")))

        split_guided = re.split(r"(?im)^Guided Questions:\s*$", src, maxsplit=1)
        prefix = split_guided[0].rstrip()
        guided_tail = split_guided[1] if len(split_guided) > 1 else ""

        marker_re = re.compile(r"(?im)^Written Reflections for Guided Questions:\s*$")
        m = marker_re.search(prefix)
        if m:
            before = prefix[: m.start()].rstrip()
            after_marker = prefix[m.end() :].strip()
        else:
            before = prefix.rstrip()
            after_marker = ""

        blocks = [b.strip() for b in re.split(r"\n\s*\n", after_marker) if b.strip()]
        substantial = [b for b in blocks if self._word_count(b) >= 40]
        para_count = len(substantial)

        fallback = self._reflection_fallback_paragraphs(grounding)
        if para_count < min_ref_paras:
            need = min_ref_paras - para_count
            blocks.extend(fallback[:need])

        # Normalize to max_ref_paras substantial blocks without deleting non-substantial labels.
        normalized = []
        substantial_seen = 0
        for b in blocks:
            wc = self._word_count(b)
            if wc >= 40:
                if substantial_seen >= max_ref_paras:
                    continue
                substantial_seen += 1
            normalized.append(b)

        reflection_section = "Written Reflections for Guided Questions:\n\n" + "\n\n".join(normalized).strip()
        rebuilt_prefix = (before + "\n\n" + reflection_section).strip()
        if guided_tail:
            return rebuilt_prefix + "\n\nGuided Questions:\n" + guided_tail.lstrip()
        return rebuilt_prefix

    def _extract_guided_answers(self, text):
        answers = {}
        lines = (text or "").splitlines()
        i = 0
        while i < len(lines):
            m = re.match(r"^\s*(\d{1,2})\.\s", lines[i])
            if not m:
                i += 1
                continue
            q_num = int(m.group(1))
            i += 1
            chunk = []
            while i < len(lines) and not re.match(r"^\s*(\d{1,2})\.\s", lines[i]):
                if lines[i].strip():
                    chunk.append(lines[i].strip())
                i += 1
            answer = " ".join(chunk).strip()
            if answer:
                answers[q_num] = answer
        return answers

    def _enforce_guided_question_completeness(self, text, grounding):
        src = (text or "").strip()
        answers = self._extract_guided_answers(src)

        # Remove any existing guided section so we can rebuild it canonically.
        parts = re.split(r"(?im)^Guided Questions:\s*$", src, maxsplit=1)
        prefix = parts[0].rstrip()
        out = [prefix, "", "Guided Questions:", ""]

        for q_num in range(1, 19):
            prompt = FIELD_LOG_GUIDED_QUESTIONS[q_num]
            answer = self._ground_answer((answers.get(q_num, "") or "").strip(), q_num, grounding)
            out.append(f"{q_num}. {prompt}")
            out.append(answer)
            out.append("")

        return "\n".join(out).strip()

    def _grounding_violations(self, text, grounding):
        if not grounding:
            return []
        allowed = set(grounding.get("allowed_names", []))
        if not allowed:
            return []
        seen = self._extract_titled_names(text)
        return sorted(n for n in seen if n not in allowed)

    def _postprocess_generated_output(self, text, grounding, user_prompt=""):
        if self._hybrid_template_enabled():
            out = self._render_hybrid_field_log(text, grounding)
        else:
            out = self._cleanup_model_output(text, user_prompt=user_prompt)
        out = self._enforce_na_fields(out)
        out = self._enforce_written_reflection_paragraphs(out, grounding)
        out = self._enforce_guided_question_completeness(out, grounding)
        strict = os.getenv("WRAPPER_STRICT_GROUNDED", "1").strip() != "0"
        violations = self._grounding_violations(out, grounding)
        if strict and violations:
            for bad_name in violations:
                out = out.replace(bad_name, "N/A")
        return out, violations

    def _xml_to_text(self, xml_text):
        text = re.sub(r"</w:p>|</p>|</div>|</tr>", "\n", xml_text, flags=re.IGNORECASE)
        text = re.sub(r"<br\\s*/?>", "\n", text, flags=re.IGNORECASE)
        text = re.sub(r"<[^>]+>", " ", text)
        text = html.unescape(text)
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    def _extract_docx_text(self, path, max_chars):
        try:
            with zipfile.ZipFile(path, "r") as zf:
                if "word/document.xml" not in zf.namelist():
                    return ""
                xml_text = zf.read("word/document.xml").decode("utf-8", errors="replace")
                return self._xml_to_text(xml_text)[:max_chars]
        except Exception:
            return ""

    def _extract_xlsx_text(self, path, max_chars):
        try:
            with zipfile.ZipFile(path, "r") as zf:
                names = set(zf.namelist())
                shared = []
                if "xl/sharedStrings.xml" in names:
                    shared_xml = zf.read("xl/sharedStrings.xml").decode("utf-8", errors="replace")
                    shared = [
                        self._xml_to_text(x).strip()
                        for x in re.findall(r"<si[^>]*>(.*?)</si>", shared_xml, flags=re.S)
                    ]
                rows = []
                sheet_names = sorted(
                    n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")
                )
                for sheet in sheet_names[:3]:
                    xml_text = zf.read(sheet).decode("utf-8", errors="replace")
                    rows.append(f"[{os.path.basename(sheet)}]")
                    for cell_type, body in re.findall(
                        r'<c[^>]*?(?:t="([^"]+)")?[^>]*>(.*?)</c>',
                        xml_text,
                        flags=re.S,
                    )[:180]:
                        v_match = re.search(r"<v>(.*?)</v>", body, flags=re.S)
                        if not v_match:
                            continue
                        value = self._xml_to_text(v_match.group(1)).strip()
                        if not value:
                            continue
                        if cell_type == "s":
                            try:
                                idx = int(value)
                                value = shared[idx] if 0 <= idx < len(shared) else value
                            except Exception:
                                pass
                        rows.append(value)
                return "\n".join(rows)[:max_chars]
        except Exception:
            return ""

    def _excel_serial_to_date(self, value):
        try:
            serial = float(value)
        except Exception:
            return str(value).strip()
        # Excel's 1900 date system base (with leap-year bug compatibility)
        base = datetime(1899, 12, 30)
        try:
            dt = base + timedelta(days=serial)
            return dt.strftime("%B %d, %Y")
        except Exception:
            return str(value).strip()

    def _load_xlsx_observation_records(self, path, max_records=200):
        """
        Parse an observation workbook into structured records without external deps.
        Designed for the APowell sheet layout but resilient to minor column shifts.
        """
        records = []
        try:
            with zipfile.ZipFile(path, "r") as zf:
                names = set(zf.namelist())
                if "xl/worksheets/sheet1.xml" not in names:
                    return records

                shared = []
                if "xl/sharedStrings.xml" in names:
                    shared_xml = zf.read("xl/sharedStrings.xml").decode("utf-8", errors="replace")
                    shared = [
                        self._xml_to_text(x).strip()
                        for x in re.findall(r"<si[^>]*>(.*?)</si>", shared_xml, flags=re.S)
                    ]

                sheet_xml = zf.read("xl/worksheets/sheet1.xml").decode("utf-8", errors="replace")
                row_cells = []
                for m in re.finditer(r"<c([^>]*)>(.*?)</c>", sheet_xml, flags=re.S):
                    attrs, body = m.group(1), m.group(2)
                    rc = re.search(r'r="([A-Z]+)(\d+)"', attrs)
                    if not rc:
                        continue
                    col, row = rc.group(1), int(rc.group(2))
                    t_match = re.search(r't="([^"]+)"', attrs)
                    ctype = t_match.group(1) if t_match else ""

                    value = ""
                    v_match = re.search(r"<v>(.*?)</v>", body, flags=re.S)
                    if v_match:
                        value = self._xml_to_text(v_match.group(1)).strip()
                        if ctype == "s":
                            try:
                                idx = int(value)
                                value = shared[idx] if 0 <= idx < len(shared) else value
                            except Exception:
                                pass
                    else:
                        is_match = re.search(r"<is>(.*?)</is>", body, flags=re.S)
                        if is_match:
                            value = self._xml_to_text(is_match.group(1)).strip()

                    row_cells.append((row, col, value))

                by_row = defaultdict(dict)
                for row, col, value in row_cells:
                    by_row[row][col] = value
                rows = [(r, d) for r, d in sorted(by_row.items()) if any((v or "").strip() for v in d.values())]
                if not rows:
                    return records

                # Identify header row by expected labels.
                header_row_num = None
                header_map = {}
                expected = {
                    "date": "date",
                    "time": "time",
                    "class or video": "class_or_video",
                    "campus": "campus",
                    "district": "district",
                    "grade level": "grade_level",
                    "content teacher": "content_teacher",
                    "best practices": "best_practices",
                    "written reflection": "written_reflection",
                }
                optional = {
                    "name": "name",
                    "observer": "name",
                    "observer name": "name",
                    "candidate": "name",
                    "candidate name": "name",
                }
                for r, d in rows:
                    normalized = {c: (v or "").strip().lower() for c, v in d.items()}
                    hits = 0
                    local_map = {}
                    for col, text in normalized.items():
                        key = expected.get(text)
                        if key:
                            hits += 1
                            local_map[key] = col
                        elif text in optional:
                            local_map[optional[text]] = col
                    if hits >= 5:
                        header_row_num = r
                        header_map = local_map
                        break

                if header_row_num is None:
                    return records

                def infer_date_col():
                    if "date" in header_map:
                        return header_map["date"]
                    # APowell layout often stores date serials in column B without a "Date" header.
                    sample = []
                    for rr, dd in rows:
                        if rr <= header_row_num:
                            continue
                        val = (dd.get("B", "") or "").strip()
                        if val:
                            sample.append(val)
                        if len(sample) >= 8:
                            break
                    if not sample:
                        return ""
                    numeric_hits = 0
                    for v in sample:
                        try:
                            fv = float(v)
                            if 30000 <= fv <= 70000:
                                numeric_hits += 1
                        except Exception:
                            continue
                    return "B" if numeric_hits >= max(2, len(sample) // 2) else ""

                date_col = infer_date_col()
                current = None
                for r, d in rows:
                    if r <= header_row_num:
                        continue

                    # Extract candidate primary fields.
                    date_val = d.get(date_col, "").strip() if date_col else ""
                    time_val = d.get(header_map.get("time", ""), "").strip()
                    name_val = d.get(header_map.get("name", ""), "").strip()
                    class_val = d.get(header_map.get("class_or_video", ""), "").strip()
                    campus_val = d.get(header_map.get("campus", ""), "").strip()
                    district_val = d.get(header_map.get("district", ""), "").strip()
                    grade_val = d.get(header_map.get("grade_level", ""), "").strip()
                    teacher_val = d.get(header_map.get("content_teacher", ""), "").strip()
                    best_val = d.get(header_map.get("best_practices", ""), "").strip()
                    reflection_val = d.get(header_map.get("written_reflection", ""), "").strip()

                    row_has_anchor = bool(date_val or time_val or class_val or campus_val or district_val)
                    if row_has_anchor:
                        if len(records) >= max_records:
                            break
                        # Start a new record
                        current = {
                            "index": str(len(records) + 1),
                            "name": name_val,
                            "date": self._excel_serial_to_date(date_val) if date_val else "",
                            "time": time_val,
                            "class_or_video": class_val,
                            "campus": campus_val,
                            "district": district_val,
                            "grade_level": grade_val,
                            "content_teacher": teacher_val,
                            "best_practices": best_val,
                            "written_reflection": reflection_val,
                        }
                        records.append(current)
                        continue

                    # Continuation row: append text blocks when present.
                    if current is None:
                        continue
                    # In this sheet layout, continuation rows often carry teacher names.
                    if teacher_val:
                        anchor_teacher = (current.get("content_teacher") or "").strip().lower()
                        has_title = bool(re.search(r"\b(mr|mrs|ms|dr)\.?\b", teacher_val, flags=re.I))
                        looks_name = bool(re.search(r"[A-Za-z]", teacher_val)) and (" " in teacher_val or has_title)
                        if looks_name and anchor_teacher in {"", "math", "science", "ela", "english", "social studies"}:
                            current["content_teacher"] = teacher_val
                    if best_val:
                        current["best_practices"] = (current.get("best_practices", "") + " " + best_val).strip()
                    if reflection_val:
                        current["written_reflection"] = (
                            current.get("written_reflection", "") + " " + reflection_val
                        ).strip()

        except Exception:
            return []

        # Final cleanup and minimum viability filter.
        cleaned = []
        for rec in records:
            if not any(
                rec.get(k, "").strip()
                for k in ("date", "time", "class_or_video", "campus", "district", "best_practices")
            ):
                continue
            for key, value in list(rec.items()):
                rec[key] = re.sub(r"\s+", " ", (value or "")).strip()
            cleaned.append(rec)
            if len(cleaned) >= max_records:
                break
        return cleaned

    def _load_sqlite_observation_records(self, path, max_records=200):
        records = []
        if not path or not os.path.exists(path):
            return records
        try:
            con = sqlite3.connect(path)
            cur = con.cursor()
            rows = cur.execute(
                """
                SELECT
                    observation_no,
                    name,
                    date_iso,
                    date_raw,
                    time_range,
                    class_or_video,
                    campus,
                    district,
                    grade_level,
                    content_teacher,
                    best_practices,
                    written_reflection
                FROM observations
                ORDER BY
                    CASE
                        WHEN COALESCE(date_iso, '') = '' THEN 1
                        ELSE 0
                    END,
                    date_iso,
                    id
                LIMIT ?
                """,
                (max(1, int(max_records)),),
            ).fetchall()
        except Exception:
            try:
                con.close()
            except Exception:
                pass
            return []
        finally:
            try:
                con.close()
            except Exception:
                pass

        for idx, row in enumerate(rows, start=1):
            (
                observation_no,
                name,
                date_iso,
                date_raw,
                time_range,
                class_or_video,
                campus,
                district,
                grade_level,
                content_teacher,
                best_practices,
                written_reflection,
            ) = row
            records.append(
                {
                    "index": str(observation_no or idx),
                    "name": str(name or "").strip(),
                    "date": str(date_iso or date_raw or "").strip(),
                    "time": str(time_range or "").strip(),
                    "class_or_video": str(class_or_video or "").strip(),
                    "campus": str(campus or "").strip(),
                    "district": str(district or "").strip(),
                    "grade_level": str(grade_level or "").strip(),
                    "content_teacher": str(content_teacher or "").strip(),
                    "best_practices": str(best_practices or "").strip(),
                    "written_reflection": str(written_reflection or "").strip(),
                }
            )

        return records

    def _observation_record_prompt(self, base_prompt, rec, idx):
        return (
            f"{base_prompt}\n\n"
            "Use this observation record as the primary grounding source:\n"
            f"- Record #: {rec.get('index') or idx}\n"
            f"- Name: {rec.get('name') or 'N/A'}\n"
            f"- Date: {rec.get('date') or 'N/A'}\n"
            f"- Time: {rec.get('time') or 'N/A'}\n"
            f"- Class/Video: {rec.get('class_or_video') or 'N/A'}\n"
            f"- Campus: {rec.get('campus') or 'N/A'}\n"
            f"- District: {rec.get('district') or 'N/A'}\n"
            f"- Grade Level: {rec.get('grade_level') or 'N/A'}\n"
            f"- Content Teacher: {rec.get('content_teacher') or 'N/A'}\n"
            f"- Best Practices (raw): {rec.get('best_practices') or 'N/A'}\n"
            f"- Written Reflection (raw): {rec.get('written_reflection') or 'N/A'}\n\n"
            "Write one complete Field-Based Experience Log for this record. "
            "Answer Guided Questions 1-18 fully with grounded inference when details are sparse."
        )

    def _extract_office_images(self, path, max_images):
        out = []
        try:
            with zipfile.ZipFile(path, "r") as zf:
                members = [
                    n
                    for n in zf.namelist()
                    if n.lower().startswith(("word/media/", "xl/media/", "ppt/media/"))
                ]
                for member in members[:max_images]:
                    ext = os.path.splitext(member)[1].lower() or ".bin"
                    name = f"{self._safe_slug(os.path.basename(path), 'office')}_{len(out)+1}{ext}"
                    out_path = os.path.join(self._attachment_temp_dir, name)
                    with open(out_path, "wb") as f:
                        f.write(zf.read(member))
                    if self._is_image_file(out_path):
                        out.append(out_path)
        except Exception:
            return []
        return out

    def _attachment_limits(self):
        def _int_env(name, default):
            try:
                return max(1, int(os.getenv(name, str(default))))
            except Exception:
                return default

        return {
            "max_text_per_file": _int_env("WRAPPER_ATTACH_MAX_TEXT_CHARS", 2500),
            "max_text_total": _int_env("WRAPPER_ATTACH_MAX_TOTAL_CHARS", 8000),
            "max_images": _int_env("WRAPPER_ATTACH_MAX_IMAGES", 2),
        }

    def _prepare_attachments(self, user_text, route, attached_paths, record=None):
        limits = self._attachment_limits()
        max_text_per_file = limits["max_text_per_file"]
        max_text_total = limits["max_text_total"]
        max_images = limits["max_images"]

        images = []
        snippets = []
        source_texts = []
        facts = self._record_fact_lines(record)
        used_chars = 0
        unsupported = []
        office_images_enabled = os.getenv("WRAPPER_ATTACH_EXTRACT_OFFICE_IMAGES", "1").strip() != "0"

        for path in attached_paths:
            ext = os.path.splitext(path)[1].lower()
            label = os.path.basename(path)

            if self._is_image_file(path):
                if len(images) < max_images:
                    images.append(path)
                continue

            text = ""
            if ext == ".xlsx" and record:
                # In batch/xlsx-driven mode, avoid re-injecting the full workbook each turn.
                # The selected row is already provided in the record-grounding block.
                continue
            if ext in {".txt", ".md", ".csv", ".json"}:
                text = self._safe_read_text(path, max_text_per_file)
            elif ext == ".docx":
                text = self._extract_docx_text(path, max_text_per_file)
                if office_images_enabled and len(images) < max_images:
                    images.extend(self._extract_office_images(path, max_images - len(images)))
            elif ext == ".xlsx":
                text = self._extract_xlsx_text(path, max_text_per_file)
                if office_images_enabled and len(images) < max_images:
                    images.extend(self._extract_office_images(path, max_images - len(images)))
            else:
                unsupported.append(label)
                continue

            if not text.strip():
                continue
            remaining = max_text_total - used_chars
            if remaining <= 0:
                break
            chunk = text[:remaining]
            used_chars += len(chunk)
            source_texts.append(text)
            facts.extend(self._extract_grounded_facts(text))
            snippets.append(f"[{label}]\n{chunk.strip()}")

        # Include explicit prompt facts (e.g., xlsx record block) in grounding extraction.
        facts.extend(self._extract_grounded_facts(user_text, max_items=24))

        # Token/cost guard: avoid image-heavy prompts on L1.
        if route == "L1":
            images = []

        attachment_context = ""
        if snippets:
            attachment_context = (
                "\n\nAttachment context (compressed for token efficiency):\n"
                + "\n\n".join(snippets)
            )
        if unsupported:
            attachment_context += (
                "\n\nSkipped unsupported attachments: " + ", ".join(sorted(set(unsupported)))
            )

        if record:
            record_blob = " ".join(
                str(record.get(k, "") or "")
                for k in ("class_or_video", "best_practices", "written_reflection", "content_teacher")
            ).strip()
            if record_blob:
                source_texts = [record_blob] + source_texts

        profile = self._derive_style_profile(source_texts)
        # Preserve insertion order while de-duplicating facts; keep record facts first.
        deduped_facts = []
        seen = set()
        for f in facts:
            key = (f or "").strip().lower()
            if not key or key in seen:
                continue
            seen.add(key)
            deduped_facts.append(f.strip())
        facts = deduped_facts[:24]
        facts_block = "\n".join(f"- {f}" for f in facts) if facts else "- No reliable structured facts extracted."
        profile_block = (
            f"Reference style range - words: {profile['word_range'][0]}-{profile['word_range'][1]}, "
            f"paragraphs: {profile['paragraph_range'][0]}-{profile['paragraph_range'][1]} "
            f"(avg words ~{profile['avg_words']}, avg paragraphs ~{profile['avg_paragraphs']})."
        )
        grounding_context = (
            "\n\nGrounded facts from attachments (use these, do not invent missing values):\n"
            + facts_block
            + "\n\n"
            + profile_block
            + "\nMissing fields must be set to N/A."
        )
        merged_user_text = (user_text or "").strip() + attachment_context
        if source_texts:
            merged_user_text += grounding_context
        summary = (
            f"attachments={len(attached_paths)}, text_chars={used_chars}, "
            f"images_sent={len(images)} (route={route})"
        )
        grounding = {
            "facts": facts,
            "allowed_names": sorted(set().union(*(self._extract_titled_names(t) for t in source_texts))),
            "style_profile": profile,
            "record": record or {},
        }
        return merged_user_text, images, summary, grounding

    def _epsilon_for_turn(self):
        frac = self.turn / max(1, 500 - 1)
        return 0.4 + (0.05 - 0.4) * frac

    def _build_style_system_prompt(self, decisions, route, grounding=None):
        selected = []
        for item, action in zip(self.wrapper.get_policy_report().get("per_decision", []), decisions):
            name = item["decision"]
            strategy = STRATEGY_MAP[name][action]
            selected.append(f"- {name}: {strategy}")

        route_note = {
            "L1": "Be efficient and concise.",
            "L2": "Think carefully and verify the argument before finalizing.",
            "L3": "Use extra rigor: self-check, outline first, then final answer.",
        }.get(route, "Be clear and accurate.")

        grounding_note = ""
        if grounding and grounding.get("style_profile"):
            sp = grounding["style_profile"]
            grounding_note = (
                "\nGrounding rules:\n"
                "- Use only facts present in the provided attachment context.\n"
                "- For header fields, if value is missing, output N/A (never invent names, titles, schools, dates, or times).\n"
                "- Written Reflections for Guided Questions must include 3-4 substantial paragraphs before the guided Q&A list.\n"
                "- Guided Questions 1-18 are mandatory: every question must have a full response sentence/paragraph.\n"
                "- Do NOT answer Guided Questions with N/A. If evidence is limited, provide a cautious inference grounded in the observed practices.\n"
                f"- Target word count range: {sp['word_range'][0]}-{sp['word_range'][1]}.\n"
                f"- Target paragraph range: {sp['paragraph_range'][0]}-{sp['paragraph_range'][1]}.\n"
            )

        return (
            "You are writing in the target user's preferred style.\n"
            f"Wrapper route: {route}\n"
            f"{route_note}\n"
            "Apply these style/control decisions:\n"
            + "\n".join(selected)
            + grounding_note
            + "\nKeep output useful, concrete, and coherent."
        )

    def _coldstart_turns(self):
        try:
            return max(0, int(os.getenv("WRAPPER_COLDSTART_L1_TURNS", "8")))
        except Exception:
            return 8

    def _select_route(self, report):
        route = report.get("route", "L1")
        # Cost guard: cold start always uses L1 while the policy is untrained.
        if self.turn < self._coldstart_turns():
            return "L1"
        # Without explicit user feedback, avoid escalating straight to L3.
        if self.feedback_events == 0 and route == "L3":
            return "L2"
        return route

    def _keyword_hit(self, text, keywords):
        for kw in keywords:
            if kw in text:
                return True
        return False

    def _signals_from_reward(self, bundled_reward, user_text=""):
        text = (user_text or "").strip().lower()
        correction_markers = [
            "wrong",
            "not what i asked",
            "you missed",
            "fix",
            "rewrite",
            "redo",
            "again",
            "not this",
        ]
        correction_hint = self._keyword_hit(text, correction_markers)
        neg = bundled_reward < 0
        return {
            "engagement": 1.0 if bundled_reward > 0.2 else (0.6 if bundled_reward >= 0.0 else 0.3),
            "reask": 1.0 if (neg or correction_hint) else 0.0,
            "correction": 1.0 if (neg or correction_hint) else 0.0,
            "continued": 1.0 if bundled_reward >= -0.1 else 0.0,
        }

    def _apply_feedback(self, decisions, bundled_reward, user_text="", source="manual"):
        per_decision = [bundled_reward] * 6
        signals = self._signals_from_reward(bundled_reward, user_text=user_text)
        self.wrapper.update(decisions, per_decision, bundled_reward, signals)
        self.feedback_events += 1
        return f"{source} {bundled_reward:+.2f}"

    def _infer_feedback_from_response(self, response):
        text = (response or "").strip().lower()
        error_markers = [
            "httperror",
            "network error",
            "request failed",
            "missing api key",
            "no provider config",
        ]
        if self._keyword_hit(text, error_markers):
            return -0.3, "response_error"
        if len(text) < 60:
            return 0.0, "very_short"
        return 0.35, "usable_response"

    def _word_count(self, text):
        return len(re.findall(r"\b\w+\b", text or ""))

    def _is_essay_request(self, user_text):
        text = (user_text or "").strip().lower()
        markers = [
            "essay",
            "thesis",
            "introduction",
            "conclusion",
            "argumentative",
            "formal writing",
        ]
        return self._keyword_hit(text, markers)

    def _essay_quality_feedback(self, response, user_text):
        text = (response or "").strip()
        words = self._word_count(text)
        min_words = max(150, int(os.getenv("WRAPPER_ESSAY_MIN_WORDS", "450")))
        target_words = max(min_words, int(os.getenv("WRAPPER_ESSAY_TARGET_WORDS", "700")))

        paragraphs = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
        paragraph_count = len(paragraphs)
        sentence_count = len(re.findall(r"[.!?]+", text))
        tokens = re.findall(r"\b[a-zA-Z]{2,}\b", text.lower())
        unique_ratio = (len(set(tokens)) / len(tokens)) if tokens else 0.0

        transition_markers = [
            "however",
            "therefore",
            "moreover",
            "for example",
            "in contrast",
            "first",
            "second",
            "finally",
            "in conclusion",
            "ultimately",
        ]
        transitions = sum(1 for t in transition_markers if t in text.lower())

        score = 0.0
        if words < int(min_words * 0.6):
            score -= 0.25
        elif words < min_words:
            score -= 0.1
        elif words < target_words:
            score += 0.22
        else:
            score += 0.18

        if paragraph_count >= 4:
            score += 0.12
        elif paragraph_count >= 3:
            score += 0.04
        else:
            score -= 0.1

        if sentence_count >= 10:
            score += 0.08
        else:
            score -= 0.05

        if transitions >= 3:
            score += 0.08
        elif transitions == 0:
            score -= 0.04

        if unique_ratio < 0.28:
            score -= 0.08
        elif unique_ratio > 0.42:
            score += 0.04

        score = float(clamp(score, -0.35, 0.55))
        reason = (
            f"essay_q[w={words},p={paragraph_count},s={sentence_count},"
            f"u={unique_ratio:.2f},t={transitions}]"
        )
        return score, reason

    def _infer_feedback_auto(self, response, user_text):
        base_reward, base_reason = self._infer_feedback_from_response(response)
        if base_reward < 0:
            return base_reward, base_reason
        if self._is_essay_request(user_text):
            return self._essay_quality_feedback(response, user_text)
        return base_reward, base_reason

    def _infer_feedback_from_followup(self, user_text):
        text = (user_text or "").strip().lower()
        positive_markers = [
            "thanks",
            "thank you",
            "perfect",
            "great",
            "good",
            "nice",
            "exactly",
            "works",
            "that helps",
        ]
        negative_markers = [
            "wrong",
            "bad",
            "doesn't work",
            "doesnt work",
            "not right",
            "not what i asked",
            "you missed",
            "fix",
            "rewrite",
            "redo",
        ]
        pos = self._keyword_hit(text, positive_markers)
        neg = self._keyword_hit(text, negative_markers)
        if neg and not pos:
            return -0.25, "followup_negative", True
        if pos and not neg:
            return 0.35, "followup_positive", True
        return 0.0, "followup_neutral", False

    def _doc_output_dir(self):
        base = os.getenv("WRAPPER_DOC_OUTPUT_DIR", "").strip()
        if not base:
            base = os.path.join(os.path.dirname(__file__), "generated_docs")
        os.makedirs(base, exist_ok=True)
        return base

    def _safe_slug(self, text, fallback="essay"):
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", (text or "").strip().lower()).strip("_")
        return slug[:60] or fallback

    def _write_document(self, content, prefix, idx=None):
        output_dir = self._doc_output_dir()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = self._safe_slug(prefix, fallback="essay")
        if idx is None:
            name = f"{base}_{timestamp}.md"
        else:
            name = f"{base}_{idx:03d}_{timestamp}.md"
        path = os.path.join(output_dir, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content.strip() + "\n")
        return path

    def _provider_config(self, route):
        provider = self._provider_for_route(route)
        l1_model = os.getenv("WRAPPER_MODEL_L1", "").strip() or self.l1_model_var.get().strip()
        l2_model = os.getenv("WRAPPER_MODEL_L2", "").strip() or self.l23_model_var.get().strip()
        explicit_l3_model = os.getenv("WRAPPER_MODEL_L3", "").strip()
        l3_model = explicit_l3_model or l2_model

        if route == "L1":
            routed_model = l1_model
        elif route == "L3":
            routed_model = l3_model
        else:
            routed_model = l2_model

        if provider == "anthropic" and route == "L3" and not explicit_l3_model:
            routed_model = "claude-3-5-sonnet-latest"

        if provider == "deepseek":
            return {
                "provider": provider,
                "url": "https://api.deepseek.com/chat/completions",
                "key_env": "DEEPSEEK_API_KEY",
                "model": "deepseek-chat" if route == "L1" else "deepseek-reasoner",
                "extra_headers": {},
            }
        if provider == "groq":
            return {
                "provider": provider,
                "url": "https://api.groq.com/openai/v1/chat/completions",
                "key_env": "GROQ_API_KEY",
                "model": routed_model,
                "extra_headers": {},
            }
        if provider == "anthropic":
            return {
                "provider": provider,
                "url": "https://api.anthropic.com/v1/messages",
                "key_env": "ANTHROPIC_API_KEY",
                "model": routed_model,
                "extra_headers": {
                    "anthropic-version": "2023-06-01",
                },
            }
        if provider == "ollama":
            base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
            return {
                "provider": provider,
                "url": f"{base_url}/api/chat",
                "key_env": "",
                "model": routed_model,
                "extra_headers": {},
            }
        # Default: OpenRouter
        if provider == "openrouter":
            return {
                "provider": provider,
                "url": "https://openrouter.ai/api/v1/chat/completions",
                "key_env": "OPENROUTER_API_KEY",
                "model": routed_model,
                "extra_headers": {
                    "HTTP-Referer": "http://localhost",
                    "X-Title": "Organism Wrapper Console",
                },
            }
        return None

    def _provider_for_route(self, route):
        key_map = {
            "L1": "WRAPPER_PROVIDER_L1",
            "L2": "WRAPPER_PROVIDER_L2",
            "L3": "WRAPPER_PROVIDER_L3",
        }
        override_key = key_map.get(route)
        if override_key:
            override = os.getenv(override_key, "").strip().lower()
            if override:
                return override
        return self.provider_var.get().strip().lower()

    def _openrouter_fallback_models(self, primary_model):
        # Ordered retries for transient OpenRouter model availability gaps.
        fallbacks = [primary_model]
        if primary_model.endswith(":free"):
            paid_variant = primary_model[: -len(":free")]
            if paid_variant and paid_variant not in fallbacks:
                fallbacks.append(paid_variant)

        env_fallbacks = os.getenv("WRAPPER_OPENROUTER_FALLBACKS", "")
        for item in env_fallbacks.split(","):
            model_id = item.strip()
            if model_id and model_id not in fallbacks:
                fallbacks.append(model_id)
        return fallbacks

    def _anthropic_fallback_models(self, primary_model):
        # Try requested model first, then env overrides, then common Claude IDs.
        fallbacks = [primary_model]
        env_fallbacks = os.getenv("WRAPPER_ANTHROPIC_FALLBACKS", "")
        for item in env_fallbacks.split(","):
            model_id = item.strip()
            if model_id and model_id not in fallbacks:
                fallbacks.append(model_id)

        common_ids = [
            "claude-sonnet-4-20250514",
            "claude-3-7-sonnet-20250219",
            "claude-3-5-sonnet-20241022",
            "claude-3-5-haiku-20241022",
        ]
        for model_id in common_ids:
            if model_id not in fallbacks:
                fallbacks.append(model_id)
        return fallbacks

    def _call_model(self, user_text, route, decisions, image_paths=None, grounding=None):
        image_paths = image_paths or []
        if self._provider_for_route(route) == "mock":
            return (
                "[MOCK MODE]\n"
                f"Route {route} selected.\n"
                "This is a local placeholder response. Configure a provider and API key to call a real model."
            )

        cfg = self._provider_config(route)
        if cfg is None:
            return "No provider config available."

        provider_name = cfg.get("provider", self._provider_for_route(route))
        key_env = cfg.get("key_env", "")
        api_key = os.getenv(key_env, "").strip() if key_env else ""
        if key_env and not api_key:
            return f"Missing API key: set {cfg['key_env']} in your environment."

        system_prompt = self._build_style_system_prompt(decisions, route, grounding=grounding)
        temperature = clamp(float(self.temp_var.get()), 0.0, 1.2)
        if provider_name == "anthropic":
            headers = {
                "x-api-key": api_key,
                "Content-Type": "application/json",
            }
            headers.update(cfg["extra_headers"])
            user_content = [{"type": "text", "text": user_text}]
            for path in image_paths:
                try:
                    user_content.append(self._anthropic_image_part(path))
                except Exception:
                    continue
            models_to_try = self._anthropic_fallback_models(cfg["model"])
            last_http_error = ""
            for model_id in models_to_try:
                payload = {
                    "model": model_id,
                    "max_tokens": int(os.getenv("WRAPPER_MAX_OUTPUT_TOKENS", "1200")),
                    "temperature": temperature,
                    "system": system_prompt,
                    "messages": [{"role": "user", "content": user_content}],
                }
                req = Request(
                    cfg["url"],
                    data=json.dumps(payload).encode("utf-8"),
                    headers=headers,
                    method="POST",
                )
                try:
                    with urlopen(req, timeout=120) as resp:
                        raw = resp.read().decode("utf-8")
                    data = json.loads(raw)
                    parts = data.get("content", [])
                    text_parts = [p.get("text", "") for p in parts if isinstance(p, dict)]
                    return "".join(text_parts).strip() or json.dumps(data)
                except HTTPError as e:
                    body = e.read().decode("utf-8", errors="replace")
                    last_http_error = f"HTTPError {e.code}: {body}"
                    if e.code == 404 and "not_found_error" in body:
                        continue
                    return last_http_error
                except URLError as e:
                    return f"Network error: {e}"
                except Exception as e:  # noqa: BLE001 - keep broad for UI stability
                    return f"Request failed: {type(e).__name__}: {e}"

            return (
                f"{last_http_error}\n"
                "Tried Anthropic fallbacks: " + ", ".join(models_to_try)
            )

        if provider_name == "ollama":
            user_message = {"role": "user", "content": user_text}
            if image_paths:
                image_blobs = []
                for path in image_paths:
                    try:
                        image_blobs.append(self._encode_image_b64(path))
                    except Exception:
                        continue
                if image_blobs:
                    user_message["images"] = image_blobs
            payload = {
                "model": cfg["model"],
                "stream": False,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    user_message,
                ],
                "options": {"temperature": temperature},
            }
            headers = {"Content-Type": "application/json"}
            req = Request(
                cfg["url"],
                data=json.dumps(payload).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            try:
                with urlopen(req, timeout=120) as resp:
                    raw = resp.read().decode("utf-8")
                data = json.loads(raw)
                return (
                    data.get("message", {}).get("content", "").strip()
                    or data.get("response", "").strip()
                    or json.dumps(data)
                )
            except HTTPError as e:
                body = e.read().decode("utf-8", errors="replace")
                return f"HTTPError {e.code}: {body}"
            except URLError as e:
                return f"Network error: {e}"
            except Exception as e:  # noqa: BLE001 - keep broad for UI stability
                return f"Request failed: {type(e).__name__}: {e}"

        user_content = [{"type": "text", "text": user_text}]
        for path in image_paths:
            try:
                user_content.append(self._openai_image_part(path))
            except Exception:
                continue
        payload = {
            "model": cfg["model"],
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        headers.update(cfg["extra_headers"])

        models_to_try = [cfg["model"]]
        if provider_name == "openrouter":
            models_to_try = self._openrouter_fallback_models(cfg["model"])

        last_http_error = ""
        for model_id in models_to_try:
            payload["model"] = model_id
            req = Request(
                cfg["url"],
                data=json.dumps(payload).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            try:
                with urlopen(req, timeout=120) as resp:
                    raw = resp.read().decode("utf-8")
                data = json.loads(raw)
                return data["choices"][0]["message"]["content"].strip()
            except HTTPError as e:
                body = e.read().decode("utf-8", errors="replace")
                last_http_error = f"HTTPError {e.code}: {body}"
                if (
                    provider_name == "openrouter"
                    and e.code == 404
                    and "No endpoints found" in body
                ):
                    continue
                return last_http_error
            except URLError as e:
                return f"Network error: {e}"
            except Exception as e:  # noqa: BLE001 - keep broad for UI stability
                return f"Request failed: {type(e).__name__}: {e}"

        if provider_name == "openrouter" and len(models_to_try) > 1:
            return (
                f"{last_http_error}\n"
                "Tried OpenRouter fallbacks: " + ", ".join(models_to_try)
            )
        if last_http_error:
            return last_http_error
        return "Request failed: unknown error"

    def on_generate(self):
        user_text = self.prompt_text.get("1.0", tk.END).strip()
        if not user_text:
            messagebox.showwarning("Missing input", "Enter text before generating.")
            return

        # Optional second-pass implicit feedback from the next user message.
        if (
            self.auto_feedback_var.get()
            and self.awaiting_followup_feedback
            and self.last_decisions is not None
        ):
            follow_reward, reason, should_apply = self._infer_feedback_from_followup(user_text)
            if should_apply:
                self._apply_feedback(
                    self.last_decisions,
                    follow_reward,
                    user_text=user_text,
                    source=f"auto_followup:{reason}",
                )
            self.awaiting_followup_feedback = False

        attached_paths = list(self.attached_files)
        self.last_user_prompt = user_text
        self._append_chat("user", user_text, image_count=len(attached_paths))

        self._set_status("Generating...")
        self.root.config(cursor="watch")

        def work():
            eps = self._epsilon_for_turn()
            decisions = self.wrapper.decide(self.rng, eps)
            report = self.wrapper.get_policy_report()
            route = self._select_route(report)
            merged_user_text, image_paths, attach_summary, grounding = self._prepare_attachments(
                user_text, route, attached_paths, record=None
            )
            self.root.after(0, self._set_status, f"Generating... {attach_summary}")
            response = self._call_model(
                merged_user_text,
                route,
                decisions,
                image_paths=image_paths,
                grounding=grounding,
            )
            response, violations = self._postprocess_generated_output(
                response, grounding, user_prompt=user_text
            )
            if violations:
                self.root.after(
                    0,
                    self._set_status,
                    f"Done with grounding fixes ({len(violations)} unsupported name(s) replaced).",
                )
            self.last_grounding_report = (
                f"Word range {grounding.get('style_profile', {}).get('word_range', ('?', '?'))}, "
                f"Paragraph range {grounding.get('style_profile', {}).get('paragraph_range', ('?', '?'))}"
            )
            if self.auto_feedback_var.get():
                base_reward, reason = self._infer_feedback_auto(response, user_text)
                self._apply_feedback(
                    decisions,
                    base_reward,
                    user_text=user_text,
                    source=f"auto_response:{reason}",
                )
                self.awaiting_followup_feedback = True

            self.last_decisions = decisions
            self.last_route = route
            self.last_response = response
            self.turn += 1

            self.root.after(0, self._render_generation, response, report, route, user_text)

        threading.Thread(target=work, daemon=True).start()

    def _render_generation(self, response, report, route, user_text):
        self._append_chat("assistant", response, route=route)
        self.route_var.set(f"Route: {route}")
        self.disagreement_var.set(f"Disagreement: {report.get('disagreement', 0.0):.2f}")
        self.margin_var.set(f"Avg margin: {report.get('avg_margin', 0.0):.2f}")
        self.turn_var.set(f"Turn: {self.turn}")
        self.prompt_text.delete("1.0", tk.END)
        self.on_clear_images()
        self._set_status("Done")
        self.root.config(cursor="")

    def on_feedback(self, bundled_reward):
        if self.last_decisions is None:
            messagebox.showinfo("No turn", "Generate at least once before feedback.")
            return

        self._apply_feedback(self.last_decisions, bundled_reward, source="manual")
        self.awaiting_followup_feedback = False
        self._set_status(f"Feedback recorded: {bundled_reward:+.2f}")

    def on_save_last_document(self):
        if not self.last_response.strip():
            messagebox.showinfo("No response", "Generate at least one response before saving.")
            return
        prefix = self.batch_prefix_var.get().strip() or "essay"
        try:
            path = self._write_document(self.last_response, prefix=prefix)
            self._set_status(f"Saved document: {path}")
        except Exception as e:  # noqa: BLE001 - UI-safe error path
            messagebox.showerror("Save failed", f"Could not save document:\n{e}")

    def on_generate_batch_documents(self):
        if self.batch_running:
            messagebox.showinfo("Batch running", "A batch is already in progress.")
            return
        base_prompt = self.prompt_text.get("1.0", tk.END).strip()
        if not base_prompt:
            messagebox.showwarning("Missing input", "Enter a base essay prompt first.")
            return
        try:
            n_docs = max(1, min(200, int(self.batch_count_var.get())))
        except Exception:
            n_docs = 50
        prefix = self.batch_prefix_var.get().strip() or "essay"
        db_paths = [
            p
            for p in self.attached_files
            if os.path.splitext(p)[1].lower() in {".db", ".sqlite", ".sqlite3"}
        ]
        xlsx_paths = [p for p in self.attached_files if os.path.splitext(p)[1].lower() == ".xlsx"]
        records = []
        record_source_kind = ""
        record_source_path = ""

        if db_paths:
            record_source_path = db_paths[0]
            record_source_kind = "sqlite"
            records = self._load_sqlite_observation_records(record_source_path, max_records=max(1, n_docs))
            if records:
                n_docs = min(n_docs, len(records))
            else:
                self._set_status("Batch blocked: attached SQLite DB has 0 records.")
                messagebox.showerror(
                    "SQLite load failed",
                    (
                        "No records found in attached DB.\n\n"
                        "Expected table: observations\n"
                        "Expected columns include: date/time/class_or_video/content_teacher/best_practices."
                    ),
                )
                return
        elif xlsx_paths:
            records = self._load_xlsx_observation_records(xlsx_paths[0], max_records=max(1, n_docs))
            if records:
                n_docs = min(n_docs, len(records))
                record_source_kind = "xlsx"
                record_source_path = xlsx_paths[0]
            else:
                self._set_status("Batch blocked: attached XLSX parsed 0 records.")
                messagebox.showerror(
                    "XLSX parse failed",
                    (
                        "No records could be parsed from the attached XLSX.\n\n"
                        "Make sure row 1 has these headers (exact phrases):\n"
                        "Date, Time, Class or Video, Campus, District, Grade Level, "
                        "Content Teacher, Best Practices, Written Reflection\n\n"
                        "Optional name headers: Name, Observer, Observer Name, Candidate, Candidate Name."
                    ),
                )
                return
        else:
            # Optional default DB fallback so batch can run without re-attaching each time.
            default_db = os.getenv(
                "WRAPPER_OBS_DB",
                os.path.join(os.path.dirname(__file__), "observations_from_txt.db"),
            ).strip()
            if default_db and os.path.exists(default_db):
                fallback_records = self._load_sqlite_observation_records(default_db, max_records=max(1, n_docs))
                if fallback_records:
                    records = fallback_records
                    n_docs = min(n_docs, len(records))
                    record_source_kind = "sqlite"
                    record_source_path = default_db

        self._append_chat(
            "user",
            (
                f"[Batch request] Generate {n_docs} essay documents from current style/preferences."
                + (
                    f" Source: {os.path.basename(record_source_path)} ({len(records)} parsed records)."
                    if records
                    else ""
                )
            ),
        )
        self.batch_running = True
        self.batch_total = n_docs
        self.batch_done = 0
        self.batch_errors = 0
        self.batch_last_save = ""
        self.batch_last_error = ""
        self._set_batch_progress(f"Batch: 0/{n_docs} | errors: 0 | last save: -")
        self._set_status(f"Generating {n_docs} documents...")
        self.root.config(cursor="watch")

        def work():
            saved_paths = []
            recent_outputs = []
            sim_threshold = clamp(float(os.getenv("WRAPPER_MAX_DOC_SIMILARITY", "0.90")), 0.40, 0.99)
            max_attempts = max(1, int(os.getenv("WRAPPER_SIMILARITY_ATTEMPTS", "2")))
            for i in range(1, n_docs + 1):
                self.root.after(
                    0,
                    self._set_status,
                    f"Generating record {i}/{n_docs}...",
                )
                if records:
                    rec = records[i - 1]
                    user_text = self._observation_record_prompt(base_prompt, rec, i)
                else:
                    user_text = (
                        f"{base_prompt}\n\n"
                        f"Write essay #{i}. Keep the same target style and preference profile, "
                        "but make the content distinct in examples, argument flow, and wording."
                    )
                eps = self._epsilon_for_turn()
                decisions = self.wrapper.decide(self.rng, eps)
                report = self.wrapper.get_policy_report()
                route = self._select_route(report)
                response = ""
                grounding = {"facts": [], "allowed_names": [], "style_profile": {}, "record": rec if records else {}}
                sim_score = 0.0
                for attempt in range(1, max_attempts + 1):
                    attempt_prompt = user_text
                    if attempt > 1:
                        attempt_prompt += (
                            "\n\nDIVERSITY REQUIREMENT:\n"
                            "- Do not reuse prior wording patterns.\n"
                            "- Use at least 3 concrete details from this specific record.\n"
                            "- Make reflection paragraphs and guided answers materially distinct in phrasing."
                        )
                    merged_user_text, image_paths, _attach_summary, grounding = self._prepare_attachments(
                        attempt_prompt,
                        route,
                        [record_source_path] if (records and record_source_kind == "xlsx") else [],
                        record=rec if records else None,
                    )
                    candidate = self._call_model(
                        merged_user_text,
                        route,
                        decisions,
                        image_paths=image_paths,
                        grounding=grounding,
                    )
                    candidate, _violations = self._postprocess_generated_output(
                        candidate, grounding, user_prompt=attempt_prompt
                    )
                    sim_score = self._max_similarity_to_recent(candidate, recent_outputs[-12:])
                    response = candidate
                    if sim_score <= sim_threshold:
                        break
                    if attempt < max_attempts:
                        self.root.after(
                            0,
                            self._set_status,
                            (
                                f"Record {i}/{n_docs}: similarity {sim_score:.2f} > {sim_threshold:.2f}, "
                                f"retry {attempt + 1}/{max_attempts}..."
                            ),
                        )
                recent_outputs.append(response)

                if self.auto_feedback_var.get():
                    base_reward, reason = self._infer_feedback_auto(response, user_text)
                    self._apply_feedback(
                        decisions,
                        base_reward,
                        user_text=user_text,
                        source=f"auto_response:{reason}",
                    )
                else:
                    self._apply_feedback(decisions, 0.0, user_text=user_text, source="batch_neutral")

                self.last_decisions = decisions
                self.last_route = route
                self.last_response = response
                self.last_user_prompt = user_text
                self.turn += 1

                try:
                    path = self._write_document(response, prefix=prefix, idx=i)
                    saved_paths.append(path)
                    self.batch_last_save = datetime.now().strftime("%H:%M:%S")
                except Exception as e:
                    self.batch_errors += 1
                    self.batch_last_error = str(e)

                self.batch_done = i
                progress_msg = (
                    f"Batch: {self.batch_done}/{self.batch_total} | errors: {self.batch_errors} "
                    f"| last save: {self.batch_last_save or '-'} | sim: {sim_score:.2f}"
                )
                if self.batch_last_error:
                    progress_msg += " | last error: " + self.batch_last_error[:80]
                self.root.after(0, self._set_batch_progress, progress_msg)

                if i % 5 == 0 or i == n_docs:
                    self.root.after(
                        0,
                        self._set_status,
                        (
                            f"Generating... {i}/{n_docs} saved to {self._doc_output_dir()}"
                            + (" (xlsx-driven)" if records else "")
                        ),
                    )

            final_msg = (
                f"Batch complete: {len(saved_paths)}/{n_docs} docs saved to {self._doc_output_dir()}"
            )
            self.batch_running = False
            done_stamp = datetime.now().strftime("%H:%M:%S")
            self.root.after(
                0,
                self._set_batch_progress,
                (
                    f"Batch: done {len(saved_paths)}/{n_docs} | errors: {self.batch_errors} "
                    f"| finished: {done_stamp}"
                ),
            )
            self.root.after(0, self._append_chat, "assistant", final_msg, self.last_route)
            self.root.after(0, self.turn_var.set, f"Turn: {self.turn}")
            self.root.after(0, self.route_var.set, f"Route: {self.last_route}")
            self.root.after(0, self._set_status, final_msg)
            self.root.after(0, self.root.config, {"cursor": ""})

        threading.Thread(target=work, daemon=True).start()

    def on_clear(self):
        self.prompt_text.delete("1.0", tk.END)
        self.output_text.delete("1.0", tk.END)
        self._set_status("Cleared")

    def on_save_session(self):
        data = {
            "turn": self.turn,
            "prev_feedback": self.wrapper.prev_feedback,
            "last_graph_info": self.wrapper.last_graph_info,
            "Q": [q.tolist() for q in self.wrapper.Q],
            "visits": [v.tolist() for v in self.wrapper.visits],
        }
        path = os.path.join(os.path.dirname(__file__), "wrapper_session.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        self._set_status(f"Saved session to {path}")

    def on_load_session(self):
        path = os.path.join(os.path.dirname(__file__), "wrapper_session.json")
        if not os.path.exists(path):
            messagebox.showwarning("Missing file", f"No session file at:\n{path}")
            return

        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.turn = int(data.get("turn", 0))
        self.wrapper.prev_feedback = float(data.get("prev_feedback", 0.0))
        self.wrapper.last_graph_info = data.get("last_graph_info", self.wrapper.last_graph_info)
        self.wrapper.Q = [np.array(q) for q in data["Q"]]
        self.wrapper.visits = [np.array(v) for v in data["visits"]]
        self.turn_var.set(f"Turn: {self.turn}")
        self._set_status(f"Loaded session from {path}")


def main():
    root = tk.Tk()
    app = WrapperDesktopApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

