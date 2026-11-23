from sqlalchemy import create_engine, text
from data_platform.config import get_settings

e = create_engine(get_settings().database_url)
with e.connect() as c:
    print("activity")
    for row in c.execute(text(
        """
        select pid, state, wait_event_type, wait_event, left(query, 180) as q, now()-query_start as age
        from pg_stat_activity
        where datname='askbhalo' and state is not null and pid <> pg_backend_pid()
        order by query_start
        """
    )):
        print(row)
    print("blocked", c.execute(text(
        """
        select count(*) from pg_locks where granted=false
        """
    )).scalar())
    print("latest_adequacy_version", c.execute(text(
        """
        select source_file_name, created_at from src_report_versions
        where source_file_name ilike '%Adequacy%'
        order by created_at desc limit 3
        """
    )).fetchall())
    print("run_counters", c.execute(text(
        """
        select status, extra->>'lifecycle', files_discovered, known_files, new_files,
               extra->>'new_report_versions', extra->>'parsed', extra->>'failed'
        from ops_capture_runs where adapter_key='ieso-adequacy'
        order by attempted_at desc limit 1
        """
    )).fetchone())
