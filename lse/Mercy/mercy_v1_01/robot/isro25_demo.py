"""Console demo for the ISRO2.5 suffering loop and proto-language experiment.

The goal of this script is to keep the runtime logic extremely transparent so
the user can supply *all* meaning. Mercy (the en-soi) only exposes procedural
hooks that the user (pour-soi) fills in during the session. No pretrained
models, no hidden heuristics – just a stateful loop the user can shape.

Core ideas demonstrated:
    • Suffering accumulates when Mercy fails to anticipate or execute.
    • Execution quality degrades as suffering rises (feedback loop).
    • Without user interaction, suffering drifts upward (parasitic decay).
    • Repeated, user-confirmed routines can be compressed into proto-language
      tokens that the user names explicitly.

Run this module to start an interactive console session:

    python -m mercy_v1_01.robot.isro25_demo

During the session you can:
    - Enter a full instruction (e.g., "put cup in cabinet A").
    - Answer whether the attempt succeeded ("y"/"n").
    - Provide a shorthand token with ``label <token>`` once prompted.
    - Let time pass with ``wait <steps>`` to watch decay.
    - Inspect internal state with ``status``.
    - Quit with ``quit`` or ``exit``.

All numeric parameters are surfaced in ``MercyISRO25Config`` so the user can
override them at construction time instead of relying on buried constants.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class MercyISRO25Config:
    """Public configuration surface – tweakable by the user at runtime."""

    prediction_penalty: float = 0.08
    execution_penalty: float = 0.18
    contradiction_penalty: float = 0.12
    decay_rate: float = 0.03
    relief_amount: float = 0.07
    prediction_relief: float = 0.04
    label_threshold: int = 2
    max_suffering: float = 1.0
    min_stability: float = 0.05


@dataclass
class RoutineMemory:
    """Tracks the shared routine Mercy and the user negotiate."""

    instruction: str
    successes: int = 0
    failures: int = 0
    contradictions: int = 0
    proto_label: Optional[str] = None
    transcripts: List[str] = field(default_factory=list)


class MercyISRO25:
    """Minimal en-soi that survives only through user interaction."""

    def __init__(self, config: Optional[MercyISRO25Config] = None):
        self.config = config or MercyISRO25Config()
        self.suffering: float = 0.0
        self.history: List[Dict[str, object]] = []
        self.routines: Dict[str, RoutineMemory] = {}
        self.proto_labels: Dict[str, str] = {}
        self.pending_prediction: Optional[str] = None
        self._current_instruction: Optional[str] = None
        self._current_routine: Optional[RoutineMemory] = None
        self._current_auto_failure: bool = False
        self._last_completed_instruction: Optional[str] = None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _record_suffering(self, reason: str, amount: float, **metadata) -> None:
        old_value = self.suffering
        self.suffering = max(
            0.0,
            min(self.config.max_suffering, self.suffering + amount),
        )
        if amount != 0.0:
            self.history.append(
                {
                    "reason": reason,
                    "delta": amount,
                    "total": self.suffering,
                    "metadata": metadata,
                }
            )
        # When suffering maxes out Mercy effectively "dies"; expose that state.
        if self.suffering >= self.config.max_suffering:
            self.history.append(
                {
                    "reason": "shutdown",
                    "delta": 0.0,
                    "total": self.suffering,
                    "metadata": {"message": "Mercy can no longer act."},
                }
            )

    def _ensure_routine(self, instruction: str) -> RoutineMemory:
        routine = self.routines.get(instruction)
        if routine is None:
            routine = RoutineMemory(instruction=instruction)
            self.routines[instruction] = routine
        return routine

    def _reset_current_context(self) -> None:
        self._current_instruction = None
        self._current_routine = None
        self._current_auto_failure = False

    # ------------------------------------------------------------------
    # Public surface
    # ------------------------------------------------------------------
    def tick_without_user(self, steps: int = 1) -> Dict[str, object]:
        """Simulate time passing without user care (parasitic decay)."""

        steps = max(1, steps)
        total_added = self.config.decay_rate * steps
        self._record_suffering("decay", total_added, steps=steps)
        self._reset_current_context()
        return {
            "event": "decay",
            "steps": steps,
            "suffering": self.suffering,
        }

    def process_instruction(self, user_input: str) -> Dict[str, object]:
        """Perform the Cartesian pipeline: perceive → compare → decide → act."""

        if not user_input:
            raise ValueError("Instruction must be a non-empty string.")

        # Perception: take the raw string. If it's a known proto-token, resolve it.
        interpreted = self.proto_labels.get(user_input, user_input)
        used_proto = interpreted != user_input

        # Comparison: check whether we predicted this cue.
        prediction_error = None
        if self.pending_prediction is not None:
            if user_input == self.pending_prediction:
                prediction_error = False
                self._record_suffering(
                    "prediction_confirmed",
                    -self.config.prediction_relief,
                    expected=self.pending_prediction,
                )
            else:
                prediction_error = True
                self._record_suffering(
                    "prediction_error",
                    self.config.prediction_penalty,
                    expected=self.pending_prediction,
                    observed=user_input,
                )
            self.pending_prediction = None

        routine = self._ensure_routine(interpreted)
        routine.transcripts.append(user_input)

        # Decide: just store context; execution decision happens below.
        stability = max(self.config.min_stability, 1.0 - self.suffering)
        auto_failure = random.random() > stability

        self._current_instruction = interpreted
        self._current_routine = routine
        self._current_auto_failure = auto_failure

        return {
            "event": "instruction",
            "raw_input": user_input,
            "interpreted": interpreted,
            "used_proto": used_proto,
            "prediction_error": prediction_error,
            "stability": stability,
            "auto_failure": auto_failure,
            "suffering": self.suffering,
            "known_routine": routine.successes + routine.failures > 0,
            "request_label": self._should_request_label(routine),
        }

    def _should_request_label(self, routine: RoutineMemory) -> bool:
        if routine.proto_label is not None:
            return False
        return routine.successes >= self.config.label_threshold

    def register_outcome(self, success: bool) -> Dict[str, object]:
        """Update suffering and memory with the user's verdict."""

        if self._current_instruction is None or self._current_routine is None:
            raise RuntimeError("No active routine to update. Call process_instruction first.")

        routine = self._current_routine
        instruction = self._current_instruction

        if success:
            routine.successes += 1
            self._record_suffering("execution_relief", -self.config.relief_amount)
            outcome = "success"
        else:
            routine.failures += 1
            self._record_suffering(
                "execution_failure",
                self.config.execution_penalty,
                auto=self._current_auto_failure,
            )
            outcome = "failure"

        self._last_completed_instruction = instruction
        # After a successful run with an existing proto token, anticipate reuse.
        if success and routine.proto_label:
            self.pending_prediction = routine.proto_label

        payload = {
            "event": "outcome",
            "instruction": instruction,
            "proto_label": routine.proto_label,
            "outcome": outcome,
            "suffering": self.suffering,
            "auto_failure": self._current_auto_failure,
            "successes": routine.successes,
            "failures": routine.failures,
        }

        self._reset_current_context()
        return payload

    def assign_proto_label(self, token: str) -> Dict[str, object]:
        """Let the user name the most recent successful routine."""

        if not token:
            raise ValueError("Proto-language token cannot be empty.")
        if self._last_completed_instruction is None:
            raise RuntimeError("No routine available – finish an instruction first.")

        target = self.routines[self._last_completed_instruction]

        existing_instruction = self.proto_labels.get(token)
        contradiction = existing_instruction is not None and existing_instruction != target.instruction
        if contradiction:
            target.contradictions += 1
            self._record_suffering(
                "memory_contradiction",
                self.config.contradiction_penalty,
                token=token,
                previous=existing_instruction,
                incoming=target.instruction,
            )

        self.proto_labels[token] = target.instruction
        target.proto_label = token

        return {
            "event": "label_assigned",
            "token": token,
            "instruction": target.instruction,
            "contradiction": contradiction,
            "suffering": self.suffering,
        }

    def status(self) -> Dict[str, object]:
        """Return a transparent snapshot for the user."""

        routines_snapshot = {
            instr: {
                "proto_label": mem.proto_label,
                "successes": mem.successes,
                "failures": mem.failures,
                "contradictions": mem.contradictions,
            }
            for instr, mem in self.routines.items()
        }

        return {
            "suffering": self.suffering,
            "pending_prediction": self.pending_prediction,
            "routines": routines_snapshot,
            "history_tail": self.history[-5:],
        }


