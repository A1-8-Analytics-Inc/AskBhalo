from sqlalchemy import create_engine, text
from data_platform.config import get_settings

e = create_engine(get_settings().database_url)
with e.connect() as c:
    print("run", c.execute(text(
        """
        select id, attempted_at, completed_at, status, extra->>'lifecycle',
               files_discovered, known_files, new_files, ingest_success, ingest_failed,
               extra->>'new_artifacts', extra->>'reused_artifacts',
               extra->>'new_report_versions', extra->>'known_report_versions',
               extra->>'failed', extra->>'parsed', extra->>'published'
        from ops_capture_runs where adapter_key='ieso-adequacy'
        order by attempted_at desc limit 1
        """
    )).fetchone())
    print("latest_version", c.execute(text(
        """
        select source_file_name, created_at from src_report_versions
        where source_file_name ilike '%Adequacy%'
        order by created_at desc limit 1
        """
    )).fetchone())
    print("adequacy_versions", c.execute(text(
        "select count(*) from src_report_versions where source_file_name ilike '%Adequacy%'"
    )).scalar())
    print("activity", c.execute(text(
        """
        select pid, state, wait_event_type, left(query,120), now()-query_start
        from pg_stat_activity
        where datname='askbhalo' and state <> 'idle' and pid <> pg_backend_pid()
        """
    )).fetchall())
