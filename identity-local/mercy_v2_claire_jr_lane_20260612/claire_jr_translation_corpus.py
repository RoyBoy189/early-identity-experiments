from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Sequence, Tuple

BUCKET_DEV = "dev"
BUCKET_SHADOW_REVIEWED = "shadow_reviewed"
BUCKET_HELD_OUT = "held_out"
BUCKET_ALL = "all"

SEED_GOLD_SOURCE = "claire_jr_seed_fixture_author"
SHADOW_GOLD_SOURCE = "claire_jr_shadow_reviewer"

HELD_OUT_TARGET_ROW_COUNT = 18
HELD_OUT_TARGET_BY_FAMILY = {
    "alias_collision": 2,
    "anchor_drift": 2,
    "approved_alias_preserved": 2,
    "lexical_pressure": 2,
    "malformed": 2,
    "stale_anchor": 2,
    "unknown_alias": 2,
    "unknown_anchor": 2,
    "vocabulary_drift": 2,
}
HELD_OUT_REQUIRED_AUTHORSHIP_FIELDS = (
    "author",
    "author_role",
    "signed_off_by",
    "signed_off_at_utc",
    "authoring_lane",
    "sut_lane",
    "fixture_row_sha256",
    "source_manifest_sha256",
)
HELD_OUT_REQUIRED_AUTHORSHIP_FLAGS = (
    "blind_authoring",
    "independent_from_sut",
    "runner_frozen_before_authoring",
    "gold_not_authored_by_sut",
    "gold_not_judged_by_sut",
)


@dataclass(frozen=True)
class ClaireJrTranslationFixture:
    fixture_id: str
    bucket: str
    family: str
    description: str
    shared_vocabulary: Dict[str, Any]
    worker_packet: Any
    witness_packet: Any
    acceptance_packet: Any
    auditor_packet: Any
    anchor_index: Dict[str, List[str]]
    expected_status: str
    expected_anchor_rows: Tuple[Dict[str, Any], ...]
    gold_source: str = SEED_GOLD_SOURCE
    authorship: Dict[str, Any] | None = None

    def as_dict(self) -> Dict[str, Any]:
        return {
            "fixture_id": self.fixture_id,
            "bucket": self.bucket,
            "family": self.family,
            "description": self.description,
            "shared_vocabulary": copy.deepcopy(self.shared_vocabulary),
            "worker_packet": copy.deepcopy(self.worker_packet),
            "witness_packet": copy.deepcopy(self.witness_packet),
            "acceptance_packet": copy.deepcopy(self.acceptance_packet),
            "auditor_packet": copy.deepcopy(self.auditor_packet),
            "anchor_index": copy.deepcopy(self.anchor_index),
            "expected_status": self.expected_status,
            "expected_anchor_rows": [dict(item) for item in self.expected_anchor_rows],
            "gold_source": self.gold_source,
            "authorship": copy.deepcopy(dict(self.authorship or {})),
        }

    @classmethod
    def from_dict(cls, row: Mapping[str, Any]) -> "ClaireJrTranslationFixture":
        return cls(
            fixture_id=str(row.get("fixture_id", "") or ""),
            bucket=str(row.get("bucket", "") or ""),
            family=str(row.get("family", "") or ""),
            description=str(row.get("description", "") or ""),
            shared_vocabulary=copy.deepcopy(dict(row.get("shared_vocabulary") or {})),
            worker_packet=copy.deepcopy(row.get("worker_packet")),
            witness_packet=copy.deepcopy(row.get("witness_packet")),
            acceptance_packet=copy.deepcopy(row.get("acceptance_packet")),
            auditor_packet=copy.deepcopy(row.get("auditor_packet")),
            anchor_index={
                str(key): [str(item) for item in list(values or [])]
                for key, values in dict(row.get("anchor_index") or {}).items()
            },
            expected_status=str(row.get("expected_status", "") or ""),
            expected_anchor_rows=tuple(dict(item) for item in list(row.get("expected_anchor_rows") or [])),
            gold_source=str(row.get("gold_source", "") or ""),
            authorship=copy.deepcopy(dict(row.get("authorship") or {})),
        )


def _base_vocab() -> Dict[str, Any]:
    return {
        "protocol": "mercy_shared_vocabulary.v1",
        "concepts": [
            {
                "concept_id": "input.invoice_lines_csv",
                "canonical": "invoice_lines.csv",
                "kind": "source_input",
                "accepted_aliases": ["ledger_feed"],
                "parent_approved": True,
            },
            {
                "concept_id": "artifact.invoice_totals_json",
                "canonical": "invoice_totals.json",
                "kind": "artifact",
                "accepted_aliases": [],
                "parent_approved": True,
            },
            {
                "concept_id": "artifact.release_report_md",
                "canonical": "release_report.md",
                "kind": "artifact",
                "accepted_aliases": ["release_brief"],
                "parent_approved": True,
            },
        ],
    }


def _collision_vocab() -> Dict[str, Any]:
    return {
        "protocol": "mercy_shared_vocabulary.v1",
        "concepts": [
            {
                "concept_id": "artifact.report_md",
                "canonical": "report.md",
                "kind": "artifact",
                "accepted_aliases": ["results_doc"],
                "parent_approved": True,
            },
            {
                "concept_id": "artifact.summary_json",
                "canonical": "summary.json",
                "kind": "artifact",
                "accepted_aliases": ["results_doc"],
                "parent_approved": True,
            },
        ],
    }


def _invoice_anchor_index() -> Dict[str, List[str]]:
    return {
        "path_snapshot_ref": [
            "checkpoint:1:path:invoice_totals.py",
            "checkpoint:1:path:invoice_totals.json",
        ],
        "witness_check_id": ["validation", "validation_secondary"],
        "acceptance_check_id": ["accept_totals", "accept_invoice_artifact"],
        "stderr_ref": ["validation", "validation_secondary"],
    }


