from __future__ import annotations

from datetime import date, datetime, timezone

import polars as pl

from data_platform.quality import QualityContext, QualityRule, RuleResult


class SchemaRequiredColumnsRule(QualityRule):
    rule_id = "DQ-DEMAND-001"
    rule_name = "schema_required_columns"
    dimension = "schema_stability"
    severity = "critical"
    description = "Standardized records must contain the required canonical columns."
    threshold = "all required columns present"
    required = (
        "market_date",
        "hour_ending",
        "ontario_demand_mw",
        "market_demand_mw",
        "interval_start_utc",
        "interval_end_utc",
        "timezone",
        "source_record_reference",
    )

    def evaluate(self, ctx: QualityContext) -> RuleResult:
        missing = [col for col in self.required if col not in ctx.frame.columns]
        if missing:
            return self._result(
                ctx,
                "failed",
                f"Missing required columns: {missing}",
                observed_value=float(len(missing)),
                details={"missing": missing},
            )
        return self._result(ctx, "passed", "All required columns are present.", observed_value=0.0)


class TypeValidityRule(QualityRule):
    rule_id = "DQ-DEMAND-002"
    rule_name = "type_validity_numeric_demand"
    dimension = "validity"
    severity = "critical"
    description = "Ontario and market demand values must be numeric."
    threshold = "0 non-numeric demand values"

    def evaluate(self, ctx: QualityContext) -> RuleResult:
        frame = ctx.frame
        invalid = 0
        for col in ("ontario_demand_mw", "market_demand_mw"):
            invalid += frame.filter(
                pl.col(col).is_not_null() & pl.col(col).cast(pl.Float64, strict=False).is_null()
            ).height
        if invalid:
            return self._result(
                ctx,
                "failed",
                f"{invalid} demand values could not be parsed as numbers.",
                observed_value=float(invalid),
            )
        return self._result(ctx, "passed", "Demand values are numeric.", observed_value=0.0)


class CompletenessRule(QualityRule):
    rule_id = "DQ-DEMAND-003"
    rule_name = "completeness_required_fields"
    dimension = "completeness"
    severity = "critical"
    description = "Required timestamps and demand fields must be populated."
    threshold = "100% non-null for required fields"
    required = (
        "market_date",
        "hour_ending",
        "ontario_demand_mw",
        "market_demand_mw",
        "interval_start_utc",
        "interval_end_utc",
    )

    def evaluate(self, ctx: QualityContext) -> RuleResult:
        if ctx.frame.height == 0:
            return self._result(ctx, "failed", "No records to evaluate completeness.", observed_value=0.0)
        null_counts = {col: ctx.frame[col].null_count() for col in self.required if col in ctx.frame.columns}
        total_nulls = sum(null_counts.values())
        if total_nulls:
            return self._result(
                ctx,
                "failed",
                f"Required fields contain nulls: {null_counts}",
                observed_value=float(total_nulls),
                details=null_counts,
            )
        return self._result(ctx, "passed", "Required fields are complete.", observed_value=0.0)


class DuplicateGrainRule(QualityRule):
    rule_id = "DQ-DEMAND-004"
    rule_name = "uniqueness_observation_grain"
    dimension = "uniqueness"
    severity = "critical"
    description = "No unexpected duplicates for (market_date, hour_ending)."
    threshold = "0 duplicate grains"

    def evaluate(self, ctx: QualityContext) -> RuleResult:
        dupes = (
            ctx.frame.group_by(["market_date", "hour_ending"])
            .len()
            .filter(pl.col("len") > 1)
        )
        count = dupes.height
        if count:
            sample = dupes.head(10).to_dicts()
            return self._result(
                ctx,
                "failed",
                f"{count} duplicated (market_date, hour_ending) grains.",
                observed_value=float(count),
                details={"sample": sample},
            )
        return self._result(ctx, "passed", "Observation grain is unique.", observed_value=0.0)


class HourRangeRule(QualityRule):
    rule_id = "DQ-DEMAND-005"
    rule_name = "validity_hour_ending_range"
    dimension = "validity"
    severity = "critical"
    description = "Hour-ending values must be integers in 1–24."
    threshold = "hour_ending in [1, 24]"

    def evaluate(self, ctx: QualityContext) -> RuleResult:
        invalid = ctx.frame.filter(
            pl.col("hour_ending").is_null()
            | (pl.col("hour_ending") < 1)
            | (pl.col("hour_ending") > 24)
        )
        if invalid.height:
            return self._result(
                ctx,
                "failed",
                f"{invalid.height} rows have hour_ending outside 1–24.",
                observed_value=float(invalid.height),
            )
        return self._result(ctx, "passed", "All hour-ending values are in 1–24.", observed_value=0.0)


