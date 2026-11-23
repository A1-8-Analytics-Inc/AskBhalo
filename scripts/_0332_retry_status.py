from sqlalchemy import create_engine, text
from data_platform.config import get_settings

e = create_engine(get_settings().database_url)
with e.connect() as c:
    print("db", c.execute(text("select current_database()")).scalar())
    print("retry_run", c.execute(text(
        """
        select id, status, mode, files_discovered, known_files, new_files, ingest_success, ingest_failed,
               extra->>'lifecycle', extra->>'successfully_recovered', extra->>'still_failed',
               extra->>'failed_attempted', extra->>'preflight_status'
        from ops_capture_runs
        where adapter_key='ieso-adequacy' and mode='retry-failed'
        order by attempted_at desc limit 1
        """
    )).fetchone())
    print("failed_now", c.execute(text(
        """
        select count(*) from src_ingestions i
        join src_datasets d on d.id=i.source_dataset_id
        where i.status='failed' and (
          d.slug ilike '%adequacy%' or d.public_report_base_url ilike '%Adequacy3%'
        )
        """
    )).scalar())
    print("resolved", c.execute(text(
        """
        select count(*) from src_ingestions i
        join src_datasets d on d.id=i.source_dataset_id
        where i.status='resolved' and (
          d.slug ilike '%adequacy%' or d.public_report_base_url ilike '%Adequacy3%'
        )
        """
    )).scalar())
    print("adequacy_versions", c.execute(text(
        """
        select count(*) from src_report_versions v
        join src_datasets d on d.id=v.source_dataset_id
        where d.public_report_base_url ilike '%Adequacy3%' or d.slug ilike '%adequacy%'
        """
    )).scalar())
    print("forecast_rows", c.execute(text("select count(*) from cur_demand_forecast_hourly_vintage")).scalar())