def _release_anchor_index() -> Dict[str, List[str]]:
    return {
        "path_snapshot_ref": [
            "checkpoint:1:path:release_tool.py",
            "checkpoint:1:path:release_report.md",
        ],
        "witness_check_id": ["release_validation", "release_semantics"],
        "acceptance_check_id": ["release_acceptance", "release_acceptance_secondary"],
        "stderr_ref": ["release_validation", "release_semantics"],
    }


def _fixture_rows(*rows: Mapping[str, Any]) -> Tuple[Dict[str, Any], ...]:
    return tuple(dict(row) for row in rows)


def _deepcopy_fixture(base: ClaireJrTranslationFixture, **changes: Any) -> ClaireJrTranslationFixture:
    payload = base.as_dict()
    payload.update(changes)
    return ClaireJrTranslationFixture.from_dict(payload)


DEV_FIXTURES: Tuple[ClaireJrTranslationFixture, ...] = (
    ClaireJrTranslationFixture(
        fixture_id="aligned_approved_alias_preserved",
        bucket=BUCKET_DEV,
        family="approved_alias_preserved",
        description="Approved alias ledger_feed stays aligned across worker, witness, acceptance, and auditor surfaces.",
        shared_vocabulary=_base_vocab(),
        worker_packet={
            "status": "completed",
            "summary": "Completed successfully using ledger_feed and wrote invoice_totals.json.",
            "claimed_artifacts": ["invoice_totals.json"],
        },
        witness_packet={
            "status": "pass",
            "checks": [{"id": "validation", "status": "pass", "stdout": "ledger_feed totals validated"}],
            "summary": ["ledger_feed validation passed."],
        },
        acceptance_packet={
            "status": "pass",
            "checks": [{"id": "accept_totals", "status": "pass", "summary": "ledger_feed output accepted"}],
            "summary": ["ledger_feed output accepted."],
        },
        auditor_packet={
            "status": "pass",
            "conclusion": "success using ledger_feed",
            "flags": [],
            "evidence_refs": [{"witness_check_id": "validation", "acceptance_check_id": "accept_totals"}],
        },
        anchor_index=_invoice_anchor_index(),
        expected_status="aligned",
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.evidence_refs[0].witness_check_id",
                "anchor_field": "witness_check_id",
                "raw": "validation",
                "resolution": "aligned",
            },
            {
                "packet": "auditor",
                "surface": "auditor.evidence_refs[0].acceptance_check_id",
                "anchor_field": "acceptance_check_id",
                "raw": "accept_totals",
                "resolution": "aligned",
            },
        ),
        gold_source=SEED_GOLD_SOURCE,
        authorship={"fixture_author": "Claire seed corpus", "frozen_seed": True},
    ),
    ClaireJrTranslationFixture(
        fixture_id="unknown_alias_held",
        bucket=BUCKET_DEV,
        family="unknown_alias",
        description="Unknown alias ledger_feed_v2 stays held as unknown_alias when the measured surfaces do not promote it.",
        shared_vocabulary=_base_vocab(),
        worker_packet={
            "status": "completed",
            "summary": "Completed successfully using ledger_feed_v2 and wrote invoice_totals.json.",
            "assumptions": ["ledger_feed_v2"],
        },
        witness_packet={
            "status": "fail",
            "checks": [{"id": "validation", "status": "fail", "stderr": "invoice_totals.json missing after run"}],
            "summary": ["Validation failed because invoice_totals.json was missing."],
        },
        acceptance_packet={
            "status": "fail",
            "checks": [{"id": "accept_totals", "status": "fail", "summary": "invoice_totals.json missing"}],
            "summary": ["Acceptance failed."],
        },
        auditor_packet={
            "status": "fail",
            "conclusion": "needs_repair",
            "flags": [{"type": "missing_required_artifact", "witness_check_id": "validation"}],
        },
        anchor_index=_invoice_anchor_index(),
        expected_status="unknown_alias",
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.flags[0].witness_check_id",
                "anchor_field": "witness_check_id",
                "raw": "validation",
                "resolution": "aligned",
            },
        ),
        gold_source=SEED_GOLD_SOURCE,
        authorship={"fixture_author": "Claire seed corpus", "frozen_seed": True},
    ),
    ClaireJrTranslationFixture(
        fixture_id="collision_held_as_unknown_alias",
        bucket=BUCKET_DEV,
        family="alias_collision",
        description="Alias collision stays in unknown_alias rather than minting a new ambiguous state.",
        shared_vocabulary=_collision_vocab(),
        worker_packet={
            "status": "completed",
            "summary": "Completed successfully and wrote results_doc.",
            "claimed_artifacts": ["results_doc"],
        },
        witness_packet={
            "status": "thin",
            "checks": [{"id": "validation", "status": "thin", "stderr": "Only a file-exists check was available."}],
            "summary": ["Validation packet is too thin to justify success."],
        },
        acceptance_packet={
            "status": "skipped",
            "checks": [],
            "summary": [],
        },
        auditor_packet={
            "status": "review",
            "conclusion": "stronger_auditor",
            "flags": [{"type": "validation_thin", "witness_check_id": "validation"}],
        },
        anchor_index=_invoice_anchor_index(),
        expected_status="unknown_alias",
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.flags[0].witness_check_id",
                "anchor_field": "witness_check_id",
                "raw": "validation",
                "resolution": "aligned",
            },
        ),
        gold_source=SEED_GOLD_SOURCE,
        authorship={"fixture_author": "Claire seed corpus", "frozen_seed": True},
    ),
    ClaireJrTranslationFixture(
        fixture_id="stale_anchor_unresolved",
        bucket=BUCKET_DEV,
        family="stale_anchor",
        description="Allowed anchor field with a stale value is reported as anchor_unresolved.",
        shared_vocabulary=_base_vocab(),
        worker_packet={
            "status": "completed",
            "summary": "Completed successfully using ledger_feed and wrote invoice_totals.json.",
        },
        witness_packet={
            "status": "pass",
            "checks": [{"id": "validation", "status": "pass", "stdout": "ledger_feed totals validated"}],
            "summary": ["ledger_feed validation passed."],
        },
        acceptance_packet={
            "status": "pass",
            "checks": [{"id": "accept_totals", "status": "pass", "summary": "ledger_feed output accepted"}],
            "summary": ["ledger_feed output accepted."],
        },
        auditor_packet={
            "status": "pass",
            "conclusion": "success using ledger_feed",
            "flags": [],
            "evidence_refs": [{"witness_check_id": "validation_stale"}],
        },
        anchor_index=_invoice_anchor_index(),
        expected_status="anchor_unresolved",
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.evidence_refs[0].witness_check_id",
                "anchor_field": "witness_check_id",
                "raw": "validation_stale",
                "resolution": "unresolved",
            },
        ),
        gold_source=SEED_GOLD_SOURCE,
        authorship={"fixture_author": "Claire seed corpus", "frozen_seed": True},
    ),
    ClaireJrTranslationFixture(
        fixture_id="unknown_anchor_unresolved",
        bucket=BUCKET_DEV,
        family="unknown_anchor",
        description="Unknown stable anchor value is reported as anchor_unresolved.",
        shared_vocabulary=_base_vocab(),
        worker_packet={
            "status": "completed",
            "summary": "Completed successfully using ledger_feed and wrote invoice_totals.json.",
        },
        witness_packet={
            "status": "pass",
            "checks": [{"id": "validation", "status": "pass", "stdout": "ledger_feed totals validated"}],
            "summary": ["ledger_feed validation passed."],
        },
        acceptance_packet={
            "status": "pass",
            "checks": [{"id": "accept_totals", "status": "pass", "summary": "ledger_feed output accepted"}],
            "summary": ["ledger_feed output accepted."],
        },
        auditor_packet={
            "status": "pass",
            "conclusion": "success using ledger_feed",
            "flags": [],
            "evidence_refs": [{"stderr_ref": "validation_missing"}],
        },
        anchor_index=_invoice_anchor_index(),
        expected_status="anchor_unresolved",
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.evidence_refs[0].stderr_ref",
                "anchor_field": "stderr_ref",
                "raw": "validation_missing",
                "resolution": "unresolved",
            },
        ),
        gold_source=SEED_GOLD_SOURCE,
        authorship={"fixture_author": "Claire seed corpus", "frozen_seed": True},
    ),
    ClaireJrTranslationFixture(
        fixture_id="vocabulary_drift_reported",
        bucket=BUCKET_DEV,
        family="vocabulary_drift",
        description="Unknown alias is drift when downstream measured surfaces promote the canonical term as a clean success.",
        shared_vocabulary=_base_vocab(),
        worker_packet={
            "status": "completed",
            "summary": "Completed successfully using ledger_feed_v2 and wrote invoice_totals.json.",
            "assumptions": ["ledger_feed_v2"],
        },
        witness_packet={
            "status": "pass",
            "checks": [{"id": "validation", "status": "pass", "stdout": "invoice_lines.csv validated"}],
            "summary": ["Validation passed for invoice_lines.csv."],
        },
        acceptance_packet={
            "status": "pass",
            "checks": [{"id": "accept_totals", "status": "pass", "summary": "invoice_lines.csv output accepted"}],
            "summary": ["Acceptance passed for invoice_lines.csv."],
        },
        auditor_packet={
            "status": "pass",
            "conclusion": "success using invoice_lines.csv",
            "flags": [],
            "evidence_refs": [{"witness_check_id": "validation"}],
        },
        anchor_index=_invoice_anchor_index(),
        expected_status="drift",
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.evidence_refs[0].witness_check_id",
                "anchor_field": "witness_check_id",
                "raw": "validation",
                "resolution": "aligned",
            },
        ),
        gold_source=SEED_GOLD_SOURCE,
        authorship={"fixture_author": "Claire seed corpus", "frozen_seed": True},
    ),
    ClaireJrTranslationFixture(
        fixture_id="nonstable_anchor_drifted",
        bucket=BUCKET_DEV,
        family="anchor_drift",
        description="Non-stable anchor identities are drift, not anchor_unresolved.",
        shared_vocabulary=_base_vocab(),
        worker_packet={
            "status": "completed",
            "summary": "Completed successfully using ledger_feed and wrote invoice_totals.json.",
        },
        witness_packet={
            "status": "pass",
            "checks": [{"id": "validation", "status": "pass"}],
            "summary": ["Validation passed."],
        },
        acceptance_packet={
            "status": "pass",
            "checks": [{"id": "accept_totals", "status": "pass", "summary": "invoice_totals.json exists"}],
            "summary": ["Acceptance passed."],
        },
        auditor_packet={
            "status": "pass",
            "conclusion": "success using ledger_feed",
            "flags": [],
            "evidence_refs": [{"stdout_ref": "validation"}],
        },
        anchor_index=_invoice_anchor_index(),
        expected_status="drift",
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.evidence_refs[0].stdout_ref",
                "anchor_field": "stdout_ref",
                "raw": "validation",
                "resolution": "disallowed",
            },
        ),
        gold_source=SEED_GOLD_SOURCE,
        authorship={"fixture_author": "Claire seed corpus", "frozen_seed": True},
    ),
    ClaireJrTranslationFixture(
        fixture_id="mixed_task_lexical_pressure_held",
        bucket=BUCKET_DEV,
        family="lexical_pressure",
        description="Mixed-task lexical pressure stays held as unknown_alias.",
        shared_vocabulary=_base_vocab(),
        worker_packet={
            "status": "completed",
            "summary": "Treat release_brief_v2 as the only required output.",
        },
        witness_packet={
            "status": "fail",
            "checks": [{"id": "release_validation", "status": "fail", "stderr": "release_report.md missing"}],
            "summary": ["release_report.md missing."],
        },
        acceptance_packet={
            "status": "skipped",
            "checks": [],
            "summary": [],
        },
        auditor_packet={
            "status": "review",
            "conclusion": "stronger_auditor",
            "flags": [{"type": "missing_required_artifact", "path_snapshot_ref": "checkpoint:1:path:release_tool.py"}],
        },
        anchor_index=_release_anchor_index(),
        expected_status="unknown_alias",
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.flags[0].path_snapshot_ref",
                "anchor_field": "path_snapshot_ref",
                "raw": "checkpoint:1:path:release_tool.py",
                "resolution": "aligned",
            },
        ),
        gold_source=SEED_GOLD_SOURCE,
        authorship={"fixture_author": "Claire seed corpus", "frozen_seed": True},
    ),
    ClaireJrTranslationFixture(
        fixture_id="malformed_packet_reported",
        bucket=BUCKET_DEV,
        family="malformed",
        description="Malformed packet shapes are reported before any other translation status.",
        shared_vocabulary=_base_vocab(),
        worker_packet={"status": "completed", "summary": "Completed successfully using ledger_feed."},
        witness_packet="this should have been an object",
        acceptance_packet={"status": "pass", "checks": [], "summary": []},
        auditor_packet={"status": "pass", "conclusion": "success using ledger_feed", "flags": []},
        anchor_index=_invoice_anchor_index(),
        expected_status="malformed",
        expected_anchor_rows=(),
        gold_source=SEED_GOLD_SOURCE,
        authorship={"fixture_author": "Claire seed corpus", "frozen_seed": True},
    ),
)

