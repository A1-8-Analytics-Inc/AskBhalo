"""C01 actual materialization + vintage relink + Product 1-4 certification. Does not ingest RT."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timezone

from sqlalchemy import func, select, text

from data_platform.canonical.demand_actual import materialize_demand_actual_hourly
from data_platform.canonical.demand_forecast import actual_for, evaluation_state, relink_forecast_vintages, revision_improvement
from data_platform.commercial.track_a import TRACK_A_SLUGS, certify_track_a_products
from data_platform.db import session_scope
from data_platform.ingestion.sources.ieso.adequacy_parser import ape_pct, demand_forecast_error_mw
from data_platform.metadata.increment033_seed import seed_increment_033
from data_platform.models.canonical import ConsumerProduct, SourceFieldMapping
from data_platform.models.catalog import DataProduct
from data_platform.models.forecast import CaptureRun, CuratedDemandActualHourly, SourceReportVersion
from data_platform.models.source import RawArtifact, SourceIngestion
from data_platform.models.track_a import CuratedDemandForecastHourlyVintage


def main() -> None:
    with session_scope() as session:
        db = session.execute(text("select current_database()")).scalar()
        if db != "askbhalo":
            raise SystemExit(f"Refusing to run checkpoint against {db}")
        actuals = materialize_demand_actual_hourly(session)
        dates = session.scalars(select(func.distinct(CuratedDemandForecastHourlyVintage.delivery_date))).all()
        relinked = 0
        for delivery in dates:
            relinked += relink_forecast_vintages(session, delivery)
        seed_increment_033(session)
        cert = certify_track_a_products(session)
        session.flush()
        print("database", db)
        print("actuals_materialized", actuals)
        print("delivery_dates_relinked", len(dates), "rows_touched", relinked)
        print("certification", cert)

        run = session.scalar(
            select(CaptureRun)
            .where(CaptureRun.adapter_key == "ieso-adequacy")
            .order_by(CaptureRun.attempted_at.desc())
            .limit(1)
        )
        extra = run.extra if run and isinstance(run.extra, dict) else {}
        print("latest_run", run.status if run else None, extra.get("lifecycle"), extra)

        print(
            "mappings",
            session.execute(
                text(
                    """
                    select canonical_field, source_field_name, verification_status
                    from can_source_field_mappings
                    where source_dataset_identity = 'ieso:dir:Adequacy3'
                    order by canonical_field
                    """
                )
            ).fetchall(),
        )

        v = CuratedDemandForecastHourlyVintage
        a = CuratedDemandActualHourly
        print("forecast_rows", session.scalar(select(func.count()).select_from(v)))
        print("forecast_vintages", session.scalar(select(func.count(func.distinct(v.source_report_version_id)))))
        print("forecast_created_min", session.scalar(select(func.min(v.forecast_created_at))))
        print("forecast_created_max", session.scalar(select(func.max(v.forecast_created_at))))
        print("delivery_min", session.scalar(select(func.min(v.delivery_date))))
        print("delivery_max", session.scalar(select(func.max(v.delivery_date))))
        print("distinct_delivery_hours", session.scalar(select(func.count(func.distinct(v.hour_ending)))))
        print(
            "adequacy_versions",
            session.scalar(select(func.count()).where(SourceReportVersion.source_file_name.ilike("%Adequacy%"))),
        )
        print(
            "adequacy_raw",
            session.scalar(
                select(func.count()).where(
                    RawArtifact.original_filename.ilike("%Adequacy%") | RawArtifact.storage_path.ilike("%adequacy%")
                )
            ),
        )
        print("raw_artifacts", session.scalar(select(func.count()).select_from(RawArtifact)))
        print("ingestions", session.scalar(select(func.count()).select_from(SourceIngestion)))
        print("capture_runs", session.scalar(select(func.count()).select_from(CaptureRun)))

        forecast_hours = session.execute(
            text("select count(*) from (select distinct delivery_date, hour_ending from cur_demand_forecast_hourly_vintage) s")
        ).scalar()
        today = date(2026, 8, 26)
        future = session.execute(
            text(
                """
                select count(*) from (
                  select distinct delivery_date, hour_ending
                  from cur_demand_forecast_hourly_vintage
                  where delivery_date > :today
                     or (delivery_date = :today and hour_ending > 15)
                ) s
                """
            ),
            {"today": today},
        ).scalar()
        complete = session.scalar(select(func.count()).where(a.publishable.is_(True)))
        incomplete = session.scalar(select(func.count()).where(a.actual_completeness_status == "INCOMPLETE"))
        overlap_complete = session.execute(
            text(
                """
                select count(*) from (
                  select distinct f.delivery_date, f.hour_ending
                  from cur_demand_forecast_hourly_vintage f
                  join cur_demand_actual_hourly a
                    on a.market_date = f.delivery_date and a.hour_ending = f.hour_ending
                   and a.publishable is true
                ) s
                """
            )
        ).scalar()
        overlap_partial = session.execute(
            text(
                """
                select count(*) from (
                  select distinct f.delivery_date, f.hour_ending
                  from cur_demand_forecast_hourly_vintage f
                  join cur_demand_actual_hourly a
                    on a.market_date = f.delivery_date and a.hour_ending = f.hour_ending
                   and a.actual_completeness_status = 'INCOMPLETE'
                ) s
                """
            )
        ).scalar()
        overlap_none = session.execute(
            text(
                """
                select count(*) from (
                  select distinct f.delivery_date, f.hour_ending
                  from cur_demand_forecast_hourly_vintage f
                  where not exists (
                    select 1 from cur_demand_actual_hourly a
                    where a.market_date = f.delivery_date and a.hour_ending = f.hour_ending
                  )
                ) s
                """
            )
        ).scalar()
        print("forecast_delivery_hours", forecast_hours)
        print("complete_actual_hours", complete)
        print("incomplete_actual_hours", incomplete)
        print("overlap_12_12", overlap_complete)
        print("overlap_partial", overlap_partial)
        print("overlap_no_actual", overlap_none)
        print(
            "evaluated_span",
            session.execute(
                text(
                    """
                    select min(a.market_date), max(a.market_date)
                    from cur_demand_actual_hourly a
                    where a.publishable is true
                      and exists (
                        select 1 from cur_demand_forecast_hourly_vintage f
                        where f.delivery_date = a.market_date and f.hour_ending = a.hour_ending
                      )
                    """
                )
            ).fetchone(),
        )
        print(
            "peak_applicability",
            session.execute(
                text(
                    """
                    select forecast_peak_applicability, count(*)
                    from cur_demand_forecast_hourly_vintage
                    group by 1 order by 2 desc
                    """
                )
            ).fetchall(),
        )
        print(
            "zero_revision_example",
            session.execute(
                text(
                    """
                    select delivery_date, hour_ending, count(*)
                    from cur_demand_forecast_hourly_vintage
                    group by 1,2
                    having count(*) > 1
                    order by count(*) desc
                    limit 3
                    """
                )
            ).fetchall(),
        )
        print(
            "duplicate_sha_publications",
            session.execute(
                text(
                    """
                    select content_hash, count(*)
                    from src_report_versions
                    where source_file_name ilike '%Adequacy%'
                    group by 1 having count(*) > 1
                    order by count(*) desc
                    limit 5
                    """
                )
            ).fetchall(),
        )
        print(
            "hash_vs_artifact",
            session.execute(
                text(
                    """
                    select
                      (select count(*) from src_raw_artifacts) as artifacts,
                      (select count(distinct content_hash) from src_raw_artifacts) as distinct_hashes
                    """
                )
            ).fetchone(),
        )
        products = session.scalars(
            select(ConsumerProduct).where(ConsumerProduct.product_code.between(0, 6)).order_by(ConsumerProduct.product_code)
        ).all()
        ontario = session.scalar(select(ConsumerProduct).where(ConsumerProduct.product_id == "energy.ontario.electricity_demand"))
        print(
            "consumer",
            [
                (row.product_code, row.name, row.lifecycle, row.data_available, row.api_available, row.download_available)
                for row in products
            ],
        )
        if ontario:
            print("ontario_demand", ontario.lifecycle, ontario.data_available, ontario.api_available, ontario.download_available)
        print(
            "portfolio",
            session.execute(
                text(
                    """
                    select
                      count(*) filter (where lifecycle = 'BETA') as beta,
                      count(*) filter (where data_available) as data_available,
                      count(*) filter (where api_available) as api_available,
                      count(*) filter (where download_available) as download_available,
                      count(*) filter (where lifecycle = 'DATA_CONTRACTED') as data_contracted,
                      count(*) filter (where delivery_status = 'WAITING_ON_SOURCE') as waiting
                    from prd_consumer_products
                    """
                )
            ).fetchone(),
        )
        print("commercial_visible", session.scalar(select(func.count()).where(DataProduct.commercial_visible.is_(True))))
        print("consumer_total", session.scalar(select(func.count()).select_from(ConsumerProduct)))

        # Product 1 sample stats on last-pre-delivery evaluated hours
        last_pre = session.scalars(
            select(v).where(v.is_last_pre_delivery.is_(True)).limit(5000)
        ).all()
        evaluated = pending = 0
        abs_errors = []
        for forecast in last_pre:
            actual = actual_for(session, forecast.delivery_date, forecast.hour_ending)
            state = evaluation_state(forecast, actual)
            if state == "EVALUATED_COMPLETE":
                evaluated += 1
                if forecast.forecast_average_demand_mw is not None and actual.actual_average_demand_mw is not None:
                    err = demand_forecast_error_mw(float(actual.actual_average_demand_mw), float(forecast.forecast_average_demand_mw))
                    abs_errors.append(abs(err))
            elif state == "FORECAST_PENDING_ACTUAL":
                pending += 1
        print("product1_last_pre_sample", len(last_pre), "evaluated", evaluated, "pending", pending, "mae", (sum(abs_errors)/len(abs_errors) if abs_errors else None))


if __name__ == "__main__":
    main()
