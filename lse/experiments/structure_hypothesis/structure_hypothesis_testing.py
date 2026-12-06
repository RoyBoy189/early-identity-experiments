"""
Structure Hypothesis Testing for Uncertainty Patterns
=====================================================

Objective
---------
Test candidate structural hypotheses for how uncertainty features relate to
quality outcomes, using existing experiment artifacts:
  - llm_interruption_results.json (token-trajectory features)
  - anthropic_uncertainty_results_v2.json (paired-sampling uncertainty proxies)

No cherry-picking:
  - Uses all available runs in each artifact
  - Reports all tested hypotheses and metrics
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np


ROOT = Path(__file__).resolve().parent
EXP_ROOT = ROOT.parent
OLLAMA_PATH = EXP_ROOT / "llm_interruption" / "llm_interruption_results.json"
ANTH_PATH = EXP_ROOT / "anthropic" / "anthropic_uncertainty_results_v2.json"
OUT_PATH = ROOT / "structure_hypothesis_results.json"


@dataclass
class EvalResult:
    name: str
    dataset: str
    n: int
    r: float
    mae: float
    r2: float
    details: Dict


def safe_corr(x: np.ndarray, y: np.ndarray) -> float:
    if len(x) < 3:
        return 0.0
    sx = float(np.std(x))
    sy = float(np.std(y))
    if sx < 1e-12 or sy < 1e-12:
        return 0.0
    return float(np.corrcoef(x, y)[0, 1])


def fit_linear(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    # Ridge-like small stabilization via Tikhonov
    xtx = X.T @ X
    reg = 1e-6 * np.eye(xtx.shape[0], dtype=np.float64)
    return np.linalg.pinv(xtx + reg) @ X.T @ y


def predict_linear(X: np.ndarray, w: np.ndarray) -> np.ndarray:
    return X @ w


def grouped_leave_one_out(
    X: np.ndarray,
    y: np.ndarray,
    groups: List[str],
    predictor_fn,
) -> np.ndarray:
    """
    Grouped LOO: each group is held out entirely once.
    predictor_fn(train_X, train_y, test_X, aux) -> pred_y
    """
    groups_arr = np.array(groups)
    unique_groups = sorted(list(set(groups)))
    pred = np.zeros_like(y, dtype=np.float64)
    for g in unique_groups:
        test_idx = np.where(groups_arr == g)[0]
        train_idx = np.where(groups_arr != g)[0]
        if len(train_idx) < 3 or len(test_idx) == 0:
            pred[test_idx] = np.mean(y[train_idx]) if len(train_idx) else np.mean(y)
            continue
        pred[test_idx] = predictor_fn(X[train_idx], y[train_idx], X[test_idx], {})
    return pred


def metrics(y: np.ndarray, yhat: np.ndarray) -> Tuple[float, float, float]:
    r = safe_corr(yhat, y)
    mae = float(np.mean(np.abs(yhat - y)))
    denom = float(np.sum((y - np.mean(y)) ** 2))
    if denom < 1e-12:
        r2 = 0.0
    else:
        r2 = float(1.0 - (np.sum((y - yhat) ** 2) / denom))
    return r, mae, r2


def permutation_pvalue(y: np.ndarray, yhat: np.ndarray, n_perm: int = 2000, seed: int = 42) -> float:
    rng = np.random.RandomState(seed)
    obs = abs(safe_corr(yhat, y))
    if obs <= 0:
        return 1.0
    count = 0
    for _ in range(n_perm):
        yp = y.copy()
        rng.shuffle(yp)
        rp = abs(safe_corr(yhat, yp))
        if rp >= obs:
            count += 1
    return float((count + 1) / (n_perm + 1))


def linear_predictor(train_X, train_y, test_X, _aux):
    w = fit_linear(train_X, train_y)
    return predict_linear(test_X, w)


def fit_threshold_model(train_X: np.ndarray, train_y: np.ndarray, test_X: np.ndarray) -> np.ndarray:
    """
    Hypothesis: quality drops after crossing instability thresholds.
    Inputs expected:
      col0=std_entropy_or_unc_proxy
      col1=spike_or_length_delta
      col2=baseline_consistency (optional)
    """
    x0 = train_X[:, 0]
    x1 = train_X[:, 1]
    t0_grid = np.quantile(x0, [0.25, 0.4, 0.5, 0.6, 0.75])
    t1_grid = np.quantile(x1, [0.25, 0.4, 0.5, 0.6, 0.75])

    best = None
    for t0 in t0_grid:
        for t1 in t1_grid:
            over = ((x0 > t0).astype(np.float64) + (x1 > t1).astype(np.float64)) / 2.0
            Xb = np.column_stack([np.ones(len(train_X)), over, train_X[:, 2]])
            w = fit_linear(Xb, train_y)
            yb = predict_linear(Xb, w)
            r, mae, r2 = metrics(train_y, yb)
            score = r2 - 0.2 * mae
            if best is None or score > best[0]:
                best = (score, t0, t1, w)

    _, t0, t1, w = best
    over_t = ((test_X[:, 0] > t0).astype(np.float64) + (test_X[:, 1] > t1).astype(np.float64)) / 2.0
    Xt = np.column_stack([np.ones(len(test_X)), over_t, test_X[:, 2]])
    return predict_linear(Xt, w)


def threshold_predictor(train_X, train_y, test_X, _aux):
    return fit_threshold_model(train_X, train_y, test_X)


def compute_ollama_dataset(d: Dict) -> Tuple[np.ndarray, np.ndarray, List[str], Dict]:
    runs = d.get("runs", [])
    # Use all successful runs.
    feats = []
    y = []
    groups = []
    for r in runs:
        tf = r["trajectory_features"]
        feats.append([
            float(tf.get("std_entropy", 0.0)),
            float(tf.get("mid_spike", 0.0)),
            float(tf.get("slope_entropy", 0.0)),
            float(tf.get("early_entropy", 0.0)),
            float(tf.get("mean_entropy", 0.0)),
        ])
        y.append(float(r["score"]["quality"]))
        groups.append(str(r["task_id"]))
    X = np.array(feats, dtype=np.float64)
    yy = np.array(y, dtype=np.float64)
    return X, yy, groups, {"n_runs": len(runs), "n_tasks": len(set(groups))}


def compute_anthropic_dataset(d: Dict) -> Tuple[np.ndarray, np.ndarray, List[str], Dict]:
    runs = d.get("runs", [])
    feats = []
    y = []
    groups = []
    for r in runs:
        u = r["uncertainty"]
        # std-like proxy, spike-like proxy, consistency baseline
        feats.append([
            float(u.get("uncertainty_proxy", 0.0)),
            float(u.get("length_delta_ratio", 0.0)),
            float(u.get("jaccard", 0.0)),
        ])
        y.append(float(r["anchor_quality"]["quality"]))
        groups.append(str(r["task_id"]))
    X = np.array(feats, dtype=np.float64)
    yy = np.array(y, dtype=np.float64)
    return X, yy, groups, {"n_runs": len(runs), "n_tasks": len(set(groups))}


def evaluate_hypotheses(dataset_name: str, X: np.ndarray, y: np.ndarray, groups: List[str]) -> List[EvalResult]:
    results: List[EvalResult] = []

    # H1: Linear instability load model.
    # For Ollama: [std, spike, slope, early, mean]
    # For Anthropic: [unc_proxy, length_delta, jaccard]
    pred_h1 = grouped_leave_one_out(X, y, groups, linear_predictor)
    r, mae, r2 = metrics(y, pred_h1)
    p_perm = permutation_pvalue(y, pred_h1, n_perm=1500)
    results.append(
        EvalResult(
            name="H1_linear_instability",
            dataset=dataset_name,
            n=len(y),
            r=r,
            mae=mae,
            r2=r2,
            details={"perm_p": p_perm},
        )
    )

    # H2: Threshold (phase-transition-like) model.
    pred_h2 = grouped_leave_one_out(X, y, groups, threshold_predictor)
    r2h, maeh, r2score = metrics(y, pred_h2)
    p_perm_h2 = permutation_pvalue(y, pred_h2, n_perm=1500)
    results.append(
        EvalResult(
            name="H2_threshold_transition",
            dataset=dataset_name,
            n=len(y),
            r=r2h,
            mae=maeh,
            r2=r2score,
            details={"perm_p": p_perm_h2},
        )
    )

    # H3: Null mean baseline.
    yhat_null = np.full_like(y, np.mean(y))
    rn, maen, r2n = metrics(y, yhat_null)
    results.append(
        EvalResult(
            name="H0_null_mean",
            dataset=dataset_name,
            n=len(y),
            r=rn,
            mae=maen,
            r2=r2n,
            details={},
        )
    )
    return results


def main():
    if not OLLAMA_PATH.exists():
        raise FileNotFoundError(f"Missing {OLLAMA_PATH}")
    if not ANTH_PATH.exists():
        raise FileNotFoundError(f"Missing {ANTH_PATH}")

    with OLLAMA_PATH.open("r", encoding="utf-8") as f:
        d_ollama = json.load(f)
    with ANTH_PATH.open("r", encoding="utf-8") as f:
        d_anth = json.load(f)

    Xo, yo, go, meta_o = compute_ollama_dataset(d_ollama)
    Xa, ya, ga, meta_a = compute_anthropic_dataset(d_anth)

    res_o = evaluate_hypotheses("ollama", Xo, yo, go)
    res_a = evaluate_hypotheses("anthropic_v2", Xa, ya, ga)

    out = {
        "meta": {
            "ollama_path": str(OLLAMA_PATH),
            "anthropic_path": str(ANTH_PATH),
            "ollama_info": meta_o,
            "anthropic_info": meta_a,
            "hypotheses": [
                "H1_linear_instability",
                "H2_threshold_transition",
                "H0_null_mean",
            ],
            "notes": [
                "Grouped leave-one-task-out CV used to reduce task leakage.",
                "Permutation p-values computed against CV predictions.",
                "All available runs included.",
            ],
        },
        "results": [
            {
                "name": r.name,
                "dataset": r.dataset,
                "n": r.n,
                "r": r.r,
                "mae": r.mae,
                "r2": r.r2,
                "details": r.details,
            }
            for r in (res_o + res_a)
        ],
    }

    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 72)
    print("STRUCTURE HYPOTHESIS TESTING COMPLETE")
    print(f"Wrote: {OUT_PATH}")
    print("=" * 72)
    for r in out["results"]:
        detail = r["details"]
        ptxt = f", perm_p={detail.get('perm_p', None):.4f}" if "perm_p" in detail else ""
        print(
            f"{r['dataset']:<12} {r['name']:<24} "
            f"r={r['r']:+.4f} mae={r['mae']:.4f} r2={r['r2']:+.4f}{ptxt}"
        )


if __name__ == "__main__":
    main()