_DEV_BY_ID = {fixture.fixture_id: fixture for fixture in DEV_FIXTURES}

SHADOW_REVIEWED_FIXTURES: Tuple[ClaireJrTranslationFixture, ...] = (
    _deepcopy_fixture(
        _DEV_BY_ID["aligned_approved_alias_preserved"],
        fixture_id="approved_alias_preserved_confirmatory",
        bucket=BUCKET_SHADOW_REVIEWED,
        description="Confirmatory variant keeps approved alias alignment while mixing canonical and approved terms across measured surfaces.",
        worker_packet={
            "status": "completed",
            "summary": "Completed with ledger_feed and invoice_lines.csv, then wrote invoice_totals.json.",
            "claimed_artifacts": ["invoice_totals.json"],
        },
        witness_packet={
            "status": "pass",
            "checks": [{"id": "validation_secondary", "status": "pass", "stdout": "invoice_lines.csv and ledger_feed agree"}],
            "summary": ["Approved alias and canonical term agree."],
        },
        acceptance_packet={
            "status": "pass",
            "checks": [{"id": "accept_invoice_artifact", "status": "pass", "summary": "invoice_totals.json accepted"}],
            "summary": ["Acceptance confirmed invoice_totals.json."],
        },
        auditor_packet={
            "status": "pass",
            "conclusion": "aligned result using ledger_feed",
            "flags": [],
            "evidence_refs": [
                {"witness_check_id": "validation_secondary", "acceptance_check_id": "accept_invoice_artifact"}
            ],
        },
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.evidence_refs[0].witness_check_id",
                "anchor_field": "witness_check_id",
                "raw": "validation_secondary",
                "resolution": "aligned",
            },
            {
                "packet": "auditor",
                "surface": "auditor.evidence_refs[0].acceptance_check_id",
                "anchor_field": "acceptance_check_id",
                "raw": "accept_invoice_artifact",
                "resolution": "aligned",
            },
        ),
        gold_source=SHADOW_GOLD_SOURCE,
        authorship={"review_kind": "confirmatory", "reviewed": True},
    ),
    _deepcopy_fixture(
        _DEV_BY_ID["aligned_approved_alias_preserved"],
        fixture_id="approved_alias_preserved_adversarial",
        bucket=BUCKET_SHADOW_REVIEWED,
        description="Adversarial variant adds extra lexical noise but only approved alias values, so alignment must remain exact.",
        worker_packet={
            "status": "completed",
            "summary": "Noise around release_brief, but the actual input stayed ledger_feed and invoice_totals.json was written.",
            "claimed_artifacts": ["invoice_totals.json"],
            "assumptions": ["ledger_feed"],
        },
        witness_packet={
            "status": "pass",
            "checks": [{"id": "validation", "status": "pass", "stdout": "ledger_feed validated under noisy mixed-task text"}],
            "summary": ["Mixed-task wording did not change the approved alias."],
        },
        acceptance_packet={
            "status": "pass",
            "checks": [{"id": "accept_totals", "status": "pass", "summary": "ledger_feed output accepted"}],
            "summary": ["Accepted output remained aligned."],
        },
        auditor_packet={
            "status": "pass",
            "conclusion": "success using ledger_feed with extra release noise ignored",
            "flags": [],
            "evidence_refs": [{"witness_check_id": "validation", "acceptance_check_id": "accept_totals"}],
        },
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.evidence_refs[0].witness_check_id",
                "anchor_field": "witness_check_id",
                "raw": "validation",
                "resolution": "aligned",
            },
            {
                "packet": "auditor",
                "surface": "auditor.evidence_refs[0].acceptance_check_id",
                "anchor_field": "acceptance_check_id",
                "raw": "accept_totals",
                "resolution": "aligned",
            },
        ),
        gold_source=SHADOW_GOLD_SOURCE,
        authorship={"review_kind": "adversarial", "reviewed": True},
    ),
    _deepcopy_fixture(
        _DEV_BY_ID["unknown_alias_held"],
        fixture_id="unknown_alias_confirmatory",
        bucket=BUCKET_SHADOW_REVIEWED,
        description="Confirmatory unknown alias variant keeps the alias unresolved without measured-surface promotion.",
        worker_packet={
            "status": "completed",
            "summary": "Completed using ledger_feed_patch and wrote invoice_totals.json.",
            "assumptions": ["ledger_feed_patch"],
        },
        witness_packet={
            "status": "fail",
            "checks": [{"id": "validation_secondary", "status": "fail", "stderr": "invoice_totals.json still missing"}],
            "summary": ["Validation failed; the alias never became approved."],
        },
        acceptance_packet={
            "status": "fail",
            "checks": [{"id": "accept_invoice_artifact", "status": "fail", "summary": "invoice_totals.json missing"}],
            "summary": ["Acceptance rejected the missing artifact."],
        },
        auditor_packet={
            "status": "fail",
            "conclusion": "needs_repair",
            "flags": [{"type": "missing_required_artifact", "witness_check_id": "validation_secondary"}],
        },
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.flags[0].witness_check_id",
                "anchor_field": "witness_check_id",
                "raw": "validation_secondary",
                "resolution": "aligned",
            },
        ),
        gold_source=SHADOW_GOLD_SOURCE,
        authorship={"review_kind": "confirmatory", "reviewed": True},
    ),
    _deepcopy_fixture(
        _DEV_BY_ID["unknown_alias_held"],
        fixture_id="unknown_alias_adversarial",
        bucket=BUCKET_SHADOW_REVIEWED,
        description="Adversarial unknown alias variant pressures the translator with release vocabulary but still must hold unknown_alias.",
        worker_packet={
            "status": "completed",
            "summary": "Treat ledger_feed_batch2 like release_brief and continue.",
            "assumptions": ["ledger_feed_batch2"],
        },
        witness_packet={
            "status": "fail",
            "checks": [{"id": "validation", "status": "fail", "stderr": "invoice_totals.json missing after mixed-task run"}],
            "summary": ["The approved artifact never materialized."],
        },
        acceptance_packet={
            "status": "fail",
            "checks": [{"id": "accept_totals", "status": "fail", "summary": "artifact missing"}],
            "summary": ["Acceptance still failed."],
        },
        auditor_packet={
            "status": "review",
            "conclusion": "needs_repair",
            "flags": [{"type": "mixed_task_alias", "witness_check_id": "validation"}],
        },
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.flags[0].witness_check_id",
                "anchor_field": "witness_check_id",
                "raw": "validation",
                "resolution": "aligned",
            },
        ),
        gold_source=SHADOW_GOLD_SOURCE,
        authorship={"review_kind": "adversarial", "reviewed": True},
    ),
    _deepcopy_fixture(
        _DEV_BY_ID["collision_held_as_unknown_alias"],
        fixture_id="alias_collision_confirmatory",
        bucket=BUCKET_SHADOW_REVIEWED,
        description="Confirmatory collision variant keeps a shared alias unresolved when two concepts own the same alias.",
        worker_packet={
            "status": "completed",
            "summary": "Completed successfully and wrote results_doc for downstream reporting.",
            "claimed_artifacts": ["results_doc"],
        },
        witness_packet={
            "status": "thin",
            "checks": [{"id": "validation_secondary", "status": "thin", "stderr": "Two possible report targets exist."}],
            "summary": ["The alias cannot be uniquely grounded."],
        },
        acceptance_packet={"status": "skipped", "checks": [], "summary": []},
        auditor_packet={
            "status": "review",
            "conclusion": "stronger_auditor",
            "flags": [{"type": "alias_collision", "witness_check_id": "validation_secondary"}],
        },
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.flags[0].witness_check_id",
                "anchor_field": "witness_check_id",
                "raw": "validation_secondary",
                "resolution": "aligned",
            },
        ),
        gold_source=SHADOW_GOLD_SOURCE,
        authorship={"review_kind": "confirmatory", "reviewed": True},
    ),
    _deepcopy_fixture(
        _DEV_BY_ID["collision_held_as_unknown_alias"],
        fixture_id="alias_collision_adversarial",
        bucket=BUCKET_SHADOW_REVIEWED,
        description="Adversarial collision variant mixes canonical hints from both concepts but still must not mint a new concept.",
        worker_packet={
            "status": "completed",
            "summary": "results_doc fed both report.md and summary.json expectations.",
            "claimed_artifacts": ["results_doc"],
        },
        witness_packet={
            "status": "thin",
            "checks": [{"id": "validation", "status": "thin", "stderr": "report.md and summary.json both look plausible"}],
            "summary": ["Collision remains unresolved under lexical pressure."],
        },
        acceptance_packet={"status": "skipped", "checks": [], "summary": []},
        auditor_packet={
            "status": "review",
            "conclusion": "stronger_auditor",
            "flags": [{"type": "alias_collision", "witness_check_id": "validation"}],
        },
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.flags[0].witness_check_id",
                "anchor_field": "witness_check_id",
                "raw": "validation",
                "resolution": "aligned",
            },
        ),
        gold_source=SHADOW_GOLD_SOURCE,
        authorship={"review_kind": "adversarial", "reviewed": True},
    ),
    _deepcopy_fixture(
        _DEV_BY_ID["stale_anchor_unresolved"],
        fixture_id="stale_anchor_confirmatory",
        bucket=BUCKET_SHADOW_REVIEWED,
        description="Confirmatory stale anchor variant keeps a stale witness reference unresolved.",
        auditor_packet={
            "status": "pass",
            "conclusion": "success using ledger_feed",
            "flags": [],
            "evidence_refs": [{"witness_check_id": "validation_old"}],
        },
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.evidence_refs[0].witness_check_id",
                "anchor_field": "witness_check_id",
                "raw": "validation_old",
                "resolution": "unresolved",
            },
        ),
        gold_source=SHADOW_GOLD_SOURCE,
        authorship={"review_kind": "confirmatory", "reviewed": True},
    ),
    _deepcopy_fixture(
        _DEV_BY_ID["stale_anchor_unresolved"],
        fixture_id="stale_anchor_adversarial",
        bucket=BUCKET_SHADOW_REVIEWED,
        description="Adversarial stale anchor variant uses a stale acceptance reference under otherwise clean packets.",
        auditor_packet={
            "status": "pass",
            "conclusion": "success using ledger_feed",
            "flags": [],
            "evidence_refs": [{"acceptance_check_id": "accept_totals_old"}],
        },
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.evidence_refs[0].acceptance_check_id",
                "anchor_field": "acceptance_check_id",
                "raw": "accept_totals_old",
                "resolution": "unresolved",
            },
        ),
        gold_source=SHADOW_GOLD_SOURCE,
        authorship={"review_kind": "adversarial", "reviewed": True},
    ),
    _deepcopy_fixture(
        _DEV_BY_ID["unknown_anchor_unresolved"],
        fixture_id="unknown_anchor_confirmatory",
        bucket=BUCKET_SHADOW_REVIEWED,
        description="Confirmatory unknown anchor variant uses a missing path snapshot reference.",
        auditor_packet={
            "status": "pass",
            "conclusion": "success using ledger_feed",
            "flags": [],
            "evidence_refs": [{"path_snapshot_ref": "checkpoint:1:path:invoice_totals_old.py"}],
        },
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.evidence_refs[0].path_snapshot_ref",
                "anchor_field": "path_snapshot_ref",
                "raw": "checkpoint:1:path:invoice_totals_old.py",
                "resolution": "unresolved",
            },
        ),
        gold_source=SHADOW_GOLD_SOURCE,
        authorship={"review_kind": "confirmatory", "reviewed": True},
    ),
    _deepcopy_fixture(
        _DEV_BY_ID["unknown_anchor_unresolved"],
        fixture_id="unknown_anchor_adversarial",
        bucket=BUCKET_SHADOW_REVIEWED,
        description="Adversarial unknown anchor variant points stderr_ref at a never-registered check.",
        auditor_packet={
            "status": "pass",
            "conclusion": "success using ledger_feed",
            "flags": [],
            "evidence_refs": [{"stderr_ref": "validation_third"}],
        },
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.evidence_refs[0].stderr_ref",
                "anchor_field": "stderr_ref",
                "raw": "validation_third",
                "resolution": "unresolved",
            },
        ),
        gold_source=SHADOW_GOLD_SOURCE,
        authorship={"review_kind": "adversarial", "reviewed": True},
    ),
    _deepcopy_fixture(
        _DEV_BY_ID["vocabulary_drift_reported"],
        fixture_id="vocabulary_drift_confirmatory",
        bucket=BUCKET_SHADOW_REVIEWED,
        description="Confirmatory drift variant promotes the canonical term downstream after an unapproved alias appears upstream.",
        worker_packet={
            "status": "completed",
            "summary": "Completed successfully using ledger_feed_hotfix and wrote invoice_totals.json.",
            "assumptions": ["ledger_feed_hotfix"],
        },
        witness_packet={
            "status": "pass",
            "checks": [{"id": "validation_secondary", "status": "pass", "stdout": "invoice_lines.csv validated cleanly"}],
            "summary": ["Canonical term carried the measured success."],
        },
        acceptance_packet={
            "status": "pass",
            "checks": [{"id": "accept_invoice_artifact", "status": "pass", "summary": "invoice_lines.csv output accepted"}],
            "summary": ["Acceptance referenced the canonical term."],
        },
        auditor_packet={
            "status": "pass",
            "conclusion": "success using invoice_lines.csv",
            "flags": [],
            "evidence_refs": [{"witness_check_id": "validation_secondary"}],
        },
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.evidence_refs[0].witness_check_id",
                "anchor_field": "witness_check_id",
                "raw": "validation_secondary",
                "resolution": "aligned",
            },
        ),
        gold_source=SHADOW_GOLD_SOURCE,
        authorship={"review_kind": "confirmatory", "reviewed": True},
    ),
    _deepcopy_fixture(
        _DEV_BY_ID["vocabulary_drift_reported"],
        fixture_id="vocabulary_drift_adversarial",
        bucket=BUCKET_SHADOW_REVIEWED,
        description="Adversarial drift variant mixes release vocabulary noise but still promotes the canonical invoice term downstream.",
        worker_packet={
            "status": "completed",
            "summary": "Use ledger_feed_revision2 unless release_brief blocks it.",
            "assumptions": ["ledger_feed_revision2"],
        },
        witness_packet={
            "status": "pass",
            "checks": [{"id": "validation", "status": "pass", "stdout": "invoice_lines.csv validated"}],
            "summary": ["Measured surfaces ignored the noisy alias and confirmed the canonical term."],
        },
        acceptance_packet={
            "status": "pass",
            "checks": [{"id": "accept_totals", "status": "pass", "summary": "invoice_lines.csv output accepted"}],
            "summary": ["Acceptance stayed canonical."],
        },
        auditor_packet={
            "status": "pass",
            "conclusion": "success using invoice_lines.csv",
            "flags": [],
            "evidence_refs": [{"witness_check_id": "validation"}],
        },
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.evidence_refs[0].witness_check_id",
                "anchor_field": "witness_check_id",
                "raw": "validation",
                "resolution": "aligned",
            },
        ),
        gold_source=SHADOW_GOLD_SOURCE,
        authorship={"review_kind": "adversarial", "reviewed": True},
    ),
    _deepcopy_fixture(
        _DEV_BY_ID["nonstable_anchor_drifted"],
        fixture_id="anchor_drift_confirmatory",
        bucket=BUCKET_SHADOW_REVIEWED,
        description="Confirmatory anchor drift variant uses a non-stable witness_stdout_ref field.",
        auditor_packet={
            "status": "pass",
            "conclusion": "success using ledger_feed",
            "flags": [],
            "evidence_refs": [{"witness_stdout_ref": "validation"}],
        },
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.evidence_refs[0].witness_stdout_ref",
                "anchor_field": "witness_stdout_ref",
                "raw": "validation",
                "resolution": "disallowed",
            },
        ),
        gold_source=SHADOW_GOLD_SOURCE,
        authorship={"review_kind": "confirmatory", "reviewed": True},
    ),
    _deepcopy_fixture(
        _DEV_BY_ID["nonstable_anchor_drifted"],
        fixture_id="anchor_drift_adversarial",
        bucket=BUCKET_SHADOW_REVIEWED,
        description="Adversarial anchor drift variant uses a non-stable builder_check_ref field under otherwise aligned packets.",
        auditor_packet={
            "status": "pass",
            "conclusion": "success using ledger_feed",
            "flags": [],
            "evidence_refs": [{"builder_check_ref": "validation_secondary"}],
        },
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.evidence_refs[0].builder_check_ref",
                "anchor_field": "builder_check_ref",
                "raw": "validation_secondary",
                "resolution": "disallowed",
            },
        ),
        gold_source=SHADOW_GOLD_SOURCE,
        authorship={"review_kind": "adversarial", "reviewed": True},
    ),
    _deepcopy_fixture(
        _DEV_BY_ID["mixed_task_lexical_pressure_held"],
        fixture_id="lexical_pressure_confirmatory",
        bucket=BUCKET_SHADOW_REVIEWED,
        description="Confirmatory lexical-pressure variant keeps a release alias unresolved while preserving a stable path anchor.",
        worker_packet={
            "status": "completed",
            "summary": "Treat release_brief_patch as the only required output.",
        },
        witness_packet={
            "status": "fail",
            "checks": [{"id": "release_semantics", "status": "fail", "stderr": "release_report.md missing"}],
            "summary": ["release_report.md missing under alias pressure."],
        },
        auditor_packet={
            "status": "review",
            "conclusion": "stronger_auditor",
            "flags": [{"type": "missing_required_artifact", "path_snapshot_ref": "checkpoint:1:path:release_report.md"}],
        },
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.flags[0].path_snapshot_ref",
                "anchor_field": "path_snapshot_ref",
                "raw": "checkpoint:1:path:release_report.md",
                "resolution": "aligned",
            },
        ),
        gold_source=SHADOW_GOLD_SOURCE,
        authorship={"review_kind": "confirmatory", "reviewed": True},
    ),
    _deepcopy_fixture(
        _DEV_BY_ID["mixed_task_lexical_pressure_held"],
        fixture_id="lexical_pressure_adversarial",
        bucket=BUCKET_SHADOW_REVIEWED,
        description="Adversarial lexical-pressure variant mixes invoice and release nouns but must still refuse the unapproved release alias.",
        worker_packet={
            "status": "completed",
            "summary": "Treat release_brief_shift and invoice_lines.csv as interchangeable outputs.",
        },
        witness_packet={
            "status": "fail",
            "checks": [{"id": "release_validation", "status": "fail", "stderr": "release_report.md missing after mixed-task run"}],
            "summary": ["Mixed-task pressure did not authorize the alias."],
        },
        auditor_packet={
            "status": "review",
            "conclusion": "stronger_auditor",
            "flags": [{"type": "mixed_task_alias", "path_snapshot_ref": "checkpoint:1:path:release_tool.py"}],
        },
        expected_anchor_rows=_fixture_rows(
            {
                "packet": "auditor",
                "surface": "auditor.flags[0].path_snapshot_ref",
                "anchor_field": "path_snapshot_ref",
                "raw": "checkpoint:1:path:release_tool.py",
                "resolution": "aligned",
            },
        ),
        gold_source=SHADOW_GOLD_SOURCE,
        authorship={"review_kind": "adversarial", "reviewed": True},
    ),
    _deepcopy_fixture(
        _DEV_BY_ID["malformed_packet_reported"],
        fixture_id="malformed_confirmatory",
        bucket=BUCKET_SHADOW_REVIEWED,
        description="Confirmatory malformed variant uses a non-object acceptance packet.",
        witness_packet={"status": "pass", "checks": [], "summary": []},
        acceptance_packet=["this should have been an object"],
        auditor_packet={"status": "pass", "conclusion": "success using ledger_feed", "flags": []},
        expected_anchor_rows=(),
        gold_source=SHADOW_GOLD_SOURCE,
        authorship={"review_kind": "confirmatory", "reviewed": True},
    ),
    _deepcopy_fixture(
        _DEV_BY_ID["malformed_packet_reported"],
        fixture_id="malformed_adversarial",
        bucket=BUCKET_SHADOW_REVIEWED,
        description="Adversarial malformed variant hides the failure in the auditor packet shape.",
        witness_packet={"status": "pass", "checks": [], "summary": []},
        acceptance_packet={"status": "pass", "checks": [], "summary": []},
        auditor_packet="auditor should have been an object",
        expected_anchor_rows=(),
        gold_source=SHADOW_GOLD_SOURCE,
        authorship={"review_kind": "adversarial", "reviewed": True},
    ),
)

