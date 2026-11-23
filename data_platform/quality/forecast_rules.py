"""Forecast-specific quality rules. Critical failures block curated publication."""

from __future__ import annotations

from data_platform.quality import QualityContext, QualityRule, RuleResult


class ForecastRequiredFieldsRule(QualityRule):
    rule_id = "DQ-FCST-001"
    rule_name = "Forecast required source fields"
    dimension = "schema"
    severity = "critical"
    description = "Report must include CreatedAt, DeliveryDate, DeliveryHour, and Total Load."
    threshold = "required fields present"

    def evaluate(self, ctx: QualityContext) -> RuleResult:
        if ctx.frame.is_empty():
            return self._result(ctx, "failed", "No forecast rows parsed")
        required = ["hour_ending", "total_load_mw"]
        missing = [col for col in required if col not in ctx.frame.columns]
        if missing:
            return self._result(ctx, "failed", f"Missing columns: {missing}")
        nulls = ctx.frame.select(required).null_count().sum_horizontal()[0]
        if nulls:
            return self._result(ctx, "failed", f"{nulls} null required values", observed_value=float(nulls))
        return self._result(ctx, "passed", "Required forecast fields present")


class ForecastHourValidityRule(QualityRule):
    rule_id = "DQ-FCST-002"
    rule_name = "Target hour valid"
    dimension = "validity"
    severity = "critical"
    description = "DeliveryHour / hour ending must be an integer 1–24."
    threshold = "1-24"

    def evaluate(self, ctx: QualityContext) -> RuleResult:
        invalid = ctx.frame.filter((ctx.frame["hour_ending"] < 1) | (ctx.frame["hour_ending"] > 24)).height
        if invalid:
            return self._result(ctx, "failed", f"{invalid} invalid hour ending values", observed_value=float(invalid))
        return self._result(ctx, "passed", "All target hours are 1–24")


class ForecastNumericRule(QualityRule):
    rule_id = "DQ-FCST-003"
    rule_name = "Forecast values numeric and non-negative"
    dimension = "validity"
    severity = "critical"
    description = "Total Load must be numeric and >= 0."
    threshold = ">= 0"

    def evaluate(self, ctx: QualityContext) -> RuleResult:
        invalid = ctx.frame.filter(
            ctx.frame["total_load_mw"].is_null() | (ctx.frame["total_load_mw"] < 0)
        ).height
        if invalid:
            return self._result(ctx, "failed", f"{invalid} non-numeric or negative Total Load values", float(invalid))
        return self._result(ctx, "passed", "Forecast values are numeric and non-negative")


class ForecastTimestampRule(QualityRule):
    rule_id = "DQ-FCST-004"
    rule_name = "Timestamps parseable"
    dimension = "validity"
    severity = "critical"
    description = "CreatedAt / issue timestamp and target intervals must be timezone-aware."
    threshold = "parseable timestamptz"

    def evaluate(self, ctx: QualityContext) -> RuleResult:
        for col in ("report_created_at", "interval_start_local", "interval_end_local"):
            if col not in ctx.frame.columns:
                return self._result(ctx, "failed", f"Missing timestamp column {col}")
            if ctx.frame[col].null_count() > 0:
                return self._result(ctx, "failed", f"Null timestamps in {col}")
        return self._result(ctx, "passed", "Issue and target timestamps are present")


class ForecastUniquenessRule(QualityRule):
    rule_id = "DQ-FCST-005"
    rule_name = "Grain uniqueness by report version × target hour"
    dimension = "uniqueness"
    severity = "critical"
    description = "A single report version may have one row per target hour."
    threshold = "unique hour_ending"

    def evaluate(self, ctx: QualityContext) -> RuleResult:
        dupes = ctx.frame.height - ctx.frame.select("hour_ending").n_unique()
        if dupes:
            return self._result(ctx, "failed", f"{dupes} duplicate target hours in one report version", float(dupes))
        return self._result(ctx, "passed", "Target hours are unique within the report version")


