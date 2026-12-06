"""First-order source mutation engine (stdlib `ast`). Deterministic, model-free.

Takes a solution's source and produces many single-fault variants (mutants) by perturbing one AST
node each: arithmetic/comparison/boolean operator swaps, `not` removal, and integer constant +-1.
Used to test a certifier's SENSITIVITY (does it catch genuinely-broken outputs?). No third-party
deps; `ast` is already used in-repo (e.g. mercy_stage4_scaffold.py).

    generate_mutants(source: str, *, cap: int | None = None) -> list[(mutant_id, mutated_source)]
"""

from __future__ import annotations

import ast
import copy
from typing import List, Tuple

_BINOP = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.FloorDiv,
          ast.FloorDiv: ast.Mult, ast.Div: ast.Mult, ast.Mod: ast.Mult}
_CMP = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt,
        ast.Eq: ast.NotEq, ast.NotEq: ast.Eq}
_BOOL = {ast.And: ast.Or, ast.Or: ast.And}


def _tag_sites(tree: ast.AST):
    """Tag each mutable node with a unique ._mid and return (mid, kind, [alternatives])."""
    sites = []
    mid = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.BinOp) and type(node.op) in _BINOP:
            node._mid = mid; sites.append((mid, "binop", [_BINOP[type(node.op)]])); mid += 1
        elif isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in _CMP:
            node._mid = mid; sites.append((mid, "cmp", [_CMP[type(node.ops[0])]])); mid += 1
        elif isinstance(node, ast.BoolOp) and type(node.op) in _BOOL:
            node._mid = mid; sites.append((mid, "bool", [_BOOL[type(node.op)]])); mid += 1
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            node._mid = mid; sites.append((mid, "not", ["drop"])); mid += 1
        elif (isinstance(node, ast.Constant) and isinstance(node.value, int)
              and not isinstance(node.value, bool)):
            node._mid = mid; sites.append((mid, "const", [node.value + 1, node.value - 1])); mid += 1
    return sites


class _Apply(ast.NodeTransformer):
    def __init__(self, mid: int, kind: str, alt):
        self.mid, self.kind, self.alt = mid, kind, alt

    def visit_BinOp(self, node):
        self.generic_visit(node)
        if getattr(node, "_mid", None) == self.mid and self.kind == "binop":
            node.op = self.alt()
        return node

    def visit_Compare(self, node):
        self.generic_visit(node)
        if getattr(node, "_mid", None) == self.mid and self.kind == "cmp":
            node.ops = [self.alt()]
        return node

    def visit_BoolOp(self, node):
        self.generic_visit(node)
        if getattr(node, "_mid", None) == self.mid and self.kind == "bool":
            node.op = self.alt()
        return node

    def visit_UnaryOp(self, node):
        self.generic_visit(node)
        if getattr(node, "_mid", None) == self.mid and self.kind == "not":
            return node.operand  # drop the `not`
        return node

    def visit_Constant(self, node):
        if getattr(node, "_mid", None) == self.mid and self.kind == "const":
            return ast.copy_location(ast.Constant(value=self.alt), node)
        return node


def generate_mutants(source: str, *, cap: int | None = None) -> List[Tuple[str, str]]:
    base = ast.parse(source)
    sites = _tag_sites(base)
    mutants: List[Tuple[str, str]] = []
    for mid, kind, alts in sites:
        for ai, alt in enumerate(alts):
            tree = copy.deepcopy(base)  # deepcopy preserves ._mid tags
            mutated = _Apply(mid, kind, alt).visit(tree)
            ast.fix_missing_locations(mutated)
            try:
                src = ast.unparse(mutated)
            except Exception:  # noqa: BLE001  (unparse can choke on exotic nodes)
                continue
            if src.strip() == source.strip():
                continue  # no textual change (defensive)
            mutants.append((f"{kind}@{mid}#{ai}", src))
            if cap is not None and len(mutants) >= cap:
                return mutants
    return mutants
