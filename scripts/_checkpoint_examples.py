from sqlalchemy import create_engine, text
from data_platform.config import get_settings

e = create_engine(get_settings().database_url)
with e.connect() as c:
    print("latest_run", c.execute(text(
        """
        select status, files_discovered, new_files, known_files, changed_files,
               raw_artifacts_stored, ingest_success, ingest_failed, extra
        from ops_capture_runs
        where adapter_key='ieso-adequacy'
        order by attempted_at desc limit 1
        """
    )).fetchone())
    print("ontario", c.execute(text(
        "select product_id, lifecycle, data_available, api_available, download_available from prd_consumer_products where product_id like '%electricity_demand%'"
    )).fetchall())
    print("revision0", c.execute(text(
        """
        select delivery_date, hour_ending, vintage_sequence,
               forecast_average_demand_mw, previous_average_forecast_mw,
               (forecast_average_demand_mw - previous_average_forecast_mw) as revision_mw
        from cur_demand_forecast_hourly_vintage
        where previous_average_forecast_mw is not null
          and forecast_average_demand_mw = previous_average_forecast_mw
        order by delivery_date, hour_ending, vintage_sequence
        limit 3
        """
    )).fetchall())
    print("c01_join", c.execute(text(
        """
        select f.delivery_date, f.hour_ending, f.forecast_created_at,
               f.forecast_average_demand_mw, a.actual_average_demand_mw, a.actual_interval_count
        from cur_demand_forecast_hourly_vintage f
        join cur_demand_actual_hourly a
          on a.market_date=f.delivery_date and a.hour_ending=f.hour_ending
        where f.is_last_pre_delivery is true and a.publishable is true
        order by f.delivery_date, f.hour_ending
        limit 3
        """
    )).fetchall())
    print("shared_hash_example", c.execute(text(
        """
        select v.source_file_name, v.content_hash, a.original_filename
        from src_report_versions v
        join src_raw_artifacts a on a.id=v.raw_artifact_id
        where v.content_hash='365dd2abef65a266e5bf3560c9ef9e7c37aa8327cccb720990e456fd3bd016fe'
        order by v.source_file_name
        """
    )).fetchall())
    print("fsa_progress", c.execute(text(
        "select adapter_key, files_discovered, files_downloaded, files_known, files_failed, records_published, remaining_periods from ops_track_a_backfill_progress"
    )).fetchall())
    print("peak_blank", c.execute(text(
        "select forecast_peak_applicability, count(*) from cur_demand_forecast_hourly_vintage group by 1"
    )).fetchall())
