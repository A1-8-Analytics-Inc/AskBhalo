"""TRA auction results, TTC, and DA intertie LMP persistence."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from data_platform.ingestion.sources.ieso.tra_parser import ParsedDaIntertieLmp, ParsedTraAuction, ParsedTraTtc
from data_platform.models.track_b1 import (
    StandardizedIesoDaIntertieLmp,
    StandardizedIesoTraAuctionResult,
    StandardizedIesoTraTtc,
)


def persist_tra_auction(
    session: Session,
    *,
    dataset_id,
    ingestion_id,
    version_id,
    raw_artifact_id,
    parsed: ParsedTraAuction,
) -> int:
    now = datetime.now(timezone.utc)
    count = 0
    for row in parsed.rows:
        session.execute(
            insert(StandardizedIesoTraAuctionResult)
            .values(
                source_dataset_id=dataset_id,
                source_ingestion_id=ingestion_id,
                source_report_version_id=version_id,
                raw_artifact_id=raw_artifact_id,
                auction_name=parsed.auction_name,
                auction_type=parsed.auction_type,
                auction_round=parsed.auction_round,
                auction_round_close_date=parsed.auction_round_close_date,
                validity_period=parsed.validity_period,
                validity_start=parsed.validity_start,
                validity_end=parsed.validity_end,
                injection_zone=row["injection_zone"],
                withdrawal_zone=row["withdrawal_zone"],
                path_id=row["path_id"],
                rights_awarded_mw=row["rights_awarded_mw"],
                auction_mcp=row["auction_mcp"],
                publication_timestamp=parsed.created_at,
                created_at=now,
            )
            .on_conflict_do_nothing(constraint="uq_std_ieso_tra_auction_result_grain")
        )
        count += 1
    return count


def persist_tra_ttc(
    session: Session,
    *,
    dataset_id,
    ingestion_id,
    version_id,
    raw_artifact_id,
    parsed: ParsedTraTtc,
) -> int:
    now = datetime.now(timezone.utc)
    count = 0
    for row in parsed.rows:
        session.execute(
            insert(StandardizedIesoTraTtc)
            .values(
                source_dataset_id=dataset_id,
                source_ingestion_id=ingestion_id,
                source_report_version_id=version_id,
                raw_artifact_id=raw_artifact_id,
                auction_type=parsed.auction_type,
                validity_start=parsed.validity_start,
                validity_end=parsed.validity_end,
                publish_date=parsed.publish_date,
                path_name=row["path_name"],
                forecast_ttc_mw=row["forecast_ttc_mw"],
                total_tr_available_mw=row["total_tr_available_mw"],
                total_tr_sold_mw=row["total_tr_sold_mw"],
                notes=row["notes"],
                publication_timestamp=parsed.created_at,
                created_at=now,
            )
            .on_conflict_do_nothing(constraint="uq_std_ieso_tra_ttc_grain")
        )
        count += 1
    return count


def persist_da_intertie_lmp(
    session: Session,
    *,
    dataset_id,
    ingestion_id,
    version_id,
    raw_artifact_id,
    parsed: ParsedDaIntertieLmp,
) -> int:
    now = datetime.now(timezone.utc)
    count = 0
    for row in parsed.rows:
        session.execute(
            insert(StandardizedIesoDaIntertieLmp)
            .values(
                source_dataset_id=dataset_id,
                source_ingestion_id=ingestion_id,
                source_report_version_id=version_id,
                raw_artifact_id=raw_artifact_id,
                delivery_date=parsed.delivery_date,
                delivery_hour=row["delivery_hour"],
                intertie_pl_name=row["intertie_pl_name"],
                lmp_component=row["lmp_component"],
                lmp=row["lmp"],
                flag=row["flag"],
                publication_timestamp=parsed.created_at,
                created_at=now,
            )
            .on_conflict_do_nothing(constraint="uq_std_ieso_da_intertie_lmp_grain")
        )
        count += 1
    return count
