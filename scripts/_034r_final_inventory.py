"""Post-resume Ask Bhalo Track B1 inventory against askbhalo."""

from sqlalchemy import text

from data_platform.db import session_scope


QUERIES = {
    "migration": "SELECT version_num FROM alembic_version",
    "consumer": "SELECT lifecycle, count(*) n FROM prd_consumer_products GROUP BY lifecycle ORDER BY 1",
    "p27_30": """
        SELECT product_code, name, lifecycle, delivery_status, status,
               data_available, api_available, download_available, missing_sources
        FROM prd_consumer_products WHERE product_code BETWEEN 27 AND 30 ORDER BY 1
    """,
    "beta": "SELECT count(*) FROM prd_consumer_products WHERE lifecycle='BETA'",
    "data_on": "SELECT count(*) FROM prd_consumer_products WHERE data_available",
    "tx": """
        SELECT source_family, count(*) n FROM std_ieso_tx_limit_interface GROUP BY source_family
    """,
    "p28": "SELECT count(*) FROM cur_transmission_outage_capacity_impact",
    "sched": "SELECT count(*) FROM std_ieso_intertie_schedule_hourly",
    "flow": "SELECT count(*) FROM std_ieso_intertie_flow_5min",
    "limit": "SELECT count(*) FROM std_ieso_intertie_limit",
    "tra": "SELECT count(*) FROM std_ieso_tra_auction_result",
    "ttc": "SELECT count(*) FROM std_ieso_tra_ttc",
    "lmp": "SELECT count(*) FROM std_ieso_da_intertie_lmp",
    "ttdc_std": "SELECT count(*) FROM std_ieso_ttdc_hourly",
    "ttdc_cur": "SELECT count(*) FROM cur_transmission_tariff_peak_hourly",
    "interfaces": "SELECT count(*), count(*) FILTER (WHERE identity_status='PUBLISHED_EXACT') FROM ref_transmission_interfaces",
    "interties": "SELECT mapping_status, count(*) FROM ref_interties GROUP BY mapping_status",
    "sign": "SELECT verification_status, notes FROM gov_intertie_sign_conventions",
    "ct": """
        SELECT metric_slug, charge_type, relationship_type, settlement_resolution, settlement_claim_allowed
        FROM gov_metric_settlement_crosswalk WHERE charge_type IN ('104','650')
    """,
    "c08c09": "SELECT code, slug, status FROM can_products WHERE code IN ('C08','C09')",
    "assets": """
        SELECT slug, physical_table, lifecycle FROM can_physical_assets
        WHERE slug ILIKE '%intertie%' OR slug ILIKE '%transmission%' OR slug ILIKE '%tra%' OR slug ILIKE '%tariff%'
        ORDER BY slug
    """,
    "b1_versions": """
        SELECT d.identity_key, count(*) n FROM src_report_versions v
        JOIN src_datasets d ON d.id=v.source_dataset_id
        WHERE d.identity_key ILIKE '%TxLimits%' OR d.identity_key ILIKE '%Intertie%'
           OR d.identity_key ILIKE '%TRA%' OR d.identity_key ILIKE '%TTDC%'
           OR d.identity_key ILIKE '%DAHourlyIntertie%'
        GROUP BY d.identity_key ORDER BY 1
    """,
    "orphans": """
        SELECT adapter_key, status, extra->>'lifecycle' lifecycle, extra->>'interruption_reason' reason
        FROM ops_capture_runs WHERE status IN ('started','interrupted') ORDER BY attempted_at
    """,
}


def main() -> None:
    with session_scope() as session:
        for name, sql in QUERIES.items():
            rows = session.execute(text(sql)).mappings().all()
            print(f"\n== {name} ==")
            for row in rows:
                print(dict(row) if hasattr(row, "keys") else row)


if __name__ == "__main__":
    main()
