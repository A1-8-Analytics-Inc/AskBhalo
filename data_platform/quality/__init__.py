from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import polars as pl

from data_platform.models.base import utcnow


@dataclass
class RuleResult:
    rule_id: str
    rule_name: str
    dimension: str
    severity: str
    description: str
    target_dataset: str
    threshold: str | None
    result: str
    observed_value: float | None
    message: str
    details: dict[str, Any] | None = None
    executed_at: datetime = field(default_factory=utcnow)

    @property
    def is_critical_failure(self) -> bool:
        return self.severity == "critical" and self.result == "failed"


@dataclass
class QualityContext:
    frame: pl.DataFrame
    target_dataset: str
    mode: str
    freshness_target_hours: int
    now: datetime
    source_dataset_id: str
    source_ingestion_id: str
    geography_id: str
    metric_slugs: list[str]
    publication_expectation: Any | None = None
    source_modified_at: datetime | None = None
    last_successful_ingestion_at: datetime | None = None
    retrieved_at: datetime | None = None


class QualityRule:
    rule_id: str
    rule_name: str
    dimension: str
    severity: str
    description: str
    threshold: str | None = None

    def evaluate(self, ctx: QualityContext) -> RuleResult:
        raise NotImplementedError

    def _result(
        self,
        ctx: QualityContext,
        result: str,
        message: str,
        observed_value: float | None = None,
        details: dict | None = None,
    ) -> RuleResult:
        return RuleResult(
            rule_id=self.rule_id,
            rule_name=self.rule_name,
            dimension=self.dimension,
            severity=self.severity,
            description=self.description,
            target_dataset=ctx.target_dataset,
            threshold=self.threshold,
            result=result,
            observed_value=observed_value,
            message=message,
            details=details,
        )


class QualityEngine:
    def __init__(self, rules: list[QualityRule]):
        self.rules = rules

    def run(self, ctx: QualityContext) -> list[RuleResult]:
        results = [rule.evaluate(ctx) for rule in self.rules]
        return results

    @staticmethod
    def has_critical_failure(results: list[RuleResult]) -> bool:
        return any(item.is_critical_failure for item in results)

    @staticmethod
    def overall_status(results: list[RuleResult]) -> str:
        if QualityEngine.has_critical_failure(results):
            return "failed"
        if any(item.result == "failed" or item.result == "warning" for item in results):
            return "warning"
        return "passed"
