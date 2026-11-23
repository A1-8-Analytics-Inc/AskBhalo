"""Read-only Increment 03.4R recovery snapshot against askbhalo. No mutations."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, inspect, text

ENGINE_URL = "postgresql+psycopg://askbhalo:askbhalo@localhost:5432/askbhalo"
B1_TABLES = (
    "ref_transmission_interfaces",
    "ref_interties",
    "std_ieso_tx_limit_interface",
    "cur_transmission_outage_capacity_impact",
    "std_ieso_intertie_schedule_hourly",
    "std_ieso_intertie_flow_5min",
    "std_ieso_intertie_limit",
    "std_ieso_tra_auction_result",
    "std_ieso_tra_ttc",
    "std_ieso_da_intertie_lmp",
    "std_ieso_ttdc_hourly",
    "cur_transmission_tariff_peak_hourly",
    "ops_track_b1_backfill_progress",
)
B1_METRIC_SLUGS = (
    "all_in_service_limit_mw",
    "outage_limit_mw",
    "capacity_reduction_mw",
    "capacity_reduction_pct",
    "remaining_capability_pct",
    "limit_revision_mw",
    "scheduled_import_mw",
    "scheduled_export_mw",
    "actual_flow_mw",
    "recomputed_net_schedule_mw",
    "schedule_flow_deviation_mw",
    "directional_limit_utilization_pct",
    "rights_awarded_mw",
    "auction_mcp",
    "forecast_ttc_mw",
    "rights_ttc_ratio_pct",
    "auction_mcp_change",
    "st_lt_mcp_spread",
    "hourly_external_congestion_spread_per_mw",
    "cumulative_observed_congestion_value_per_mw",
    "preliminary_system_demand_mw",
    "final_system_demand_mw",
    "preliminary_to_final_adjustment_mw",
)


def rows(conn, sql, params=None):
    return [dict(r._mapping) for r in conn.execute(text(sql), params or {})]


def count(conn, sql, params=None):
    try:
        return int(conn.execute(text(sql), params or {}).scalar() or 0)
    except Exception as exc:
        return f"ERROR:{type(exc).__name__}:{exc}"


def main() -> None:
    engine = create_engine(ENGINE_URL)
    out = {
        "snapshot_at": datetime.now().astimezone().isoformat(),
        "snapshot_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    with engine.connect() as conn:
        out["current_database"] = conn.execute(text("SELECT current_database()")).scalar()
        out["migration_head"] = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
        tables = set(inspect(engine).get_table_names())
        out["table_count"] = len(tables)
        out["b1_tables_present"] = {name: name in tables for name in B1_TABLES}
        out["raw_artifacts"] = count(conn, "SELECT count(*) FROM src_raw_artifacts")
        out["source_report_versions"] = count(conn, "SELECT count(*) FROM src_report_versions")
        out["capture_runs"] = count(conn, "SELECT count(*) FROM ops_capture_runs")
        out["ingestions"] = count(conn, "SELECT count(*) FROM src_ingestions")
        out["capture_runs_by_status"] = rows(
            conn, "SELECT status, count(*) AS n FROM ops_capture_runs GROUP BY status ORDER BY n DESC"
        )
        out["ingestions_by_status"] = rows(
            conn, "SELECT status, count(*) AS n FROM src_ingestions GROUP BY status ORDER BY n DESC"
        )
        out["started_capture_runs"] = rows(
            conn,
            """
            SELECT id::text, adapter_key, mode, status, extra, files_discovered, new_files, known_files,
                   ingest_success, ingest_failed, attempted_at, completed_at, failure_message
            FROM ops_capture_runs
            WHERE lower(status) IN ('started', 'running')
            ORDER BY attempted_at
            """,
        )
        out["started_ingestions"] = rows(
            conn,
            """
            SELECT i.id::text, d.slug, i.status, i.mode, i.source_file_name, i.records_parsed,
                   i.records_published, i.started_at, i.completed_at, i.error_message
            FROM src_ingestions i
            LEFT JOIN src_datasets d ON d.id = i.source_dataset_id
            WHERE lower(i.status) IN ('started', 'running')
            ORDER BY i.started_at
            LIMIT 200
            """,
        )
        out["consumer_products"] = rows(
            conn,
            """
            SELECT product_code, product_id, name, lifecycle, delivery_status, status,
                   commercial_visible, data_available, api_available, download_available, missing_sources
            FROM prd_consumer_products
            ORDER BY product_code
            """,
        )
        out["consumer_count"] = count(conn, "SELECT count(*) FROM prd_consumer_products")
        out["commercial_visible"] = count(
            conn, "SELECT count(*) FROM prd_consumer_products WHERE commercial_visible IS TRUE"
        )
        out["beta_count"] = count(
            conn, "SELECT count(*) FROM prd_consumer_products WHERE lifecycle = 'BETA' OR status = 'BETA'"
        )
        out["data_available"] = count(
            conn, "SELECT count(*) FROM prd_consumer_products WHERE data_available IS TRUE"
        )
        out["api_available"] = count(
            conn, "SELECT count(*) FROM prd_consumer_products WHERE api_available IS TRUE"
        )
        out["download_available"] = count(
            conn, "SELECT count(*) FROM prd_consumer_products WHERE download_available IS TRUE"
        )
        out["lifecycle_counts"] = rows(
            conn, "SELECT lifecycle, count(*) AS n FROM prd_consumer_products GROUP BY lifecycle ORDER BY n DESC"
        )
        out["oeb_datasets"] = count(
            conn,
            """
            SELECT count(*) FROM src_datasets d
            JOIN src_publishers p ON p.id = d.publisher_id
            WHERE p.slug = 'oeb'
            """,
        )
        out["canonical_products"] = rows(
            conn, "SELECT code, slug, name, status FROM can_products ORDER BY code"
        )
        out["raw_by_dataset"] = rows(
            conn,
            """
            SELECT d.slug, count(*) AS n
            FROM src_raw_artifacts a
            JOIN src_datasets d ON d.id = a.source_dataset_id
            GROUP BY d.slug
            ORDER BY n DESC
            """,
        )
        out["versions_by_dataset"] = rows(
            conn,
            """
            SELECT d.slug, count(*) AS n
            FROM src_report_versions v
            JOIN src_datasets d ON d.id = v.source_dataset_id
            GROUP BY d.slug
            ORDER BY n DESC
            """,
        )
        out["captures_by_adapter"] = rows(
            conn,
            """
            SELECT adapter_key, status, count(*) AS n
            FROM ops_capture_runs
            GROUP BY adapter_key, status
            ORDER BY adapter_key, status
            """,
        )
        out["b1_row_counts"] = {
            name: (count(conn, f"SELECT count(*) FROM {name}") if name in tables else "MISSING")
            for name in B1_TABLES
        }
        out["metrics_total"] = count(conn, "SELECT count(*) FROM sem_metrics")
        placeholders = ", ".join(f":s{i}" for i in range(len(B1_METRIC_SLUGS)))
        params = {f"s{i}": slug for i, slug in enumerate(B1_METRIC_SLUGS)}
        out["b1_metric_slugs"] = rows(
            conn,
            f"SELECT slug, classification, certification_status FROM sem_metrics WHERE slug IN ({placeholders}) ORDER BY slug",
            params,
        )
        out["ct104_ct650"] = rows(
            conn,
            """
            SELECT metric_slug, charge_type, relationship_type, settlement_resolution, settlement_claim_allowed
            FROM gov_metric_settlement_crosswalk
            WHERE charge_type IN ('104', '650', 'CT104', 'CT650')
            ORDER BY charge_type, metric_slug
            """,
        )
        out["physical_assets_c08_c09"] = rows(
            conn,
            """
            SELECT slug, physical_table, lifecycle
            FROM can_physical_assets
            WHERE slug ILIKE '%intertie%'
               OR slug ILIKE '%transmission%'
               OR slug ILIKE '%tra%'
               OR slug ILIKE '%tariff%'
            ORDER BY slug
            """,
        )
        try:
            out["sign_convention"] = rows(conn, "SELECT * FROM gov_intertie_sign_conventions")
        except Exception as exc:
            out["sign_convention"] = f"ERROR:{type(exc).__name__}:{exc}"
        out["b1_datasets"] = rows(
            conn,
            """
            SELECT slug, name, productization_status, public_report_base_url, identity_key
            FROM src_datasets
            WHERE slug ILIKE '%tx%'
               OR slug ILIKE '%intertie%'
               OR slug ILIKE '%tra%'
               OR slug ILIKE '%ttdc%'
               OR COALESCE(identity_key, '') ILIKE '%TxLimits%'
               OR COALESCE(identity_key, '') ILIKE '%Intertie%'
               OR COALESCE(identity_key, '') ILIKE '%TRA%'
               OR COALESCE(identity_key, '') ILIKE '%TTDC%'
            ORDER BY slug
            """,
        )
        out["mapping_counts"] = rows(
            conn,
            """
            SELECT source_dataset_identity, verification_status, count(*) AS n
            FROM can_source_field_mappings
            WHERE source_dataset_identity ILIKE '%TxLimits%'
               OR source_dataset_identity ILIKE '%Intertie%'
               OR source_dataset_identity ILIKE '%TRA%'
               OR source_dataset_identity ILIKE '%TTDC%'
            GROUP BY source_dataset_identity, verification_status
            ORDER BY source_dataset_identity
            """,
        )
        out["products_27_30"] = [
            row for row in out["consumer_products"] if row.get("product_code") in (27, 28, 29, 30)
        ]
    dest = Path("tmp_b1") / "recovery_baseline.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, default=str, indent=2), encoding="utf-8")
    print(dest.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
