from sqlalchemy import create_engine, text
from data_platform.config import get_settings

e = create_engine(get_settings().database_url)
with e.connect() as c:
    print("db", c.execute(text("select current_database()")).scalar())
    print("fsa_ingest_detail", c.execute(text(
        """
        select i.status, i.source_file_name, left(i.error_message,120)
        from src_ingestions i
        join ops_capture_runs r on r.id=i.capture_run_id
        where r.adapter_key='ieso-fsa'
        order by i.started_at
        """
    )).fetchall())
    print("product1_last_pre", c.execute(text(
        """
        select count(*) as n,
               avg(abs(a.actual_average_demand_mw - v.forecast_average_demand_mw)) as mae
        from cur_demand_forecast_hourly_vintage v
        join cur_demand_actual_hourly a
          on a.market_date=v.delivery_date and a.hour_ending=v.hour_ending and a.publishable
        where v.is_last_pre_delivery
        """
    )).fetchone())
    print("beta", c.execute(text(
        "select count(*) from cat_data_products where commercial_visible and lifecycle='BETA'"
    )).scalar())
    print("consumer_beta", c.execute(text(
        "select product_code, lifecycle, data_available, api_available, download_available from can_consumer_products where product_code between 1 and 6 order by product_code"
    )).fetchall())
    print("he15_history", c.execute(text(
        """
        select count(*), count(distinct source_report_version_id), count(distinct interval_number)
        from cur_energy_realtime_interval
        where market_date='2026-08-25' and hour_ending=15
        """
    )).fetchone())
    print("he15_files", c.execute(text(
        """
        select distinct v.source_file_name, v.publisher_version, v.report_created_at
        from cur_energy_realtime_interval i
        join src_report_versions v on v.id=i.source_report_version_id
        where i.market_date='2026-08-25' and i.hour_ending=15
        order by v.report_created_at
        """
    )).fetchall())