class ForecastCompletenessRule(QualityRule):
    rule_id = "DQ-FCST-006"
    rule_name = "Expected target hours present"
    dimension = "completeness"
    severity = "warning"
    description = "Day-ahead and pre-dispatch reports should contain hours 1–24."
    threshold = "24 hours"

    def evaluate(self, ctx: QualityContext) -> RuleResult:
        hours = set(ctx.frame["hour_ending"].to_list())
        missing = sorted(set(range(1, 25)) - hours)
        if missing:
            return self._result(
                ctx,
                "warning",
                f"Missing target hours {missing}",
                observed_value=float(len(hours)),
                details={"missing_hours": missing},
            )
        return self._result(ctx, "passed", "Hours 1–24 present", observed_value=24.0)


class ForecastTemporalOrderRule(QualityRule):
    rule_id = "DQ-FCST-007"
    rule_name = "Forecast issue at or before target interval"
    dimension = "temporal"
    severity = "warning"
    description = "Issue timestamp should not be after the target interval end."
    threshold = "issue <= target_end"

    def evaluate(self, ctx: QualityContext) -> RuleResult:
        late = ctx.frame.filter(ctx.frame["report_created_at"] > ctx.frame["interval_end_local"]).height
        if late:
            return self._result(
                ctx,
                "warning",
                f"{late} hours have issue timestamp after target interval end",
                float(late),
            )
        return self._result(ctx, "passed", "Issue timestamps are at or before target interval end")


class RealtimeRequiredFieldsRule(QualityRule):
    rule_id = "DQ-RT-001"
    rule_name = "Real-time required fields"
    dimension = "schema"
    severity = "critical"
    description = "Real-time intervals must include Interval, DeliveryHour, and at least one system measure."
    threshold = "required fields present"

    def evaluate(self, ctx: QualityContext) -> RuleResult:
        required = ["hour_ending", "interval_number"]
        missing = [col for col in required if col not in ctx.frame.columns]
        if missing:
            return self._result(ctx, "failed", f"Missing columns: {missing}")
        if "ontario_demand_mw" not in ctx.frame.columns and "total_load_mw" not in ctx.frame.columns:
            return self._result(ctx, "failed", "Neither ONTARIO DEMAND nor Total Load present")
        return self._result(ctx, "passed", "Real-time required fields present")


class RealtimeIntervalValidityRule(QualityRule):
    rule_id = "DQ-RT-002"
    rule_name = "Real-time interval valid"
    dimension = "validity"
    severity = "critical"
    description = "Interval numbers must be positive integers."
    threshold = ">= 1"

    def evaluate(self, ctx: QualityContext) -> RuleResult:
        invalid = ctx.frame.filter(ctx.frame["interval_number"] < 1).height
        if invalid:
            return self._result(ctx, "failed", f"{invalid} invalid interval numbers", float(invalid))
        return self._result(ctx, "passed", "Interval numbers are valid")


class RealtimeUniquenessRule(QualityRule):
    rule_id = "DQ-RT-003"
    rule_name = "Real-time grain uniqueness"
    dimension = "uniqueness"
    severity = "critical"
    description = "A report version may have one row per interval number."
    threshold = "unique interval_number"

    def evaluate(self, ctx: QualityContext) -> RuleResult:
        dupes = ctx.frame.height - ctx.frame.select("interval_number").n_unique()
        if dupes:
            return self._result(ctx, "failed", f"{dupes} duplicate intervals", float(dupes))
        return self._result(ctx, "passed", "Intervals are unique within the report version")


def forecast_quality_rules() -> list[QualityRule]:
    return [
        ForecastRequiredFieldsRule(),
        ForecastHourValidityRule(),
        ForecastNumericRule(),
        ForecastTimestampRule(),
        ForecastUniquenessRule(),
        ForecastCompletenessRule(),
        ForecastTemporalOrderRule(),
    ]


def realtime_quality_rules() -> list[QualityRule]:
    return [
        RealtimeRequiredFieldsRule(),
        RealtimeIntervalValidityRule(),
        RealtimeUniquenessRule(),
    ]