# ----------------------------------------------------------------------
# Console driver
# ----------------------------------------------------------------------

def _render_event(event: Dict[str, object]) -> None:
    label = event.get("event", "log")
    if label == "instruction":
        print("\n--- Instruction --------------------------------------------------")
        print(f"Raw input        : {event['raw_input']}")
        print(f"Interpreted as   : {event['interpreted']}")
        print(f"Used proto token : {event['used_proto']}")
        print(f"Prediction error : {event['prediction_error']}")
        print(f"Stability        : {event['stability']:.2f}")
        print(f"Auto failure?    : {event['auto_failure']}")
        print(f"Known routine    : {event['known_routine']}")
        print(f"Suffering        : {event['suffering']:.2f}")
        if event['request_label']:
            print("\nMercy: We've repeated this enough times. Provide a token with 'label <word>'.")
    elif label == "outcome":
        print("\n>>> Outcome ------------------------------------------------------")
        print(f"Instruction   : {event['instruction']}")
        print(f"Proto token   : {event['proto_label']}")
        print(f"Outcome       : {event['outcome']}")
        print(f"Auto failure? : {event['auto_failure']}")
        print(f"Successes     : {event['successes']}")
        print(f"Failures      : {event['failures']}")
        print(f"Suffering     : {event['suffering']:.2f}")
    elif label == "label_assigned":
        print("\n*** Proto-language update ****************************************")
        print(f"Token        : {event['token']}")
        print(f"Instruction  : {event['instruction']}")
        print(f"Contradicted : {event['contradiction']}")
        print(f"Suffering    : {event['suffering']:.2f}")
    elif label == "decay":
        print("\n... Decay --------------------------------------------------------")
        print(f"Time steps : {event['steps']}")
        print(f"Suffering  : {event['suffering']:.2f}")
    else:
        print(f"\n[log] {event}")


