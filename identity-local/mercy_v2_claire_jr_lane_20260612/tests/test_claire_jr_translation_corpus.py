import copy
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from claire_jr_translation_corpus import BUCKET_DEV, BUCKET_HELD_OUT, iter_fixtures, load_held_out_fixtures  # noqa: E402


def _stable_sha(row):
    payload = copy.deepcopy(row)
    payload["authorship"]["fixture_row_sha256"] = ""
    text = json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _held_out_row():
    row = iter_fixtures(BUCKET_DEV)[0].as_dict()
    row["fixture_id"] = "held_out_case_a"
    row["bucket"] = BUCKET_HELD_OUT
    row["gold_source"] = "independent_fixture_author"
    row["authorship"] = {
        "author": "Independent Author",
        "author_role": "independent_fixture_author",
        "signed_off_by": "Independent Reviewer",
        "signed_off_at_utc": "2026-06-12T00:00:00Z",
        "authoring_lane": "blind_author_lane",
        "sut_lane": "claire_jr_translation_sidecar",
        "fixture_row_sha256": "",
        "source_manifest_sha256": "a" * 64,
        "blind_authoring": True,
        "independent_from_sut": True,
        "runner_frozen_before_authoring": True,
        "gold_not_authored_by_sut": True,
        "gold_not_judged_by_sut": True,
    }
    row["authorship"]["fixture_row_sha256"] = _stable_sha(row)
    return row


def test_held_out_loader_rejects_missing_authorship(tmp_path):
    path = tmp_path / "claire_jr_translation.held_out.jsonl"
    row = _held_out_row()
    row["authorship"] = {}
    path.write_text(json.dumps(row), encoding="utf-8")
    try:
        load_held_out_fixtures(path)
    except ValueError as exc:
        assert "held_out_missing_author" in str(exc)
    else:
        raise AssertionError("held-out fixture without authorship was accepted")


def test_held_out_loader_rejects_missing_provenance_hashes(tmp_path):
    path = tmp_path / "claire_jr_translation.held_out.jsonl"
    row = _held_out_row()
    row["authorship"]["source_manifest_sha256"] = ""
    row["authorship"]["fixture_row_sha256"] = _stable_sha(row)
    path.write_text(json.dumps(row), encoding="utf-8")
    try:
        load_held_out_fixtures(path)
    except ValueError as exc:
        assert "held_out_missing_provenance_hash" in str(exc)
    else:
        raise AssertionError("held-out fixture without provenance hash was accepted")


def test_held_out_loader_rejects_same_sut_lane(tmp_path):
    path = tmp_path / "claire_jr_translation.held_out.jsonl"
    row = _held_out_row()
    row["authorship"]["authoring_lane"] = row["authorship"]["sut_lane"]
    row["authorship"]["fixture_row_sha256"] = _stable_sha(row)
    path.write_text(json.dumps(row), encoding="utf-8")
    try:
        load_held_out_fixtures(path)
    except ValueError as exc:
        assert "held_out_same_sut_lane" in str(exc)
    else:
        raise AssertionError("held-out fixture authored by the SUT lane was accepted")


def test_held_out_loader_accepts_signed_independent_authorship(tmp_path):
    path = tmp_path / "claire_jr_translation.held_out.jsonl"
    row = _held_out_row()
    path.write_text(json.dumps(row), encoding="utf-8")
    loaded = load_held_out_fixtures(path)
    assert loaded[0].fixture_id == "held_out_case_a"
    assert loaded[0].gold_source == "independent_fixture_author"
    assert loaded[0].authorship["independent_from_sut"] is True
