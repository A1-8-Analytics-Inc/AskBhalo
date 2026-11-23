import json
import urllib.request
from sqlalchemy import create_engine, text
from data_platform.config import get_settings
from data_platform.ingestion.sources.ieso.adequacy_parser import ape_pct, demand_forecast_error_mw

print("error_formula", demand_forecast_error_mw(100, 90), "expect 10")
print("ape_zero", ape_pct(5, 0), "expect None")
print("ape_ok", round(ape_pct(10, 100), 4) if ape_pct(10, 100) is not None else None)

e = create_engine(get_settings().database_url)
with e.connect() as c:
    print("failed_span", c.execute(text(
        """
        select min(source_file_name), max(source_file_name), count(*),
               count(*) filter (where error_message ilike '%11001%') as dns
        from src_ingestions
        where capture_run_id='6f998715-2a3a-47da-8955-23cff4f34403' and status='failed'
        """
    )).fetchone())
    print("ontario_demand_rows", c.execute(text(
        "select count(*), min(market_date), max(market_date) from cur_energy_electricity_demand_hourly"
    )).fetchone())
    print("p2_lastpre", c.execute(text(
        """
        select forecast_peak_applicability, count(*)
        from cur_demand_forecast_hourly_vintage
        where is_last_pre_delivery
        group by 1
        """
    )).fetchall())
    print("p2_eval", c.execute(text(
        """
        select
          count(*) filter (where f.forecast_peak_applicability='AVAILABLE' and a.publishable),
          count(*) filter (where f.forecast_peak_applicability='OUTSIDE_PUBLISHER_HORIZON'),
          count(*) filter (where f.forecast_peak_applicability='SOURCE_BLANK')
        from cur_demand_forecast_hourly_vintage f
        left join cur_demand_actual_hourly a
          on a.market_date=f.delivery_date and a.hour_ending=f.hour_ending
        where f.is_last_pre_delivery
        """
    )).fetchone())
    print("fsa_ingest", c.execute(text(
        """
        select status, count(*) from src_ingestions i
        join src_datasets d on d.id=i.source_dataset_id
        where d.slug='hourly_electricity_consumption_data'
        group by 1
        """
    )).fetchall())
    print("ind_ingest", c.execute(text(
        """
        select d.slug, i.status, count(*)
        from src_ingestions i
        join src_datasets d on d.id=i.source_dataset_id
        where d.slug like '%industrial%'
        group by 1,2 order by 1,2
        """
    )).fetchall())

base = "http://localhost:8000"
for slug in [
    "energy.ontario.electricity_demand",
    "energy.ontario.average_demand_forecast_performance",
    "energy.ontario.peak_demand_forecast_performance",
    "energy.ontario.demand_forecast_revision_tracker",
    "energy.ontario.adequacy_forecast_vs_realized_demand",
    "energy.ontario.fsa_small_customer_load_intelligence",
    "energy.ontario.industrial_electricity_activity",
]:
    d = json.loads(urllib.request.urlopen(f"{base}/api/v1/products/{slug}", timeout=60).read())
    data = json.loads(urllib.request.urlopen(f"{base}/api/v1/products/{slug}/data?limit=2", timeout=120).read())
    csv = urllib.request.urlopen(f"{base}/api/v1/products/{slug}/download?format=csv", timeout=120)
    pq = urllib.request.urlopen(f"{base}/api/v1/products/{slug}/download?format=parquet", timeout=120)
    rows = data.get("data") or data.get("rows") or []
    print(slug, d.get("lifecycle"), "data_rows", len(rows),
          "csv", csv.headers.get_content_type(), csv.headers.get("Content-Length"),
          "parquet", pq.headers.get_content_type(), pq.headers.get("Content-Length"),
          "start", (data.get("coverage") or {}).get("available_start"),
          "end", (data.get("coverage") or {}).get("available_end"),
          "mae", data.get("mae_mw"))