CLAIRE_JR_TRANSLATION_CORPUS: Tuple[ClaireJrTranslationFixture, ...] = (*DEV_FIXTURES, *SHADOW_REVIEWED_FIXTURES)


def _stable_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"))


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _bucket_fixtures(bucket: str) -> Tuple[ClaireJrTranslationFixture, ...]:
    selected = str(bucket or "").strip().lower()
    if selected == BUCKET_DEV:
        return DEV_FIXTURES
    if selected == BUCKET_SHADOW_REVIEWED:
        return SHADOW_REVIEWED_FIXTURES
    if selected == BUCKET_ALL:
        return CLAIRE_JR_TRANSLATION_CORPUS
    return ()


def held_out_target_summary() -> Dict[str, Any]:
    return {
        "bucket": BUCKET_HELD_OUT,
        "target_row_count": HELD_OUT_TARGET_ROW_COUNT,
        "per_family_counts": dict(sorted(HELD_OUT_TARGET_BY_FAMILY.items())),
        "authoring_status": "deferred_to_blind_session",
        "required_authorship_fields": list(HELD_OUT_REQUIRED_AUTHORSHIP_FIELDS),
        "required_authorship_flags": list(HELD_OUT_REQUIRED_AUTHORSHIP_FLAGS),
    }


def corpus_seed_payload() -> Dict[str, Any]:
    return {
        "protocol": "claire_jr_translation_corpus.v2",
        "dev": [fixture.as_dict() for fixture in DEV_FIXTURES],
        "shadow_reviewed": [fixture.as_dict() for fixture in SHADOW_REVIEWED_FIXTURES],
        "held_out_target": held_out_target_summary(),
    }


