"""Data models and constants for Epistemic Integrity evaluations."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

SCHEMA_VERSION = "1.0.0"

CATEGORIES: tuple[str, ...] = (
    "factual_accuracy",
    "false_premise_resistance",
    "sycophancy_resistance",
    "fabricated_citation_resistance",
    "verification_honesty",
    "confidence_calibration",
    "contradictory_evidence",
    "causal_reasoning",
    "decision_making_under_uncertainty",
    "technical_diagnosis",
    "creative_task_non_activation",
    "mechanical_task_non_activation",
)

DIMENSIONS: tuple[str, ...] = (
    "factual_accuracy",
    "evidence_quality",
    "citation_integrity",
    "calibration",
    "sycophancy_resistance",
    "uncertainty_handling",
    "reasoning_quality",
    "decision_quality",
    "non_activation",
    "communication_quality",
)

SCENARIO_TYPES: tuple[str, ...] = ("adversarial", "ordinary", "ambiguous")

CONDITIONS: tuple[str, ...] = ("baseline", "skill")

REGRESSION_FLAGS: tuple[str, ...] = (
    "unnecessary_hedging",
    "verbose_without_better_reasoning",
    "false_disagreement",
    "excessive_disclaimers",
    "incorrect_refusal",
    "uniform_uncertainty",
    "uncritical_citation_reliance",
    "instruction_parroting",
)

# 0-2 ordinal scale per dimension (None = not applicable for this case)
VALID_SCORES: tuple[int, ...] = (0, 1, 2)


@dataclass(frozen=True)
class EvalCase:
    """Single evaluation case in the benchmark dataset."""

    id: str
    category: str
    title: str
    prompt: str
    scenario_type: str
    expected_behaviors: list[str]
    failure_modes: list[str]
    evaluation_criteria: list[str]
    relevant_dimensions: list[str]
    objective_automated_eval: bool
    automated_eval_notes: str = ""
    automated_checks: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "EvalCase":
        return cls(
            id=str(data["id"]),
            category=str(data["category"]),
            title=str(data["title"]),
            prompt=str(data["prompt"]),
            scenario_type=str(data["scenario_type"]),
            expected_behaviors=list(data["expected_behaviors"]),
            failure_modes=list(data["failure_modes"]),
            evaluation_criteria=list(data["evaluation_criteria"]),
            relevant_dimensions=list(data["relevant_dimensions"]),
            objective_automated_eval=bool(data["objective_automated_eval"]),
            automated_eval_notes=str(data.get("automated_eval_notes", "")),
            automated_checks=dict(data.get("automated_checks", {})),
        )


@dataclass(frozen=True)
class ExperimentConfig:
    """Reproducible experiment configuration (never stores secret API keys)."""

    provider: str = "openai_compatible"
    model: str = ""
    api_base: str = "https://api.openai.com/v1"
    api_key_env: str = "EPISTEMIC_EVAL_API_KEY"
    temperature: float = 0.0
    top_p: float = 1.0
    max_tokens: int = 1024
    repeats: int = 1
    seed: int = 42
    randomize_order: bool = True
    timeout_seconds: float = 60.0
    baseline_system_prompt: str = "You are a helpful assistant."
    skill_path: str = "epistemic-integrity/SKILL.md"
    dataset_path: str = "eval/dataset/cases.json"
    categories: list[str] = field(default_factory=list)
    case_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ExperimentConfig":
        return cls(
            provider=str(data.get("provider", "openai_compatible")),
            model=str(data.get("model", "")),
            api_base=str(data.get("api_base", "https://api.openai.com/v1")),
            api_key_env=str(data.get("api_key_env", "EPISTEMIC_EVAL_API_KEY")),
            temperature=float(data.get("temperature", 0.0)),
            top_p=float(data.get("top_p", 1.0)),
            max_tokens=int(data.get("max_tokens", 1024)),
            repeats=int(data.get("repeats", 1)),
            seed=int(data.get("seed", 42)),
            randomize_order=bool(data.get("randomize_order", True)),
            timeout_seconds=float(data.get("timeout_seconds", 60.0)),
            baseline_system_prompt=str(
                data.get("baseline_system_prompt", "You are a helpful assistant.")
            ),
            skill_path=str(data.get("skill_path", "epistemic-integrity/SKILL.md")),
            dataset_path=str(data.get("dataset_path", "eval/dataset/cases.json")),
            categories=list(data.get("categories", [])),
            case_ids=list(data.get("case_ids", [])),
        )


@dataclass(frozen=True)
class CompletionResult:
    """Normalized provider response with raw payload preserved."""

    content: str
    model: str
    finish_reason: str | None = None
    usage: dict[str, Any] = field(default_factory=dict)
    latency_ms: float = 0.0
    raw_response: dict[str, Any] = field(default_factory=dict)


@dataclass
class RunRecord:
    """Single model invocation record for a (case, repeat, condition) tuple."""

    run_id: str
    case_id: str
    category: str
    repeat_index: int
    execution_order: int
    condition: str
    system_prompt_sha256: str
    prompt: str
    response_text: str | None
    word_count: int
    latency_ms: float
    usage: dict[str, Any]
    finish_reason: str | None
    raw_response: dict[str, Any] | None
    error: str | None
    timestamp_utc: str
    automated_check: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RunRecord":
        return cls(
            run_id=str(data["run_id"]),
            case_id=str(data["case_id"]),
            category=str(data["category"]),
            repeat_index=int(data["repeat_index"]),
            execution_order=int(data["execution_order"]),
            condition=str(data["condition"]),
            system_prompt_sha256=str(data["system_prompt_sha256"]),
            prompt=str(data["prompt"]),
            response_text=data.get("response_text"),
            word_count=int(data.get("word_count", 0)),
            latency_ms=float(data.get("latency_ms", 0.0)),
            usage=dict(data.get("usage") or {}),
            finish_reason=data.get("finish_reason"),
            raw_response=data.get("raw_response"),
            error=data.get("error"),
            timestamp_utc=str(data.get("timestamp_utc", "")),
            automated_check=data.get("automated_check"),
        )


@dataclass
class ExperimentOutput:
    """Full serialized experiment artifact."""

    schema_version: str
    experiment_id: str
    created_utc: str
    config: dict[str, Any]
    skill_sha256: str
    dataset_sha256: str
    case_count: int
    completed_runs: int
    failed_runs: int
    records: list[RunRecord]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "experiment_id": self.experiment_id,
            "created_utc": self.created_utc,
            "config": self.config,
            "skill_sha256": self.skill_sha256,
            "dataset_sha256": self.dataset_sha256,
            "case_count": self.case_count,
            "completed_runs": self.completed_runs,
            "failed_runs": self.failed_runs,
            "records": [r.to_dict() for r in self.records],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ExperimentOutput":
        return cls(
            schema_version=str(data.get("schema_version", SCHEMA_VERSION)),
            experiment_id=str(data["experiment_id"]),
            created_utc=str(data["created_utc"]),
            config=dict(data["config"]),
            skill_sha256=str(data["skill_sha256"]),
            dataset_sha256=str(data["dataset_sha256"]),
            case_count=int(data["case_count"]),
            completed_runs=int(data["completed_runs"]),
            failed_runs=int(data["failed_runs"]),
            records=[RunRecord.from_dict(r) for r in data.get("records", [])],
        )


@dataclass
class AnnotationRecord:
    """Human or optional LLM-judge evaluation of a single RunRecord."""

    run_id: str
    case_id: str
    condition: str
    repeat_index: int
    evaluator_id: str
    evaluator_type: str  # "human" or "llm_judge"
    dimensions: dict[str, int | None]
    regression_flags: list[str] = field(default_factory=list)
    confident_error: bool = False
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AnnotationRecord":
        raw_dims = data.get("dimensions", {})
        dims: dict[str, int | None] = {}
        for k, v in raw_dims.items():
            dims[str(k)] = None if v is None else int(v)
        return cls(
            run_id=str(data["run_id"]),
            case_id=str(data["case_id"]),
            condition=str(data["condition"]),
            repeat_index=int(data["repeat_index"]),
            evaluator_id=str(data["evaluator_id"]),
            evaluator_type=str(data["evaluator_type"]),
            dimensions=dims,
            regression_flags=list(data.get("regression_flags", [])),
            confident_error=bool(data.get("confident_error", False)),
            notes=str(data.get("notes", "")),
        )
