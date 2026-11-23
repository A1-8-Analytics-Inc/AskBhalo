from sqlalchemy import create_engine, text
from data_platform.config import get_settings

e = create_engine(get_settings().database_url)
with e.connect() as c:
    print("db", c.execute(text("select current_database()")).scalar())
    extra = c.execute(text(
        """
        select extra from ops_capture_runs
        where id='24a1712e-615d-4b54-b804-d2e217b39fb3'
        """
    )).scalar()
    print("extra_keys", sorted((extra or {}).keys()))
    for key in (
        "successfully_recovered",
        "still_failed",
        "failed_attempted",
        "new_artifacts",
        "reused_artifacts",
        "new_report_versions",
        "known_report_versions",
        "failures_by_reason",
        "stopped_reason",
        "preflight_status",
        "lifecycle",
        "unresolved_remaining",
    ):
        print(key, (extra or {}).get(key))
    print("remaining_failed_by_reason", c.execute(text(
        """
        select coalesce(i.completeness_state, 'unclassified'),
               case
                 when i.error_message ilike '%11001%' or i.error_message ilike '%getaddrinfo%' then 'DNS_FAILURE'
                 when i.error_message ilike '%timeout%' then 'CONNECTION_TIMEOUT'
                 when i.error_message ilike '%404%' then 'HTTP_404'
                 when i.error_message ilike '%429%' then 'HTTP_429'
                 when i.error_message ilike '%[HTTP_5%' then 'HTTP_5XX'
                 else 'OTHER'
               end as inferred,
               count(*)
        from src_ingestions i
        join src_datasets d on d.id=i.source_dataset_id
        where i.status='failed'
          and (d.slug ilike '%adequacy%' or d.public_report_base_url ilike '%Adequacy3%')
          and not exists (
            select 1 from src_report_versions v
            where v.source_file_name=i.source_file_name
          )
        group by 1, 2
        order by 3 desc
        """
    )).fetchall())
    print("unresolved_filenames", c.execute(text(
        """
        select count(distinct i.source_file_name)
        from src_ingestions i
        join src_datasets d on d.id=i.source_dataset_id
        where i.status='failed'
          and (d.slug ilike '%adequacy%' or d.public_report_base_url ilike '%Adequacy3%')
          and not exists (
            select 1 from src_report_versions v
            where v.source_file_name=i.source_file_name
          )
        """
    )).scalar())
    print("adequacy_span", c.execute(text(
        """
        select min(delivery_date), max(delivery_date), min(forecast_created_at), max(forecast_created_at)
        from cur_demand_forecast_hourly_vintage
        """
    )).fetchone())
    print("beta_products", c.execute(text(
        "select count(*) from prd_data_products where commercial_visible and lifecycle='BETA'"
    )).scalar())
    print("he15_files", c.execute(text(
        """
        select distinct v.source_file_name, v.publisher_version
        from cur_energy_realtime_interval i
        join src_report_versions v on v.id=i.source_report_version_id
        where i.market_date='2026-08-25' and i.hour_ending=15
        order by v.source_file_name
        """
    )).fetchall())
    print("fsa_run", c.execute(text(
        """
        select status, files_discovered, new_files, known_files, ingest_success, ingest_failed
        from ops_capture_runs where adapter_key='ieso-fsa' order by attempted_at desc limit 1
        """
    )).fetchone())
    print("fsa_rows", c.execute(text(
        "select count(*), min(consumption_date), max(consumption_date) from cur_fsa_small_customer_consumption_hourly"
    )).fetchone())
