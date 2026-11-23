"""Track A final closure inventory. Read-only against askbhalo."""
from __future__ import annotations

import json
import urllib.request
from sqlalchemy import create_engine, text
from data_platform.config import get_settings

RUN_ID = "6f998715-2a3a-47da-8955-23cff4f34403"
e = create_engine(get_settings().database_url)

with e.connect() as c:
    db = c.execute(text("select current_database()")).scalar()
    assert db == "askbhalo", db
    print("database", db)

    run = c.execute(text(
        """
        select id, attempted_at, completed_at, status, extra->>'lifecycle' as lifecycle,
               files_discovered, known_files, new_files, ingest_success, ingest_failed,
               extra
        from ops_capture_runs where id=:id
        """
    ), {"id": RUN_ID}).mappings().first()
    print("CAPTURE_RUN", dict(run) if run else None)

    extra = run["extra"] if run and isinstance(run["extra"], dict) else {}
    print("extra", {k: extra.get(k) for k in (
        "lifecycle", "failed", "parsed", "published", "new_artifacts", "reused_artifacts",
        "new_report_versions", "known_report_versions",
    )})

    print("failed_files_this_run", c.execute(text(
        """
        select count(*), min(source_file_name), max(source_file_name)
        from src_ingestions
        where capture_run_id=:id and status='failed'
        """
    ), {"id": RUN_ID}).fetchone())
    print("failed_sample", c.execute(text(
        """
        select source_file_name, error_message
        from src_ingestions
        where capture_run_id=:id and status='failed'
        order by source_file_name
        limit 8
        """
    ), {"id": RUN_ID}).fetchall())
    print("failed_dates", c.execute(text(
        """
        select left(source_file_name, 24), count(*)
        from src_ingestions
        where capture_run_id=:id and status='failed'
        group by 1 order by 1
        limit 20
        """
    ), {"id": RUN_ID}).fetchall())

    print("RAW", c.execute(text(
        "select count(*), count(distinct content_hash) from src_raw_artifacts"
    )).fetchone())
    print("adequacy_raw", c.execute(text(
        "select count(*) from src_raw_artifacts where original_filename ilike '%Adequacy%'"
    )).scalar())
    print("adequacy_versions", c.execute(text(
        "select count(*) from src_report_versions where source_file_name ilike '%Adequacy%'"
    )).scalar())
    print("dup_hash_count", c.execute(text(
        """
        select count(*) from (
          select content_hash from src_report_versions
          where source_file_name ilike '%Adequacy%'
          group by 1 having count(*)>1
        ) s
        """
    )).scalar())

    print("FORECAST", c.execute(text(
        """
        select count(*) as rows, count(distinct source_report_version_id) as vintages,
               min(forecast_created_at), max(forecast_created_at),
               min(delivery_date), max(delivery_date),
               count(distinct hour_ending),
               count(distinct (delivery_date, hour_ending))
        from cur_demand_forecast_hourly_vintage
        """
    )).fetchone())
    print("peak", c.execute(text(
        "select forecast_peak_applicability, count(*) from cur_demand_forecast_hourly_vintage group by 1"
    )).fetchall())
    print("peak_zero_outside", c.execute(text(
        """
        select count(*) from cur_demand_forecast_hourly_vintage
        where forecast_peak_applicability <> 'AVAILABLE'
          and forecast_peak_demand_mw = 0
        """
    )).scalar())
    print("overlap", c.execute(text(
        """
        with hours as (
          select distinct delivery_date, hour_ending from cur_demand_forecast_hourly_vintage
        )
        select count(*) as forecast_hours,
               count(*) filter (where a.publishable) as complete,
               count(*) filter (where a.id is not null and not a.publishable) as partial,
               count(*) filter (where a.id is null) as none
        from hours h
        left join cur_demand_actual_hourly a
          on a.market_date=h.delivery_date and a.hour_ending=h.hour_ending
        """
    )).fetchone())
    print("actual_completeness", c.execute(text(
        """
        select actual_completeness_status, actual_interval_count, count(*)
        from cur_demand_actual_hourly
        group by 1, 2 order by 1, 2
        """
    )).fetchall())
    print("p1", c.execute(text(
        """
        select count(*) as last_pre,
               count(*) filter (where a.publishable) as evaluated,
               count(*) filter (where a.id is null) as pending,
               avg(abs(a.actual_average_demand_mw - f.forecast_average_demand_mw)) filter (where a.publishable) as mae
        from cur_demand_forecast_hourly_vintage f
        left join cur_demand_actual_hourly a
          on a.market_date=f.delivery_date and a.hour_ending=f.hour_ending
        where f.is_last_pre_delivery
        """
    )).fetchone())
    print("revision0", c.execute(text(
        """
        select count(*) from cur_demand_forecast_hourly_vintage
        where previous_average_forecast_mw is not null
          and forecast_average_demand_mw = previous_average_forecast_mw
        """
    )).scalar())
    print("revision_nz", c.execute(text(
        """
        select count(*) from cur_demand_forecast_hourly_vintage
        where previous_average_forecast_mw is not null
          and forecast_average_demand_mw <> previous_average_forecast_mw
        """
    )).scalar())
    print("consumer", c.execute(text(
        """
        select product_id, name, lifecycle, delivery_status, data_available, api_available, download_available,
               history, existing_coverage, quality_status, grain
        from prd_consumer_products
        where lifecycle='BETA' or product_id like 'energy.ontario.%demand%'
           or product_id like '%fsa%' or product_id like '%industrial%'
           or product_id like '%adequacy%' or product_id like '%revision%'
           or product_id like '%peak_demand%' or product_id like '%average_demand%'
        order by product_id
        """
    )).fetchall())
    print("lifecycle_counts", c.execute(text(
        """
        select lifecycle, count(*),
               count(*) filter (where data_available),
               count(*) filter (where api_available),
               count(*) filter (where download_available),
               count(*) filter (where delivery_status='DATA_CONTRACTED'),
               count(*) filter (where delivery_status='WAITING_ON_SOURCE')
        from prd_consumer_products group by 1
        """
    )).fetchall())
    print("ontario_dp", c.execute(text(
        """
        select slug, name, product_status, commercial_visible, data_available, api_available
        from prd_data_products where slug='energy.ontario.electricity_demand'
        """
    )).fetchone())
    print("fsa", c.execute(text(
        "select count(*), min(consumption_date), max(consumption_date) from cur_fsa_small_customer_consumption_hourly"
    )).fetchone())
    print("industrial", c.execute(text(
        "select count(*), min(year_month), max(year_month) from cur_industrial_load_sector_monthly"
    )).fetchone())
    print("fsa_std", c.execute(text("select count(*) from std_ieso_fsa_hourly")).scalar())
    print("industrial_std", c.execute(text("select count(*) from std_ieso_industrial_hourly")).scalar())
    print("admin", c.execute(text(
        """
        select (select count(*) from ops_capture_runs),
               (select count(*) from src_ingestions),
               (select count(*) from can_physical_assets),
               (select count(*) from can_products)
        """
    )).fetchone())

req = urllib.request.Request("http://localhost:8000/api/v1/products")
with urllib.request.urlopen(req, timeout=30) as resp:
    cat = json.loads(resp.read().decode())
print("CATALOGUE", json.dumps(cat.get("summary"), indent=2))
items = cat.get("data") or cat.get("products") or []
print("BETA_ITEMS")
for item in items:
    if item.get("lifecycle") == "BETA":
        print(item.get("slug"), item.get("name"), item.get("data_available"), item.get("api_available"),
              item.get("download_available"), item.get("history_note") or item.get("history"),
              item.get("grain"), item.get("product_available_start"), item.get("product_available_end"))

req = urllib.request.Request("http://localhost:8000/openapi.json")
with urllib.request.urlopen(req, timeout=30) as resp:
    schema = json.loads(resp.read().decode())
paths = sorted(schema.get("paths", {}))
print("OPENAPI_PATHS", len(paths))
print("openapi_has_ops", any("/ops/" in p or "/internal/" in p or "canonical" in p for p in paths))
print("openapi_sample", paths[:12])