class NonNegativeDemandRule(QualityRule):
    rule_id = "DQ-DEMAND-006"
    rule_name = "plausibility_non_negative_demand"
    dimension = "validity"
    severity = "critical"
    description = "Demand cannot be negative. IESO does not publish negative hourly demand in this report."
    threshold = "demand_mw >= 0"

    def evaluate(self, ctx: QualityContext) -> RuleResult:
        invalid = ctx.frame.filter(
            (pl.col("ontario_demand_mw") < 0) | (pl.col("market_demand_mw") < 0)
        )
        if invalid.height:
            return self._result(
                ctx,
                "failed",
                f"{invalid.height} rows have negative demand.",
                observed_value=float(invalid.height),
            )
        return self._result(ctx, "passed", "Demand values are non-negative.", observed_value=0.0)


class TemporalContinuityRule(QualityRule):
    rule_id = "DQ-DEMAND-007"
    rule_name = "temporal_continuity"
    dimension = "completeness"
    severity = "warning"
    description = (
        "Detect missing hourly periods in closed reporting intervals. "
        "Open current periods are EXPECTED_PARTIAL and are not treated as poor quality."
    )
    threshold = "closed periods complete; open periods expected_partial"

    def evaluate(self, ctx: QualityContext) -> RuleResult:
        from data_platform.quality.completeness import evaluate_hourly_completeness, present_keys_from_frame
        from data_platform.quality.publication import HOURLY_DEMAND_CSV_EXPECTATION, PublicationExpectation

        if ctx.frame.height == 0:
            return self._result(ctx, "warning", "No rows available for continuity check.", observed_value=0.0)
        expectation = ctx.publication_expectation or HOURLY_DEMAND_CSV_EXPECTATION
        if not isinstance(expectation, PublicationExpectation):
            expectation = HOURLY_DEMAND_CSV_EXPECTATION
        report = evaluate_hourly_completeness(
            present_keys_from_frame(ctx.frame),
            now=ctx.now,
            mode=ctx.mode,
            expectation=expectation,
            source_modified_at=ctx.source_modified_at,
            last_successful_ingestion_at=ctx.last_successful_ingestion_at,
        )
        details = report.to_dict()
        if report.completeness_state == "EXPECTED_PARTIAL":
            return self._result(
                ctx,
                "passed",
                (
                    f"Current reporting period is EXPECTED_PARTIAL "
                    f"({report.expected_partial_count} unpublished hours after the source frontier). "
                    "This is not a missing-data quality failure."
                ),
                observed_value=float(report.expected_partial_count),
                details=details,
            )
        if report.completeness_state == "MISSING":
            sample = details["missing_periods"][:20]
            return self._result(
                ctx,
                "warning",
                (
                    f"{report.missing_count} closed-period hour(s) missing "
                    f"({report.observed_closed}/{report.expected_closed} closed hours present). "
                    f"First gap: {sample[0]['market_date']} HE{sample[0]['hour_ending']:02d}."
                    if sample
                    else f"{report.missing_count} closed-period hours missing."
                ),
                observed_value=float(report.missing_count),
                details=details,
            )
        if report.completeness_state == "SOURCE_LAG":
            return self._result(
                ctx,
                "warning",
                "Source publisher is behind its expected publication window (SOURCE_LAG).",
                observed_value=float(report.expected_closed - report.observed_closed),
                details=details,
            )
        if report.completeness_state in {"PROCESSING_LAG", "LATE"}:
            return self._result(
                ctx,
                "warning",
                "Ask Bhalo has not processed an available source update within the freshness window (PROCESSING_LAG).",
                observed_value=None,
                details=details,
            )
        if report.completeness_state == "UNKNOWN":
            return self._result(ctx, "warning", "Completeness could not be determined.", observed_value=None, details=details)
        return self._result(
            ctx,
            "passed",
            f"Closed period is complete ({report.observed_closed}/{report.expected_closed} hours).",
            observed_value=0.0,
            details=details,
        )


