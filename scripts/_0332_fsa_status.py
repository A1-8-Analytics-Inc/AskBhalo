from sqlalchemy import create_engine, text
from data_platform.config import get_settings

e = create_engine(get_settings().database_url)
with e.connect() as c:
    print("db", c.execute(text("select current_database()")).scalar())
    print("fsa_run", c.execute(text(
        """
        select status, files_discovered, known_files, new_files, ingest_success, ingest_failed,
               extra->>'lifecycle', attempted_at, completed_at
        from ops_capture_runs
        where adapter_key='ieso-fsa'
        order by attempted_at desc
        limit 1
        """
    )).fetchone())
    print("fsa_progress", c.execute(text(
        "select files_discovered, files_downloaded, files_known, files_failed, files_parsed, records_published, earliest_period, latest_period, remaining_periods from ops_track_a_backfill_progress where adapter_key='ieso-fsa'"
    )).fetchall())
    print("fsa_rows", c.execute(text(
        "select count(*), min(consumption_date), max(consumption_date) from cur_fsa_small_customer_consumption_hourly"
    )).fetchone())
    print("fsa_ingest", c.execute(text(
        """
        select i.status, count(*)
        from src_ingestions i
        join ops_capture_runs r on r.id=i.capture_run_id
        where r.adapter_key='ieso-fsa'
        group by i.status
        order by 1
        """
    )).fetchall())
    print("fsa_versions", c.execute(text(
        """
        select count(*), min(source_file_name), max(source_file_name)
        from src_report_versions v
        join src_datasets d on d.id=v.source_dataset_id
        where d.public_report_base_url ilike '%HourlyConsumptionByFSA%'
           or d.slug ilike '%fsa%'
        """
    )).fetchone())
