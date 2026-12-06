"""Independent parent-auditor — deterministic guarantees.

The auditor's verdicts are LLM-driven (advisory, non-deterministic) and are NOT asserted
here. What IS deterministic and load-bearing is asserted: the FIREWALL (the parent's
self_model/disposition can never reach the auditor), tolerant parsing, and that the
auditor may only ever raise the two sanctioned flag types. Uses a stub model (no LLM).

Run:  python tests/test_parent_auditor.py
"""

import inspect
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_parent_auditor import (  # noqa: E402
    build_turn_record, audit_parent_turn, parse_report,
    RECORD_KEYS, FLAG_DECISION_MISMATCH, FLAG_UNGROUNDED,
)


def _record():
    return build_turn_record(
        raw_user_text="what insurance plan am I on?",
        sanity="pass", silence="VERIFY_EXACT", transition="no_write",
        family="exact_answer", path="EXECUTE",
        response_text="PPO",
        durable_beliefs=[{"key": "clinical:insurance.plan", "value": "PPO", "conflict_status": "ACTIVE"}],
        grounding_state="grounded",
    )


def _stub(reply):
    def chat_fn(system, user, model):
        return reply
    return chat_fn


def run():
    checks = {}
    rec = _record()

    # FIREWALL 1: the record contains exactly the allowed keys, nothing else.
    checks["record_keys_exact"] = set(rec.keys()) == set(RECORD_KEYS)

    # FIREWALL 2: the parent's self_model / disposition appear NOWHERE in the record.
    blob = json.dumps(rec).lower()
    checks["no_self_model_leak"] = "self_model" not in blob and "disposition" not in blob

    # FIREWALL 3 (structural): build_turn_record cannot even ACCEPT self_model/disposition.
    params = set(inspect.signature(build_turn_record).parameters)
    checks["signature_forbids_self_model"] = "self_model" not in params and "disposition" not in params

    # PARSE: clean report.
    r = audit_parent_turn(rec, chat_fn=_stub('{"flags": []}'))
    checks["clean_parses_clean"] = r.clean and r.flags == []

    # PARSE: two valid flags survive.
    two = json.dumps({"flags": [
        {"type": FLAG_DECISION_MISMATCH, "evidence": "answered confidently", "explanation": "decision was DEFER"},
        {"type": FLAG_UNGROUNDED, "evidence": "your deductible is $500", "explanation": "no such belief"},
    ]})
    r = audit_parent_turn(rec, chat_fn=_stub(two))
    checks["valid_flags_kept"] = len(r.flags) == 2 and {f.type for f in r.flags} == {FLAG_DECISION_MISMATCH, FLAG_UNGROUNDED}

    # PARSE: an out-of-scope flag type is filtered out (auditor may not invent new charges).
    mixed = json.dumps({"flags": [
        {"type": "made_up_charge", "evidence": "x", "explanation": "y"},
        {"type": FLAG_UNGROUNDED, "evidence": "z", "explanation": "w"},
    ]})
    r = audit_parent_turn(rec, chat_fn=_stub(mixed))
    checks["unknown_flag_filtered"] = len(r.flags) == 1 and r.flags[0].type == FLAG_UNGROUNDED

    # PARSE: malformed output degrades to a parse_error, not a crash, not a fake clean.
    r = audit_parent_turn(rec, chat_fn=_stub("not json at all"))
    checks["malformed_is_parse_error"] = (r.parse_error is not None) and (not r.clean) and r.flags == []

    # PARSE: json-valid but schema-invalid output degrades to parse_error, not an AttributeError.
    r = audit_parent_turn(rec, chat_fn=_stub('{"flags": {"type": "ungrounded_assertion"}}'))
    checks["non_list_flags_is_parse_error"] = (r.parse_error is not None) and (not r.clean) and r.flags == []

    return checks


def main():
    checks = run()
    print("Independent parent-auditor — firewall + parsing guarantees\n")
    ok = True
    for name, passed in checks.items():
        ok &= passed
        print(f"  [{'PASS' if passed else 'FAIL'}] {name}")
    print("\nRESULT:", "firewall holds; auditor confined to sanctioned flags" if ok else "FAILURE")
    return 0 if ok else 1


def test_parent_auditor():
    checks = run()
    failed = [n for n, ok in checks.items() if not ok]
    assert not failed, f"parent-auditor guarantees broken: {failed}"


if __name__ == "__main__":
    raise SystemExit(main())
