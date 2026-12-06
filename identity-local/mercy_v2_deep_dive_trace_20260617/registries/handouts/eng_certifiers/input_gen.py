"""Seeded, deterministic input generators for the certifier mutation gate.

Produces valid task inputs to exercise the solutions/certifiers. MDPs use gamma < 1 so value
iteration always converges regardless of structure. Graphs mix DAGs and cyclic graphs, with node
listings shuffled so order-independence is tested. Reproducible (fixed seed).
"""

from __future__ import annotations

import random
from typing import Any, Dict, List


def gen_mdp_inputs(seed: int = 0, n: int = 6) -> List[Dict[str, Any]]:
    rng = random.Random(seed)
    out: List[Dict[str, Any]] = []
    for _ in range(n):
        ns = rng.randint(3, 5)
        states = [f"s{i}" for i in range(ns)]
        nterm = rng.randint(1, ns - 1)  # >=1 terminal, >=1 non-terminal
        terminal = rng.sample(states, nterm)
        nonterm = [s for s in states if s not in terminal]
        na = rng.randint(1, 3)
        actions = [f"a{i}" for i in range(na)]
        gamma = round(rng.uniform(0.5, 0.95), 3)
        transitions: Dict[str, Any] = {s: {} for s in states}
        for s in nonterm:
            # ensure at least one action has outcomes
            acts = rng.sample(actions, rng.randint(1, na))
            for a in acts:
                k = rng.randint(1, 2)
                dests = [rng.choice(states) for _ in range(k)]
                if k == 1:
                    probs = [1.0]
                else:
                    p = round(rng.uniform(0.2, 0.8), 2)
                    probs = [p, round(1.0 - p, 2)]
                transitions[s][a] = [[probs[i], dests[i], float(rng.randint(-5, 10))] for i in range(k)]
        out.append({"states": states, "actions": actions, "terminal": terminal,
                    "gamma": gamma, "theta": 1e-9, "transitions": transitions})
    return out


def gen_graph_inputs(seed: int = 0, n: int = 6) -> List[Dict[str, Any]]:
    rng = random.Random(seed)
    out: List[Dict[str, Any]] = []
    for k in range(n):
        nn = rng.randint(3, 6)
        base = [chr(ord("a") + i) for i in range(nn)]
        perm = base[:]
        rng.shuffle(perm)
        edges: List[List[str]] = []
        for i in range(nn):
            for j in range(i + 1, nn):
                if rng.random() < 0.4:
                    edges.append([perm[i], perm[j]])  # forward in perm order => acyclic
        if k % 3 == 0 and edges:  # inject a back-edge to make it cyclic
            e = rng.choice(edges)
            edges.append([e[1], e[0]])
        nodes = base[:]
        rng.shuffle(nodes)  # listing order independent of structure
        out.append({"nodes": nodes, "edges": edges})
    return out


def gen_decimal_inputs(seed: int = 0, n: int = 6):
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        ops = []
        for _ in range(rng.randint(2, 5)):
            t = rng.choice(["round", "add", "split"])
            if t == "round":
                val = f"{rng.randint(-50, 50)}.{rng.randint(0, 999):03d}"  # 3 decimals -> exercises ties
                ops.append(["round", val, rng.choice([0, 1, 2])])
            elif t == "add":
                a = f"{rng.randint(0, 99)}.{rng.randint(0, 99):02d}"
                b = f"{rng.randint(0, 99)}.{rng.randint(0, 99):02d}"
                ops.append(["add", a, b])
            else:
                amt = f"{rng.randint(0, 99)}.{rng.randint(0, 99):02d}"
                ops.append(["split", amt, rng.randint(2, 7)])
        out.append({"ops": ops})
    return out