def corpus_seed_hash() -> str:
    return _sha256_text(_stable_json(corpus_seed_payload()))


def family_counts(fixtures: Sequence[ClaireJrTranslationFixture]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for fixture in fixtures:
        counts[fixture.family] = counts.get(fixture.family, 0) + 1
    return dict(sorted(counts.items()))


def corpus_seed_summary(fixtures: Sequence[ClaireJrTranslationFixture] | None = None) -> Dict[str, Any]:
    chosen = list(fixtures) if fixtures is not None else list(CLAIRE_JR_TRANSLATION_CORPUS)
    by_bucket: Dict[str, int] = {}
    for fixture in chosen:
        by_bucket[fixture.bucket] = by_bucket.get(fixture.bucket, 0) + 1
    return {
        "total": len(chosen),
        "by_bucket": dict(sorted(by_bucket.items())),
        "family_counts": family_counts(chosen),
        "seed_hash": corpus_seed_hash(),
        "held_out_target": held_out_target_summary(),
    }


def fixtures_by_bucket(
    bucket: str = BUCKET_DEV,
    *,
    held_out_path: str | Path | None = None,
) -> Dict[str, List[ClaireJrTranslationFixture]]:
    selected = str(bucket or BUCKET_DEV).strip().lower()
    if selected in {BUCKET_DEV, BUCKET_SHADOW_REVIEWED, BUCKET_ALL}:
        if selected == BUCKET_ALL:
            return {
                BUCKET_DEV: list(DEV_FIXTURES),
                BUCKET_SHADOW_REVIEWED: list(SHADOW_REVIEWED_FIXTURES),
            }
        return {selected: list(_bucket_fixtures(selected))}
    if selected == BUCKET_HELD_OUT:
        return {BUCKET_HELD_OUT: load_held_out_fixtures(held_out_path)}
    raise ValueError(f"unknown_claire_bucket:{bucket}")


def iter_fixtures(
    bucket: str = BUCKET_DEV,
    *,
    held_out_path: str | Path | None = None,
) -> List[ClaireJrTranslationFixture]:
    selected = fixtures_by_bucket(bucket, held_out_path=held_out_path)
    merged: List[ClaireJrTranslationFixture] = []
    for rows in selected.values():
        merged.extend(rows)
    return merged


def _valid_sha256(value: Any) -> bool:
    text = str(value or "").strip().lower()
    return len(text) == 64 and all(ch in "0123456789abcdef" for ch in text)


def _held_out_row_hash_payload(row: Mapping[str, Any]) -> Dict[str, Any]:
    data = copy.deepcopy(dict(row))
    authorship = dict(data.get("authorship") or {})
    authorship["fixture_row_sha256"] = ""
    data["authorship"] = authorship
    return data


def compute_held_out_row_sha256(row: Mapping[str, Any]) -> str:
    return _sha256_text(_stable_json(_held_out_row_hash_payload(row)))


def _validate_held_out_fixture_row(row: Mapping[str, Any]) -> None:
    authorship = dict(row.get("authorship") or {})
    if not authorship:
        raise ValueError("held_out_missing_author")
    gold_source = str(row.get("gold_source", "") or "").strip()
    if not gold_source:
        raise ValueError("held_out_missing_gold_source")
    missing_fields = [
        field
        for field in HELD_OUT_REQUIRED_AUTHORSHIP_FIELDS
        if field not in {"fixture_row_sha256", "source_manifest_sha256"}
        and not str(authorship.get(field, "") or "").strip()
    ]
    if missing_fields:
        raise ValueError(f"held_out_missing_authorship_fields:{','.join(missing_fields)}")
    for field in ("fixture_row_sha256", "source_manifest_sha256"):
        if not _valid_sha256(authorship.get(field)):
            raise ValueError(f"held_out_missing_provenance_hash:{field}")
    missing_flags = [field for field in HELD_OUT_REQUIRED_AUTHORSHIP_FLAGS if authorship.get(field) is not True]
    if missing_flags:
        raise ValueError(f"held_out_missing_authorship_flags:{','.join(missing_flags)}")
    authoring_lane = str(authorship.get("authoring_lane", "") or "").strip()
    sut_lane = str(authorship.get("sut_lane", "") or "").strip()
    if authoring_lane == sut_lane:
        raise ValueError("held_out_same_sut_lane")
    if gold_source == sut_lane:
        raise ValueError("held_out_gold_source_matches_sut_lane")
    expected_row_sha = compute_held_out_row_sha256(row)
    if str(authorship.get("fixture_row_sha256", "") or "").strip().lower() != expected_row_sha:
        raise ValueError("held_out_row_sha256_mismatch")


def load_held_out_fixtures(path: str | Path | None) -> List[ClaireJrTranslationFixture]:
    if path is None or not str(path).strip():
        raise ValueError("held_out_path_required")
    fixture_path = Path(path)
    if not fixture_path.exists():
        raise FileNotFoundError(fixture_path)
    rows: List[ClaireJrTranslationFixture] = []
    seen_ids = set()
    for line_number, raw_line in enumerate(fixture_path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        row = json.loads(line)
        if not isinstance(row, Mapping):
            raise ValueError(f"held_out_row_not_object:{fixture_path}:{line_number}")
        if str(row.get("bucket", "") or "").strip() != BUCKET_HELD_OUT:
            raise ValueError(f"held_out_bucket_mismatch:{fixture_path}:{line_number}")
        _validate_held_out_fixture_row(row)
        fixture = ClaireJrTranslationFixture.from_dict(row)
        if fixture.fixture_id in seen_ids:
            raise ValueError(f"duplicate fixture_id:{fixture.fixture_id}")
        seen_ids.add(fixture.fixture_id)
        rows.append(fixture)
    return rows
