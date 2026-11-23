"""Investigate 15-interval RT hour and FSA capture status."""
from sqlalchemy import create_engine, text
from data_platform.config import get_settings

e = create_engine(get_settings().database_url)
with e.connect() as c:
    print("database", c.execute(text("select current_database()")).scalar())
    print("actual_15", c.execute(text(
        """
        select market_date, hour_ending, actual_interval_count, actual_completeness_status,
               publishable, actual_average_demand_mw, actual_peak_demand_mw
        from cur_demand_actual_hourly
        where actual_interval_count <> 12
        order by market_date, hour_ending
        """
    )).fetchall())
    print("interval_rows", c.execute(text(
        """
        select i.market_date, i.hour_ending, i.interval_number, i.interval_start_local, i.interval_end_local,
               i.ontario_demand_mw, i.is_latest_known_version, v.source_file_name, v.publisher_version,
               v.report_created_at, a.original_filename, left(a.content_hash,16)
        from cur_energy_realtime_interval i
        join src_report_versions v on v.id=i.source_report_version_id
        join src_raw_artifacts a on a.id=v.raw_artifact_id
        where (i.market_date, i.hour_ending) in (
          select market_date, hour_ending from cur_demand_actual_hourly where actual_interval_count=15
        )
        order by i.interval_start_local, v.report_created_at
        """
    )).fetchall())
    print("latest_only", c.execute(text(
        """
        select interval_number, interval_start_local, count(*), count(*) filter (where is_latest_known_version)
        from cur_energy_realtime_interval
        where (market_date, hour_ending) in (
          select market_date, hour_ending from cur_demand_actual_hourly where actual_interval_count=15
        )
        group by 1,2 order by 2
        """
    )).fetchall())
    print("fsa_run", c.execute(text(
        """
        select id, attempted_at, completed_at, status, extra->>'lifecycle',
               files_discovered, known_files, new_files, ingest_success, ingest_failed, extra
        from ops_capture_runs
        where adapter_key='ieso-fsa'
        order by attempted_at desc limit 3
        """
    )).fetchall())
    print("fsa_progress", c.execute(text(
        "select * from ops_track_a_backfill_progress where adapter_key='ieso-fsa'"
    )).fetchall())
    print("fsa_rows", c.execute(text(
        "select count(*), min(consumption_date), max(consumption_date) from cur_fsa_small_customer_consumption_hourly"
    )).fetchone())
    print("adequacy_failed_unresolved", c.execute(text(
        """
        select count(*) from src_ingestions i
        join src_datasets d on d.id=i.source_dataset_id
        where d.slug='adequacy_report' and i.status='failed'
          and not exists (
            select 1 from src_report_versions v
            where v.source_file_name=i.source_file_name
          )
        """
    )).scalar())
