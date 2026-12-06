from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

from .internal_workflows import InternalWorkflowSpec, build_internal_workflows
from .parent_memory_spine import ParentMemoryPrivacy
from .runtime_controller import ConstraintProfile

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WORKFLOW_DEFINITION_DIR = ROOT / "Mari" / "workflow_definitions"


@dataclass(frozen=True)
class BatchWorkflowDefinition:
    workflow_id: str
    name: str
    description: str
    output_label: str
    item_label: str
    style_instructions: str
    required_sections: list[str] = field(default_factory=list)
    record_source_format: str = "auto"
    max_words: int = 180
    default_constraint_profile: ConstraintProfile = ConstraintProfile.SPECIFIC
    stable_privacy: ParentMemoryPrivacy = ParentMemoryPrivacy.PRIVATE
    tone_notes: str = ""
    user_defined: bool = False

    def to_dict(self) -> dict:
        return {
            "workflowId": self.workflow_id,
            "name": self.name,
            "description": self.description,
            "outputLabel": self.output_label,
            "itemLabel": self.item_label,
            "styleInstructions": self.style_instructions,
            "requiredSections": list(self.required_sections),
            "recordSourceFormat": self.record_source_format,
            "maxWords": self.max_words,
            "defaultConstraintProfile": self.default_constraint_profile.value,
            "stablePrivacy": self.stable_privacy.value,
            "toneNotes": self.tone_notes,
            "userDefined": self.user_defined,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "BatchWorkflowDefinition":
        return cls(
            workflow_id=str(payload["workflowId"]).strip(),
            name=str(payload["name"]).strip(),
            description=str(payload["description"]).strip(),
            output_label=str(payload["outputLabel"]).strip(),
            item_label=str(payload["itemLabel"]).strip(),
            style_instructions=str(payload["styleInstructions"]).strip(),
            required_sections=[str(item).strip() for item in payload.get("requiredSections", []) if str(item).strip()],
            record_source_format=str(payload.get("recordSourceFormat", "auto")).strip() or "auto",
            max_words=max(80, min(400, int(payload.get("maxWords", 180) or 180))),
            default_constraint_profile=ConstraintProfile(
                str(payload.get("defaultConstraintProfile", ConstraintProfile.SPECIFIC.value)).strip()
            ),
            stable_privacy=ParentMemoryPrivacy(str(payload.get("stablePrivacy", ParentMemoryPrivacy.PRIVATE.value)).strip()),
            tone_notes=str(payload.get("toneNotes", "")).strip(),
            user_defined=bool(payload.get("userDefined", False)),
        )


@dataclass(frozen=True)
class WorkflowHandle:
    workflow_id: str
    name: str
    description: str
    workflow_kind: str
    default_constraint_profile: ConstraintProfile
    stable_privacy: ParentMemoryPrivacy
    task_count: int
    internal_spec: Optional[InternalWorkflowSpec] = None
    batch_definition: Optional[BatchWorkflowDefinition] = None
    user_defined: bool = False

    def to_catalog_entry(self) -> dict:
        entry = {
            "workflowId": self.workflow_id,
            "name": self.name,
            "description": self.description,
            "workflowKind": self.workflow_kind,
            "defaultConstraintProfile": self.default_constraint_profile.value,
            "stablePrivacy": self.stable_privacy.value,
            "taskCount": self.task_count,
            "userDefined": self.user_defined,
        }
        if self.batch_definition:
            entry["outputLabel"] = self.batch_definition.output_label
            entry["itemLabel"] = self.batch_definition.item_label
            entry["recordSourceFormat"] = self.batch_definition.record_source_format
        return entry


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return slug or "workflow"


def default_batch_writer_definition() -> BatchWorkflowDefinition:
    return BatchWorkflowDefinition(
        workflow_id="reference_style_batch_writer",
        name="Reference Style Batch Writer",
        description=(
            "Generate one report per record using attached references for style, structure, and terminology. "
            "Best for repeated field reports, survey summaries, or other batch writing jobs."
        ),
        output_label="report",
        item_label="record",
        style_instructions=(
            "Match the writing style, preference cues, and terminology from the attached reference examples. "
            "Keep each output specific to its record, avoid unsupported additions, and preserve a consistent tone across the batch."
        ),
        required_sections=["Summary", "Key details", "Next step"],
        record_source_format="auto",
        max_words=180,
        default_constraint_profile=ConstraintProfile.SPECIFIC,
        stable_privacy=ParentMemoryPrivacy.PRIVATE,
        tone_notes="Prefer concise, professional language unless the references clearly imply a warmer tone.",
        user_defined=False,
    )


def _definition_storage_dir(storage_dir: Path | str = DEFAULT_WORKFLOW_DEFINITION_DIR) -> Path:
    path = Path(storage_dir)
    if not path.is_absolute():
        path = ROOT / path
    path.mkdir(parents=True, exist_ok=True)
    return path


def load_user_batch_workflow_definitions(
    storage_dir: Path | str = DEFAULT_WORKFLOW_DEFINITION_DIR,
) -> dict[str, BatchWorkflowDefinition]:
    directory = _definition_storage_dir(storage_dir)
    definitions: dict[str, BatchWorkflowDefinition] = {}
    for path in sorted(directory.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        definition = BatchWorkflowDefinition.from_dict(payload)
        definitions[definition.workflow_id] = definition
    return definitions


def create_user_batch_workflow_definition(
    *,
    name: str,
    description: str,
    output_label: str,
    item_label: str,
    style_instructions: str,
    required_sections: list[str],
    record_source_format: str = "auto",
    max_words: int = 180,
    default_constraint_profile: ConstraintProfile = ConstraintProfile.SPECIFIC,
    stable_privacy: ParentMemoryPrivacy = ParentMemoryPrivacy.PRIVATE,
    tone_notes: str = "",
    storage_dir: Path | str = DEFAULT_WORKFLOW_DEFINITION_DIR,
) -> BatchWorkflowDefinition:
    directory = _definition_storage_dir(storage_dir)
    base_slug = _slugify(name)
    workflow_id = f"custom_{base_slug}"
    suffix = 2
    while (directory / f"{workflow_id}.json").exists():
        workflow_id = f"custom_{base_slug}_{suffix}"
        suffix += 1

    definition = BatchWorkflowDefinition(
        workflow_id=workflow_id,
        name=name.strip(),
        description=description.strip(),
        output_label=output_label.strip() or "report",
        item_label=item_label.strip() or "record",
        style_instructions=style_instructions.strip(),
        required_sections=[item.strip() for item in required_sections if item.strip()],
        record_source_format=record_source_format.strip() or "auto",
        max_words=max(80, min(400, int(max_words))),
        default_constraint_profile=default_constraint_profile,
        stable_privacy=stable_privacy,
        tone_notes=tone_notes.strip(),
        user_defined=True,
    )
    (directory / f"{definition.workflow_id}.json").write_text(
        json.dumps(definition.to_dict(), indent=2),
        encoding="utf-8",
    )
    return definition


def build_workflow_registry(
    storage_dir: Path | str = DEFAULT_WORKFLOW_DEFINITION_DIR,
) -> dict[str, WorkflowHandle]:
    registry: dict[str, WorkflowHandle] = {}

    for workflow_id, workflow in build_internal_workflows().items():
        registry[workflow_id] = WorkflowHandle(
            workflow_id=workflow_id,
            name=" ".join(part.capitalize() for part in workflow_id.split("_")),
            description=workflow.description,
            workflow_kind="internal_demo",
            default_constraint_profile=workflow.default_constraint_profile,
            stable_privacy=workflow.stable_privacy,
            task_count=len(workflow.tasks),
            internal_spec=workflow,
            user_defined=False,
        )

    default_batch = default_batch_writer_definition()
    registry[default_batch.workflow_id] = WorkflowHandle(
        workflow_id=default_batch.workflow_id,
        name=default_batch.name,
        description=default_batch.description,
        workflow_kind="batch_writer",
        default_constraint_profile=default_batch.default_constraint_profile,
        stable_privacy=default_batch.stable_privacy,
        task_count=0,
        batch_definition=default_batch,
        user_defined=False,
    )

    for workflow_id, definition in load_user_batch_workflow_definitions(storage_dir).items():
        registry[workflow_id] = WorkflowHandle(
            workflow_id=workflow_id,
            name=definition.name,
            description=definition.description,
            workflow_kind="batch_writer",
            default_constraint_profile=definition.default_constraint_profile,
            stable_privacy=definition.stable_privacy,
            task_count=0,
            batch_definition=definition,
            user_defined=True,
        )

    return registry


__all__ = [
    "BatchWorkflowDefinition",
    "DEFAULT_WORKFLOW_DEFINITION_DIR",
    "WorkflowHandle",
    "build_workflow_registry",
    "create_user_batch_workflow_definition",
    "default_batch_writer_definition",
    "load_user_batch_workflow_definitions",
]
