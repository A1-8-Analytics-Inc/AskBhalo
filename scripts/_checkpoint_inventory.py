"""Live Adequacy/C01/product inventory. Read-only against askbhalo."""
from sqlalchemy import create_engine, text
from data_platform.config import get_settings

e = create_engine(get_settings().database_url)
with e.connect() as c:
    db = c.execute(text("select current_database()")).scalar()
    assert db == "askbhalo", db
    print("database", db)

    print("\n=== CAPTURE RUNS (adequacy latest 5) ===")
    for row in c.execute(text(
        """
        select id, attempted_at, completed_at, status, extra->>'lifecycle' as lifecycle,
               files_discovered, known_files, new_files, changed_files,
               raw_artifacts_stored, ingest_success, ingest_failed, extra
        from ops_capture_runs
        where adapter_key='ieso-adequacy'
        order by attempted_at desc
        limit 5
        """
    )):
        print(tuple(row)[:12], "extra_keys", list((row[-1] or {}).keys()) if isinstance(row[-1], dict) else type(row[-1]))
        extra = row[-1] if isinstance(row[-1], dict) else {}
        print("  extra", {k: extra.get(k) for k in (
            "failed", "parsed", "published", "lifecycle", "new_artifacts",
            "reused_artifacts", "new_report_versions", "known_report_versions",
        )})

    print("\n=== INGESTIONS ===")
    print(c.execute(text(
        """
        select d.slug, i.status, count(*)
        from src_ingestions i
        join src_datasets d on d.id=i.source_dataset_id
        group by 1, 2
        order by 1, 2
        """
    )).fetchall())
    print("ingestion_total", c.execute(text("select count(*) from src_ingestions")).scalar())

    print("\n=== RAW / VERSIONS ===")
    print("raw_artifacts", c.execute(text("select count(*) from src_raw_artifacts")).scalar())
    print("raw_distinct_sha", c.execute(text("select count(distinct content_hash) from src_raw_artifacts")).scalar())
    print("report_versions", c.execute(text("select count(*) from src_report_versions")).scalar())
    print("adequacy_raw", c.execute(text(
        "select count(*) from src_raw_artifacts where original_filename ilike '%Adequacy%'"
    )).scalar())
    print("adequacy_versions", c.execute(text(
        "select count(*) from src_report_versions where source_file_name ilike '%Adequacy%'"
    )).scalar())
    print("dup_content_hashes", c.execute(text(
        """
        select count(*) from (
          select content_hash from src_report_versions
          where source_file_name ilike '%Adequacy%'
          group by content_hash having count(*) > 1
        ) s
        """
    )).scalar())
    print("dup_content_version_rows", c.execute(text(
        """
        select sum(n) from (
          select count(*) as n from src_report_versions
          where source_file_name ilike '%Adequacy%'
          group by content_hash having count(*) > 1
        ) s
        """
    )).scalar())
    print("shared_hash_example", c.execute(text(
        """
        select v.source_file_name, left(v.content_hash,16), a.original_filename
        from src_report_versions v
        join src_raw_artifacts a on a.id=v.raw_artifact_id
        where v.content_hash in (
          select content_hash from src_report_versions
          where source_file_name ilike '%Adequacy%'
          group by 1 having count(*)>1
          limit 1
        )
        order by v.source_file_name
        """
    )).fetchall())

    print("\n=== FORECAST GRAIN ===")
    print(c.execute(text(
        """
        select count(*) as forecast_rows,
               count(distinct source_report_version_id) as vintages,
               min(forecast_created_at) as created_min,
               max(forecast_created_at) as created_max,
               min(delivery_date) as delivery_min,
               max(delivery_date) as delivery_max,
               count(distinct hour_ending) as hours,
               count(distinct (delivery_date, hour_ending)) as delivery_hours
        from cur_demand_forecast_hourly_vintage
        """
    )).fetchone())
    print("peak_applicability", c.execute(text(
        "select forecast_peak_applicability, count(*) from cur_demand_forecast_hourly_vintage group by 1"
    )).fetchall())

    print("\n=== ACTUAL / OVERLAP ===")
    print("actual_hours", c.execute(text("select count(*), count(*) filter (where publishable), min(market_date), max(market_date) from cur_demand_actual_hourly")).fetchone())
    print("overlap", c.execute(text(
        """
        with hours as (
          select distinct delivery_date, hour_ending from cur_demand_forecast_hourly_vintage
        )
        select
          count(*) as forecast_hours,
          count(*) filter (where a.id is not null and a.publishable) as realized_12_12,
          count(*) filter (where a.id is not null and not a.publishable) as realized_partial,
          count(*) filter (where a.id is null) as no_rt,
          min(h.delivery_date) as earliest_forecast,
          max(h.delivery_date) as latest_forecast,
          min(h.delivery_date) filter (where a.publishable) as earliest_eval,
          max(h.delivery_date) filter (where a.publishable) as latest_eval
        from hours h
        left join cur_demand_actual_hourly a
          on a.market_date=h.delivery_date and a.hour_ending=h.hour_ending
        """
    )).fetchone())

    print("\n=== PRODUCT 1 LAST PRE-DELIVERY ===")
    print(c.execute(text(
        """
        select
          count(*) as rows,
          count(*) filter (where a.publishable) as evaluated,
          count(*) filter (where a.id is null) as pending,
          avg(abs(a.actual_average_demand_mw - f.forecast_average_demand_mw))
            filter (where a.publishable) as mae
        from cur_demand_forecast_hourly_vintage f
        left join cur_demand_actual_hourly a
          on a.market_date=f.delivery_date and a.hour_ending=f.hour_ending
        where f.is_last_pre_delivery is true
        """
    )).fetchone())

    print("\n=== PRODUCT 3 revision_mw=0 samples / improvement sign ===")
    print("revision0_count", c.execute(text(
        """
        select count(*) from cur_demand_forecast_hourly_vintage
        where previous_average_forecast_mw is not null
          and forecast_average_demand_mw = previous_average_forecast_mw
        """
    )).scalar())
    print("improvement_pos_sample", c.execute(text(
        """
        select f.delivery_date, f.hour_ending,
               f.first_average_forecast_mw, f.last_pre_delivery_average_forecast_mw,
               a.actual_average_demand_mw,
               abs(f.first_average_forecast_mw - a.actual_average_demand_mw)
                 - abs(f.last_pre_delivery_average_forecast_mw - a.actual_average_demand_mw) as improvement_mw
        from cur_demand_forecast_hourly_vintage f
        join cur_demand_actual_hourly a
          on a.market_date=f.delivery_date and a.hour_ending=f.hour_ending and a.publishable
        where f.is_last_pre_delivery
        order by improvement_mw desc
        limit 3
        """
    )).fetchall())

    print("\n=== CONSUMER PRODUCTS ===")
    print(c.execute(text(
        """
        select product_id, lifecycle, delivery_status, data_available, api_available, download_available
        from prd_consumer_products
        where product_id like 'energy.ontario.%'
        order by product_id
        """
    )).fetchall())
    print("catalogue_flags", c.execute(text(
        """
        select
          count(*) filter (where commercial_visible) as commercial_visible_flag,
          count(*) from prd_data_products
        """
    )).fetchone())
    print("consumer_lifecycle", c.execute(text(
        """
        select lifecycle, count(*),
               count(*) filter (where data_available),
               count(*) filter (where api_available),
               count(*) filter (where download_available),
               count(*) filter (where delivery_status='DATA_CONTRACTED'),
               count(*) filter (where delivery_status='WAITING_ON_SOURCE')
        from prd_consumer_products
        group by 1 order by 1
        """
    )).fetchall())

    print("\n=== MAPPINGS ===")
    for row in c.execute(text(
        """
        select canonical_field, source_field_name, verification_status
        from can_source_field_mappings
        where source_dataset_identity='ieso:dir:Adequacy3'
        order by canonical_field
        """
    )):
        print(row)

    print("\n=== FSA / INDUSTRIAL ===")
    print("fsa_rows", c.execute(text(
        "select count(*), min(consumption_date), max(consumption_date) from cur_fsa_small_customer_consumption_hourly"
    )).fetchone())
    print("industrial_rows", c.execute(text(
        "select count(*), min(year_month), max(year_month) from cur_industrial_load_sector_monthly"
    )).fetchone())
    print("progress", c.execute(text(
        "select adapter_key, files_discovered, files_downloaded, files_known, files_failed, records_published, remaining_periods from ops_track_a_backfill_progress"
    )).fetchall())
    print("ontario_demand", c.execute(text(
        """
        select product_id, lifecycle, delivery_status, data_available, api_available, download_available
        from prd_consumer_products where product_id='energy.ontario.electricity_demand'
        """
    )).fetchone())
    print("all_beta", c.execute(text(
        "select product_id, lifecycle from prd_consumer_products where lifecycle in ('BETA','LIVE') order by 1"
    )).fetchall())
    print("product2_lastpre", c.execute(text(
        """
        select forecast_peak_applicability, count(*)
        from cur_demand_forecast_hourly_vintage
        where is_last_pre_delivery
        group by 1
        """
    )).fetchall())
    print("product2_eval", c.execute(text(
        """
        select
          count(*) filter (where f.forecast_peak_applicability='AVAILABLE' and a.publishable) as evaluated_available,
          count(*) filter (where f.forecast_peak_applicability='OUTSIDE_PUBLISHER_HORIZON') as outside,
          count(*) filter (where f.forecast_peak_applicability='SOURCE_BLANK') as source_blank,
          count(*) filter (where f.forecast_peak_applicability='AVAILABLE' and a.id is null) as available_pending
        from cur_demand_forecast_hourly_vintage f
        left join cur_demand_actual_hourly a
          on a.market_date=f.delivery_date and a.hour_ending=f.hour_ending
        where f.is_last_pre_delivery
        """
    )).fetchone())
    print("fsa_capture", c.execute(text(
        """
        select adapter_key, attempted_at, status, extra->>'lifecycle', files_discovered, new_files, known_files, ingest_success, ingest_failed
        from ops_capture_runs
        where adapter_key in ('ieso-fsa','ieso-industrial')
        order by attempted_at desc
        limit 6
        """
    )).fetchall())
    print("admin_intact", c.execute(text(
        """
        select
          (select count(*) from ops_capture_runs) as capture_runs,
          (select count(*) from src_ingestions) as ingestions,
          (select count(*) from can_physical_assets) as canonical_assets,
          (select count(*) from sem_glossary_terms) as glossary_terms,
          (select count(*) from sem_metrics) as metrics,
          (select count(*) from dq_health_assessments) as dq_health
        """
    )).fetchone())