class FreshnessRule(QualityRule):
    rule_id = "DQ-DEMAND-008"
    rule_name = "timeliness_freshness"
    dimension = "timeliness"
    severity = "warning"
    description = (
        "Distinguish source publisher lag from Ask Bhalo processing lag. "
        "Current open periods are not stale solely because later hours are unpublished."
    )
    threshold = None

    def evaluate(self, ctx: QualityContext) -> RuleResult:
        from data_platform.quality.completeness import classify_timeliness, present_keys_from_frame
        from data_platform.quality.publication import HOURLY_DEMAND_CSV_EXPECTATION, PublicationExpectation

        self.threshold = f"{ctx.freshness_target_hours} hours"
        if ctx.mode == "historical":
            return self._result(
                ctx,
                "skipped",
                "Freshness is not enforced for historical backfill.",
                observed_value=None,
            )
        keys = present_keys_from_frame(ctx.frame)
        if not keys:
            return self._result(ctx, "failed", "Cannot determine latest observation timestamp.", 0.0)
        frontier_date, frontier_he = max(keys)
        expectation = ctx.publication_expectation or HOURLY_DEMAND_CSV_EXPECTATION
        if not isinstance(expectation, PublicationExpectation):
            expectation = HOURLY_DEMAND_CSV_EXPECTATION
        # Align complete-after with product freshness when not otherwise set
        if expectation.expected_complete_after_hours != ctx.freshness_target_hours:
            expectation = PublicationExpectation(
                reporting_frequency=expectation.reporting_frequency,
                expected_publication_delay_hours=expectation.expected_publication_delay_hours,
                expected_complete_after_hours=float(ctx.freshness_target_hours),
                market_timezone=expectation.market_timezone,
                reporting_calendar=expectation.reporting_calendar,
                partial_period_policy=expectation.partial_period_policy,
                historical_completeness_policy=expectation.historical_completeness_policy,
                hours_per_closed_day=expectation.hours_per_closed_day,
            )
        state = classify_timeliness(
            now=ctx.now,
            frontier_date=frontier_date,
            frontier_hour_ending=frontier_he,
            source_modified_at=ctx.source_modified_at,
            last_successful_ingestion_at=ctx.last_successful_ingestion_at,
            expectation=expectation,
            mode=ctx.mode,
        )
        last_end = ctx.frame.select(pl.col("interval_end_utc").max()).item()
        hours = None
        if last_end is not None:
            hours = (ctx.now - last_end).total_seconds() / 3600
        details = {
            "timeliness_state": state,
            "frontier_date": frontier_date.isoformat(),
            "frontier_hour_ending": frontier_he,
            "age_hours": hours,
        }
        if state in {"PROCESSING_LAG", "LATE"}:
            return self._result(
                ctx,
                "warning",
                "Ask Bhalo processing lag: the source appears available but ingestion is late.",
                observed_value=hours,
                details=details,
            )
        if state == "SOURCE_LAG":
            return self._result(
                ctx,
                "warning",
                "Source lag: the publisher has not issued observations within the expected window.",
                observed_value=hours,
                details=details,
            )
        return self._result(
            ctx,
            "passed",
            f"Latest observation ended {hours:.1f} hours ago." if hours is not None else "Freshness within expectation.",
            observed_value=hours,
            details=details,
        )


class ReferentialIntegrityRule(QualityRule):
    rule_id = "DQ-DEMAND-009"
    rule_name = "referential_integrity"
    dimension = "referential_integrity"
    severity = "critical"
    description = "Every observation must resolve to source dataset, ingestion, metric, and geography."
    threshold = "all foreign keys present"

    def evaluate(self, ctx: QualityContext) -> RuleResult:
        missing = []
        if not ctx.source_dataset_id:
            missing.append("source_dataset")
        if not ctx.source_ingestion_id:
            missing.append("ingestion")
        if not ctx.geography_id:
            missing.append("geography")
        if not ctx.metric_slugs:
            missing.append("metrics")
        if missing:
            return self._result(
                ctx,
                "failed",
                f"Missing referential bindings: {missing}",
                observed_value=float(len(missing)),
                details={"missing": missing},
            )
        return self._result(
            ctx,
            "passed",
            "Source dataset, ingestion, metrics, and geography are bound.",
            observed_value=0.0,
        )


def demand_quality_rules() -> list[QualityRule]:
    return [
        SchemaRequiredColumnsRule(),
        TypeValidityRule(),
        CompletenessRule(),
        DuplicateGrainRule(),
        HourRangeRule(),
        NonNegativeDemandRule(),
        TemporalContinuityRule(),
        FreshnessRule(),
        ReferentialIntegrityRule(),
    ]