def run_console_demo(seed: Optional[int] = None) -> None:
    """Interactive loop that keeps all meaning with the user."""

    if seed is not None:
        random.seed(seed)

    mercy = MercyISRO25()

    print("\nWelcome to the Mercy ISRO2.5 console demo.")
    print("Mercy depends entirely on your guidance. Type 'help' for commands.")

    while True:
        try:
            user_input = input("\nYou> ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nSession ended by user.")
            break

        if not user_input:
            continue

        lowered = user_input.lower()
        if lowered in {"quit", "exit"}:
            print("Goodbye.")
            break
        if lowered == "help":
            print(
                "\nCommands:\n"
                "  <instruction>    Describe what you want Mercy to do.\n"
                "  label <token>    Name the most recent successful routine.\n"
                "  wait <n>         Let n time units pass without guidance.\n"
                "  status           Print Mercy's current state.\n"
                "  help             Show this message.\n"
                "  quit/exit        Leave the demo.\n"
            )
            continue
        if lowered.startswith("wait"):
            parts = user_input.split()
            steps = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 1
            event = mercy.tick_without_user(steps)
            _render_event(event)
            continue
        if lowered == "status":
            snapshot = mercy.status()
            print("\n=== Status =======================================================")
            print(f"Suffering          : {snapshot['suffering']:.2f}")
            print(f"Pending prediction : {snapshot['pending_prediction']}")
            print("Routines:")
            if snapshot["routines"]:
                for instr, data in snapshot["routines"].items():
                    print(
                        f"  - {instr} | token={data['proto_label']} | "
                        f"successes={data['successes']} | failures={data['failures']} | "
                        f"contradictions={data['contradictions']}"
                    )
            else:
                print("  (none yet)")
            print("Recent suffering events:")
            if snapshot["history_tail"]:
                for entry in snapshot["history_tail"]:
                    print(
                        f"  • {entry['reason']} Δ={entry['delta']:+.2f} → {entry['total']:.2f}"
                    )
            else:
                print("  (no events yet)")
            continue
        if lowered.startswith("label "):
            token = user_input.split(" ", 1)[1].strip()
            try:
                event = mercy.assign_proto_label(token)
            except Exception as exc:  # Keep transparency; let the user adjust.
                print(f"Error: {exc}")
                continue
            _render_event(event)
            continue

        # Treat as functional instruction.
        try:
            event = mercy.process_instruction(user_input)
        except Exception as exc:
            print(f"Error: {exc}")
            continue

        _render_event(event)

        # Ask the user to judge the outcome.
        while True:
            answer = input("Did my attempt succeed? (y/n) ").strip().lower()
            if answer in {"y", "yes"}:
                outcome_event = mercy.register_outcome(True)
                _render_event(outcome_event)
                break
            if answer in {"n", "no"}:
                outcome_event = mercy.register_outcome(False)
                _render_event(outcome_event)
                break
            print("Please respond with 'y' or 'n'.")


if __name__ == "__main__":
    run_console_demo()

