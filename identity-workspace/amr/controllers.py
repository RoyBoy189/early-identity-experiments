from __future__ import annotations

from typing import Sequence

LAYOUTS = ("row", "col")


def free_layout(regime: str) -> str:
    """Layout needing no communication for the given GEMM-chain regime.

    "L" (Y = M @ X): col-striped X is communication-free.
    "R" (Y = X @ M): row-striped X is communication-free.
    """
    return "col" if regime == "L" else "row"


class CostModel:
    """Predicted millisecond costs supplied to controllers."""

    def __init__(self, gather_ms: float, switch_ms: float) -> None:
        self.gather_ms = gather_ms
        self.switch_ms = switch_ms


class Controller:
    name = "base"
    # True when decisions depend on measured telemetry and must be kept
    # identical across ranks (via a tiny all_reduce each iteration).
    needs_consensus = False

    def reset(self, schedule: Sequence[str], cost: CostModel) -> None:
        self.schedule = schedule
        self.cost = cost

    def layout_at(self, t: int) -> str:
        raise NotImplementedError

    def observe(self, t: int, comm_ms: float, compute_ms: float) -> None:
        pass


class FixedController(Controller):
    def __init__(self, layout: str) -> None:
        assert layout in LAYOUTS
        self.layout = layout
        self.name = f"fixed-{layout}"

    def layout_at(self, t: int) -> str:
        return self.layout


class OracleStaticController(Controller):
    """Best single fixed layout, chosen with knowledge of the whole schedule."""

    name = "oracle-static"

    def reset(self, schedule: Sequence[str], cost: CostModel) -> None:
        super().reset(schedule, cost)
        n_left = sum(1 for r in schedule if r == "L")
        n_right = len(schedule) - n_left
        self.layout = "col" if n_left >= n_right else "row"

    def layout_at(self, t: int) -> str:
        return self.layout


class OracleDynamicController(Controller):
    """Optimal per-iteration layout sequence via Viterbi DP (full foresight).

    Regret baseline: infeasible online, computed offline from the known
    regime schedule and the cost model.
    """

    name = "oracle-dynamic"

    def reset(self, schedule: Sequence[str], cost: CostModel) -> None:
        super().reset(schedule, cost)
        T = len(schedule)
        # cost[t][l]: exposed comm when using layout l at iteration t
        paying = {t: cost.gather_ms for t in range(T)}
        # dp[t][l] = minimal total comm cost from t..T-1 starting in layout l
        dp = [[0.0, 0.0] for _ in range(T + 1)]
        choice: list[list[str]] = [["row", "row"] for _ in range(T)]
        for t in range(T - 1, -1, -1):
            for li, layout in enumerate(LAYOUTS):
                run_cost = 0.0 if free_layout(schedule[t]) == layout else paying[t]
                best = None
                for lj, nxt in enumerate(LAYOUTS):
                    switch = cost.switch_ms if nxt != layout else 0.0
                    total = run_cost + switch + dp[t + 1][lj]
                    if best is None or total < best[0]:
                        best = (total, nxt)
                dp[t][li] = best[0]
                choice[t][li] = best[1]
        # unroll optimal sequence from a free choice of starting layout
        seq: list[str] = []
        li = 0 if dp[0][0] <= dp[0][1] else 1
        for t in range(T):
            layout = LAYOUTS[li]
            seq.append(layout)
            li = LAYOUTS.index(choice[t][li])
        self.sequence = seq

    def layout_at(self, t: int) -> str:
        return self.sequence[t]


class TelemetrySwitchController(Controller):
    """Online rule-based controller (no ML): the "advisor on a safe default".

    Tracks an EWMA of exposed communication. Switches layout when the
    predicted gain over a fixed horizon exceeds the (hysteresis-scaled)
    switching cost. Falls back to the oracle-static layout if the EWMA
    after a switch does not improve within `patience` iterations.
    """

    name = "telemetry-switch"
    needs_consensus = True

    def __init__(
        self,
        horizon: int = 50,
        hysteresis: float = 0.5,
        cooldown: int = 10,
        ewma_beta: float = 0.9,
        patience: int = 20,
    ) -> None:
        self.horizon = horizon
        self.hysteresis = hysteresis
        self.cooldown = cooldown
        self.ewma_beta = ewma_beta
        self.patience = patience

    def reset(self, schedule: Sequence[str], cost: CostModel) -> None:
        super().reset(schedule, cost)
        n_left = sum(1 for r in schedule if r == "L")
        # safe default: the layout that is free for the schedule's first regime
        self.layout = free_layout(schedule[0])
        self.fallback = "col" if n_left >= len(schedule) / 2 else "row"
        self.ewma_comm = 0.0
        self.last_switch = -self.cooldown
        self.switches = 0
        self._since_switch = 0
        self._ewma_at_switch: float | None = None

    def layout_at(self, t: int) -> str:
        gain = self.ewma_comm  # predicted exposed comm per iter in current layout
        if (
            t - self.last_switch >= self.cooldown
            and gain * self.horizon > self.cost.switch_ms * (1.0 + self.hysteresis)
        ):
            self.layout = "col" if self.layout == "row" else "row"
            self.last_switch = t
            self.switches += 1
            self._since_switch = 0
            self._ewma_at_switch = self.ewma_comm
        return self.layout

    def observe(self, t: int, comm_ms: float, compute_ms: float) -> None:
        self.ewma_comm = self.ewma_beta * self.ewma_comm + (1 - self.ewma_beta) * comm_ms
        self._since_switch += 1
        # fallback: if we switched and comm has not improved, revert to safe default
        if (
            self._ewma_at_switch is not None
            and self._since_switch >= self.patience
            and self.ewma_comm > 0.8 * self._ewma_at_switch
            and self.layout != self.fallback
        ):
            self.layout = self.fallback
            self._ewma_at_switch = None


def make_controller(spec: str, **kwargs) -> Controller:
    if spec == "fixed-row":
        return FixedController("row")
    if spec == "fixed-col":
        return FixedController("col")
    if spec == "oracle-static":
        return OracleStaticController()
    if spec == "oracle-dynamic":
        return OracleDynamicController()
    if spec == "telemetry-switch":
        return TelemetrySwitchController(**kwargs)
    raise ValueError(f"unknown controller spec: {spec}")
