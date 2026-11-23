"""Track B1 capture: transmission limits, interties, TRA, tariff peak.

Reuses Track A idempotent artifact / publication-version / failed-only retry behaviour.
Does not start a second worker for Track A sources.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select

from data_platform.canonical.intertie import persist_intertie_limits, persist_intertie_schedule_flow
from data_platform.canonical.tariff_peak import persist_ttdc_rows, rematerialize_product_30
from data_platform.canonical.tra import persist_da_intertie_lmp, persist_tra_auction, persist_tra_ttc
from data_platform.canonical.transmission_limits import persist_tx_limit_rows, rematerialize_product_28
from data_platform.ingestion.sources.ieso.intertie_sched_limits_parser import parse_intertie_sched_limits_xml
from data_platform.ingestion.sources.ieso.intertie_schedule_flow_parser import parse_intertie_schedule_flow_xml
from data_platform.ingestion.sources.ieso.ieso_report_listing import parse_ieso_report_directory, parse_ieso_report_filename, select_artifacts
from data_platform.ingestion.sources.ieso.tra_parser import parse_da_intertie_lmp_xml, parse_tra_auction_xml, parse_tra_ttc_xml
from data_platform.ingestion.sources.ieso.ttdc_parser import parse_ttdc_html
from data_platform.ingestion.sources.ieso.tx_limits_parser import parse_tx_limits_xml
from data_platform.models.track_b1 import (
    CuratedTransmissionOutageCapacityImpact,
    CuratedTransmissionTariffPeakHourly,
    StandardizedIesoTtdcHourly,
    StandardizedIesoDaIntertieLmp,
    StandardizedIesoIntertieFlow5min,
    StandardizedIesoIntertieLimit,
    StandardizedIesoIntertieScheduleHourly,
    StandardizedIesoTraAuctionResult,
    StandardizedIesoTraTtc,
    StandardizedIesoTxLimitInterface,
    TrackB1BackfillProgress,
)
from data_platform.orchestration.track_a_capture import TrackACapturePipeline

TRACK_B1_TARGETS = {
    "ieso-tx-all-in-service": {
        "adapter_key": "ieso-tx-all-in-service",
        "needles": ("all in service",),
        "url_needles": ("/public/txlimitsallinservice0to34days/",),
        "listing_url": "https://reports-public.ieso.ca/public/TxLimitsAllInService0to34Days/",
        "prefix": "PUB_TxLimitsAllInService0to34Days",
        "extensions": ("xml",),
        "storage_prefix": "raw/ieso/tx_limits_all_in_service",
        "content_type": "application/xml",
        "kind": "tx_all_in_service",
        "source_family": "all_in_service",
    },
    "ieso-tx-outage-d0-2": {
        "adapter_key": "ieso-tx-outage-d0-2",
        "needles": ("outage limits report (days 0 to 2)", "txlimitsoutage0to2days"),
        "url_needles": ("/public/txlimitsoutage0to2days/",),
        "listing_url": "https://reports-public.ieso.ca/public/TxLimitsOutage0to2Days/",
        "prefix": "PUB_TxLimitsOutage0to2Days",
        "extensions": ("xml",),
        "storage_prefix": "raw/ieso/tx_limits_outage_d0_2",
        "content_type": "application/xml",
        "kind": "tx_outage_d0_2",
        "source_family": "outage_d0_2",
    },
    "ieso-tx-outage-d3-34": {
        "adapter_key": "ieso-tx-outage-d3-34",
        "needles": ("outage limits report (days 3 to 34)", "txlimitsoutage3to34days"),
        "url_needles": ("/public/txlimitsoutage3to34days/",),
        "listing_url": "https://reports-public.ieso.ca/public/TxLimitsOutage3to34Days/",
        "prefix": "PUB_TxLimitsOutage3to34Days",
        "extensions": ("xml",),
        "storage_prefix": "raw/ieso/tx_limits_outage_d3_34",
        "content_type": "application/xml",
        "kind": "tx_outage_d3_34",
        "source_family": "outage_d3_34",
    },
    "ieso-intertie-schedule-flow": {
        "adapter_key": "ieso-intertie-schedule-flow",
        "needles": ("intertie schedule and flow",),
        "url_needles": ("/public/intertiescheduleflow/",),
        "listing_url": "https://reports-public.ieso.ca/public/IntertieScheduleFlow/",
        "prefix": "PUB_IntertieScheduleFlow",
        "extensions": ("xml",),
        "storage_prefix": "raw/ieso/intertie_schedule_flow",
        "content_type": "application/xml",
        "kind": "intertie_schedule_flow",
    },
    "ieso-intertie-limits-rt": {
        "adapter_key": "ieso-intertie-limits-rt",
        "needles": ("realtime intertie scheduling limits",),
        "url_needles": ("/public/realtimeintertieschedlimits/",),
        "listing_url": "https://reports-public.ieso.ca/public/RealtimeIntertieSchedLimits/",
        "prefix": "PUB_RealtimeIntertieSchedLimits",
        "extensions": ("xml",),
        "storage_prefix": "raw/ieso/intertie_limits_rt",
        "content_type": "application/xml",
        "kind": "intertie_limit_rt",
        "source_family": "rt",
    },
    "ieso-tra-lt-r1": {
        "adapter_key": "ieso-tra-lt-r1",
        "needles": ("trapostauctionmcpltr1", "post auction sales"),
        "url_needles": ("/public/trapostauctionmcpltr1/",),
        "listing_url": "https://reports-public.ieso.ca/public/TRAPostauctionMCPLTr1/",
        "prefix": "PUB_TRAPostauctionMCPLTr1",
        "extensions": ("xml",),
        "storage_prefix": "raw/ieso/tra_lt_r1",
        "content_type": "application/xml",
        "kind": "tra_auction",
        "auction_type": "LT",
        "auction_round": "1",
    },
    "ieso-tra-lt-r2": {
        "adapter_key": "ieso-tra-lt-r2",
        "needles": ("trapostauctionmcpltr2",),
        "url_needles": ("/public/trapostauctionmcpltr2/",),
        "listing_url": "https://reports-public.ieso.ca/public/TRAPostauctionMCPLTr2/",
        "prefix": "PUB_TRAPostauctionMCPLTr2",
        "extensions": ("xml",),
        "storage_prefix": "raw/ieso/tra_lt_r2",
        "content_type": "application/xml",
        "kind": "tra_auction",
        "auction_type": "LT",
        "auction_round": "2",
    },
    "ieso-tra-st": {
        "adapter_key": "ieso-tra-st",
        "needles": ("trapostauctionmcpstr1",),
        "url_needles": ("/public/trapostauctionmcpstr1/",),
        "listing_url": "https://reports-public.ieso.ca/public/TRAPostauctionMCPSTr1/",
        "prefix": "PUB_TRAPostauctionMCPSTr1",
        "extensions": ("xml",),
        "storage_prefix": "raw/ieso/tra_st",
        "content_type": "application/xml",
        "kind": "tra_auction",
        "auction_type": "ST",
        "auction_round": "ST",
    },
    "ieso-tra-ttc-lt": {
        "adapter_key": "ieso-tra-ttc-lt",
        "needles": ("trapreauctionttclt", "pre-auction report for long term"),
        "url_needles": ("/public/trapreauctionttclt/",),
        "listing_url": "https://reports-public.ieso.ca/public/TRAPreauctionTTCLT/",
        "prefix": "PUB_TRAPreauctionTTCLT",
        "extensions": ("xml",),
        "storage_prefix": "raw/ieso/tra_ttc_lt",
        "content_type": "application/xml",
        "kind": "tra_ttc",
        "auction_type": "LT",
    },
    "ieso-tra-ttc-st": {
        "adapter_key": "ieso-tra-ttc-st",
        "needles": ("trapreauctionttcst", "pre-auction report for short term"),
        "url_needles": ("/public/trapreauctionttcst/",),
        "listing_url": "https://reports-public.ieso.ca/public/TRAPreauctionTTCST/",
        "prefix": "PUB_TRAPreauctionTTCST",
        "extensions": ("xml",),
        "storage_prefix": "raw/ieso/tra_ttc_st",
        "content_type": "application/xml",
        "kind": "tra_ttc",
        "auction_type": "ST",
    },
    "ieso-da-intertie-lmp": {
        "adapter_key": "ieso-da-intertie-lmp",
        "needles": ("day-ahead hourly intertie energy lmp",),
        "url_needles": ("/public/dahourlyintertielmp/",),
        "listing_url": "https://reports-public.ieso.ca/public/DAHourlyIntertieLMP/",
        "prefix": "PUB_DAHourlyIntertieLMP",
        "extensions": ("xml",),
        "storage_prefix": "raw/ieso/da_intertie_lmp",
        "content_type": "application/xml",
        "kind": "da_intertie_lmp",
    },
    "ieso-ttdc-prelim": {
        "adapter_key": "ieso-ttdc-prelim",
        "needles": ("ttdc-peaksystemdemand-prelim", "peak system demand"),
        "url_needles": ("/public/ttdc-peaksystemdemand-prelim/",),
        "listing_url": "https://reports-public.ieso.ca/public/TTDC-PeakSystemDemand-Prelim/",
        "prefix": "PUB_TTDC-PeakSystemDemand-Prelim",
        "extensions": ("html",),
        "storage_prefix": "raw/ieso/ttdc_prelim",
        "content_type": "text/html",
        "kind": "ttdc",
        "ttdc_status": "PRELIMINARY",
    },
    "ieso-ttdc-final": {
        "adapter_key": "ieso-ttdc-final",
        "needles": ("ttdc-peaksystemdemand-final",),
        "url_needles": ("/public/ttdc-peaksystemdemand-final/",),
        "listing_url": "https://reports-public.ieso.ca/public/TTDC-PeakSystemDemand-Final/",
        "prefix": "PUB_TTDC-PeakSystemDemand-Final",
        "extensions": ("html",),
        "storage_prefix": "raw/ieso/ttdc_final",
        "content_type": "text/html",
        "kind": "ttdc",
        "ttdc_status": "FINAL",
    },
}


class TrackB1CapturePipeline(TrackACapturePipeline):
    TARGETS = TRACK_B1_TARGETS

    def _discover(self, spec, *, current, local_path, listing_html, recent_months):
        if local_path:
            path = Path(local_path)
            ext = spec["extensions"][0]
            files = sorted(path.glob(f"*.{ext}")) if path.is_dir() else [path]
            items = []
            for file in files:
                parsed = parse_ieso_report_filename(file.name)
                if parsed is None:
                    from data_platform.ingestion.sources.ieso.totals_listing import ListedArtifact

                    parsed = ListedArtifact(
                        filename=file.name,
                        url=str(file),
                        prefix=spec["prefix"],
                        ext=file.suffix.lstrip(".").lower(),
                        datestamp=None,
                        hour_ending=None,
                        publisher_version=None,
                        filename_stem=file.stem,
                        artifact_kind="LOCAL",
                        is_current_pointer=False,
                    )
                items.append(type(parsed)(**{**parsed.__dict__, "url": str(file)}))
            return items
        html = listing_html or self._http_get_text(spec["listing_url"])
        listed = parse_ieso_report_directory(html, spec["listing_url"], prefix=spec["prefix"])
        selected = select_artifacts(listed, current_only=current, extensions=spec["extensions"])
        if current:
            return selected
        dated = [item for item in selected if item.datestamp]
        dated.sort(key=lambda item: (item.datestamp, item.publisher_version or 0), reverse=True)
        pointers = [item for item in selected if item.is_current_pointer]
        return dated + pointers

    def _publish(self, spec, dataset, ingestion, item, artifact, payload, content_hash, retrieved_at):
        kind = spec["kind"]
        if kind in {"tx_all_in_service", "tx_outage_d0_2", "tx_outage_d3_34"}:
            parsed = parse_tx_limits_xml(payload, source_family=spec["source_family"])
            return parsed.created_at, item.datestamp or parsed.created_at.date(), 0
        if kind == "intertie_schedule_flow":
            parsed = parse_intertie_schedule_flow_xml(payload)
            return parsed.created_at, parsed.market_date, 0
        if kind == "intertie_limit_rt":
            parsed = parse_intertie_sched_limits_xml(payload)
            return parsed.created_at, parsed.delivery_date, 0
        if kind == "tra_auction":
            parsed = parse_tra_auction_xml(
                payload, auction_type_hint=spec["auction_type"], auction_round_hint=spec["auction_round"]
            )
            return parsed.created_at, parsed.validity_start, 0
        if kind == "tra_ttc":
            parsed = parse_tra_ttc_xml(payload, auction_type=spec["auction_type"])
            return parsed.created_at, parsed.validity_start, 0
        if kind == "da_intertie_lmp":
            parsed = parse_da_intertie_lmp_xml(payload)
            return parsed.created_at, parsed.delivery_date, 0
        parsed = parse_ttdc_html(payload, status=spec["ttdc_status"])
        return parsed.published_at or retrieved_at, item.datestamp, 0

    def _publish_with_version(self, spec, dataset, ingestion, version, artifact, payload, retrieved_at) -> int:
        kind = spec["kind"]
        if kind in {"tx_all_in_service", "tx_outage_d0_2", "tx_outage_d3_34"}:
            parsed = parse_tx_limits_xml(payload, source_family=spec["source_family"])
            count = persist_tx_limit_rows(
                self.session,
                dataset_id=dataset.id,
                ingestion_id=ingestion.id,
                version_id=version.id,
                raw_artifact_id=artifact.id,
                parsed=parsed,
            )
            if kind.startswith("tx_"):
                rematerialize_product_28(self.session)
            ingestion.source_records_discovered = len(parsed.rows)
            ingestion.source_records_parsed = len(parsed.rows)
            ingestion.source_records_standardized = count
            ingestion.records_parsed = len(parsed.rows)
            ingestion.completeness_state = "COMPLETE"
            return count
        if kind == "intertie_schedule_flow":
            parsed = parse_intertie_schedule_flow_xml(payload)
            count = persist_intertie_schedule_flow(
                self.session,
                dataset_id=dataset.id,
                ingestion_id=ingestion.id,
                version_id=version.id,
                raw_artifact_id=artifact.id,
                parsed=parsed,
            )
            discovered = len(parsed.schedules) + len(parsed.flows)
            ingestion.source_records_discovered = discovered
            ingestion.source_records_parsed = discovered
            ingestion.source_records_standardized = count
            ingestion.records_parsed = discovered
            ingestion.completeness_state = "COMPLETE"
            return count
        if kind == "intertie_limit_rt":
            parsed = parse_intertie_sched_limits_xml(payload)
            count = persist_intertie_limits(
                self.session,
                dataset_id=dataset.id,
                ingestion_id=ingestion.id,
                version_id=version.id,
                raw_artifact_id=artifact.id,
                parsed=parsed,
                source_family=spec.get("source_family") or "rt",
            )
            ingestion.source_records_discovered = len(parsed.rows)
            ingestion.source_records_parsed = len(parsed.rows)
            ingestion.source_records_standardized = count
            ingestion.records_parsed = len(parsed.rows)
            ingestion.completeness_state = "COMPLETE"
            return count
        if kind == "tra_auction":
            parsed = parse_tra_auction_xml(
                payload, auction_type_hint=spec["auction_type"], auction_round_hint=spec["auction_round"]
            )
            count = persist_tra_auction(
                self.session,
                dataset_id=dataset.id,
                ingestion_id=ingestion.id,
                version_id=version.id,
                raw_artifact_id=artifact.id,
                parsed=parsed,
            )
            ingestion.source_records_discovered = len(parsed.rows)
            ingestion.source_records_parsed = len(parsed.rows)
            ingestion.source_records_standardized = count
            ingestion.records_parsed = len(parsed.rows)
            ingestion.completeness_state = "COMPLETE"
            return count
        if kind == "tra_ttc":
            parsed = parse_tra_ttc_xml(payload, auction_type=spec["auction_type"])
            count = persist_tra_ttc(
                self.session,
                dataset_id=dataset.id,
                ingestion_id=ingestion.id,
                version_id=version.id,
                raw_artifact_id=artifact.id,
                parsed=parsed,
            )
            ingestion.source_records_discovered = len(parsed.rows)
            ingestion.source_records_parsed = len(parsed.rows)
            ingestion.source_records_standardized = count
            ingestion.records_parsed = len(parsed.rows)
            ingestion.completeness_state = "COMPLETE"
            return count
        if kind == "da_intertie_lmp":
            parsed = parse_da_intertie_lmp_xml(payload)
            count = persist_da_intertie_lmp(
                self.session,
                dataset_id=dataset.id,
                ingestion_id=ingestion.id,
                version_id=version.id,
                raw_artifact_id=artifact.id,
                parsed=parsed,
            )
            ingestion.source_records_discovered = len(parsed.rows)
            ingestion.source_records_parsed = len(parsed.rows)
            ingestion.source_records_standardized = count
            ingestion.records_parsed = len(parsed.rows)
            ingestion.completeness_state = "COMPLETE"
            return count
        parsed = parse_ttdc_html(payload, status=spec["ttdc_status"])
        count = persist_ttdc_rows(
            self.session,
            dataset_id=dataset.id,
            ingestion_id=ingestion.id,
            version_id=version.id,
            raw_artifact_id=artifact.id,
            parsed=parsed,
        )
        discovered = len(parsed.peak_rows) + len(parsed.hourly_rows)
        ingestion.source_records_discovered = discovered
        ingestion.source_records_parsed = discovered
        ingestion.source_records_standardized = count
        ingestion.records_parsed = discovered
        ingestion.completeness_state = "COMPLETE"
        return count

    def _publication_complete(self, version):
        if not super()._publication_complete(version):
            return False
        for model in (
            StandardizedIesoTxLimitInterface,
            StandardizedIesoIntertieScheduleHourly,
            StandardizedIesoIntertieFlow5min,
            StandardizedIesoIntertieLimit,
            StandardizedIesoTraAuctionResult,
            StandardizedIesoTraTtc,
            StandardizedIesoDaIntertieLmp,
            StandardizedIesoTtdcHourly,
        ):
            count = self.session.scalar(
                select(func.count()).select_from(model).where(model.source_report_version_id == version.id)
            )
            if count:
                return True
        return False

    def _refresh_progress(self, spec, run, artifacts) -> None:
        now = datetime.now(timezone.utc)
        periods = [item.datestamp.isoformat() for item in artifacts if item.datestamp]
        kind = spec["kind"]
        if kind.startswith("tx_"):
            rematerialize_product_28(self.session)
        if kind == "ttdc":
            rematerialize_product_30(self.session)
        parsed = 0
        published = 0
        if kind.startswith("tx_"):
            parsed = self.session.scalar(select(func.count()).select_from(StandardizedIesoTxLimitInterface)) or 0
            published = self.session.scalar(select(func.count()).select_from(CuratedTransmissionOutageCapacityImpact)) or 0
        elif kind == "intertie_schedule_flow":
            parsed = (
                (self.session.scalar(select(func.count()).select_from(StandardizedIesoIntertieScheduleHourly)) or 0)
                + (self.session.scalar(select(func.count()).select_from(StandardizedIesoIntertieFlow5min)) or 0)
            )
            published = parsed
        elif kind == "intertie_limit_rt":
            parsed = self.session.scalar(select(func.count()).select_from(StandardizedIesoIntertieLimit)) or 0
            published = parsed
        elif kind == "tra_auction":
            parsed = self.session.scalar(select(func.count()).select_from(StandardizedIesoTraAuctionResult)) or 0
            published = parsed
        elif kind == "tra_ttc":
            parsed = self.session.scalar(select(func.count()).select_from(StandardizedIesoTraTtc)) or 0
            published = parsed
        elif kind == "da_intertie_lmp":
            parsed = self.session.scalar(select(func.count()).select_from(StandardizedIesoDaIntertieLmp)) or 0
            published = parsed
        else:
            parsed = self.session.scalar(select(func.count()).select_from(StandardizedIesoTtdcHourly)) or 0
            published = self.session.scalar(select(func.count()).select_from(CuratedTransmissionTariffPeakHourly)) or 0
        row = self.session.scalar(
            select(TrackB1BackfillProgress).where(TrackB1BackfillProgress.adapter_key == spec["adapter_key"])
        )
        payload = dict(
            adapter_key=spec["adapter_key"],
            files_discovered=run.files_discovered or 0,
            files_downloaded=run.raw_artifacts_stored or 0,
            files_known=run.known_files or 0,
            files_failed=run.ingest_failed or 0,
            files_parsed=run.ingest_success or 0,
            records_parsed=int(parsed),
            records_standardized=int(parsed),
            records_published=int(published),
            earliest_period=min(periods) if periods else None,
            latest_period=max(periods) if periods else None,
            remaining_periods=max((run.files_discovered or 0) - (run.ingest_success or 0) - (run.known_files or 0), 0),
            updated_at=now,
        )
        if row is None:
            self.session.add(TrackB1BackfillProgress(**payload))
        else:
            for key, value in payload.items():
                setattr(row, key, value)
        self.session.flush()
