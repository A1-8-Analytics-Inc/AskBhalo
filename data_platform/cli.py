from __future__ import annotations

import sys
from pathlib import Path

import typer
from dotenv import load_dotenv

load_dotenv()

from data_platform.config import get_settings
from data_platform.db import session_scope
from data_platform.exceptions import AskBhaloError
from data_platform.logging import configure_logging, get_logger
from data_platform.ingestion.sources.ieso.catalog_service import IESOCatalogDiscoveryAdapter, persist_catalog
from data_platform.metadata.seed import seed_registry
from data_platform.metadata.semantic_seed import seed_semantic_layer
from data_platform.orchestration.pipeline import IngestionPipeline

app = typer.Typer(no_args_is_help=True, add_completion=False, help="Ask Bhalo data platform CLI")
ingest_app = typer.Typer(no_args_is_help=True, help="Ingest a registered source adapter")
app.add_typer(ingest_app, name="ingest")


@app.callback()
def _root() -> None:
    configure_logging(get_settings())


@app.command("seed")
def seed_cmd() -> None:
    """Load publishers, source datasets, geography, metrics, and the first data product."""
    log = get_logger("cli")
    with session_scope() as session:
        seed_registry(session)
        seed_semantic_layer(session)
    log.info("seed_complete")
    typer.echo("Registry and semantic seed complete.")


@app.command("catalog")
def catalog_cmd(
    publisher: str = typer.Argument("ieso"),
    file: Path | None = typer.Option(None, "--file", exists=True, help="Local inventory HTML."),
    details_dir: Path | None = typer.Option(None, "--details-dir", exists=True, help="Local OEB detail HTML directory."),
) -> None:
    """Discover and persist a publisher catalog. Does not ingest datasets."""
    log = get_logger("cli")
    html = file.read_text(encoding="utf-8") if file else None
    try:
        if publisher == "ieso":
            adapter = IESOCatalogDiscoveryAdapter()
            payload, digest = adapter.fetch_directory(html=html)
            discovered = adapter.discover(payload)
            with session_scope() as session:
                scan = persist_catalog(session, discovered, content_hash=digest)
                seed_semantic_layer(session)
                summary = (scan.status, scan.datasets_seen, scan.new_count, scan.changed_count, scan.removed_count)
        elif publisher == "oeb":
            from data_platform.ingestion.sources.oeb.catalog_service import (
                OEBCatalogDiscoveryAdapter,
                load_detail_html_from_dir,
                persist_oeb_catalog,
            )

            adapter = OEBCatalogDiscoveryAdapter()
            payload, digest = adapter.fetch_html(html=html)
            discovered = adapter.discover_inventory(payload)
            details = load_detail_html_from_dir(details_dir, discovered) if details_dir else None
            discovered = adapter.enrich(discovered, detail_html=details, fetch_details=details is None and html is None)
            with session_scope() as session:
                scan = persist_oeb_catalog(session, discovered, content_hash=digest)
                seed_semantic_layer(session)
                summary = (scan.status, scan.datasets_seen, scan.new_count, scan.changed_count, scan.removed_count)
        else:
            typer.echo(f"No catalog adapter for publisher '{publisher}'.", err=True)
            raise typer.Exit(2)
        typer.echo(
            f"Catalog scan {summary[0]}: seen={summary[1]} new={summary[2]} "
            f"changed={summary[3]} removed={summary[4]}"
        )
        log.info("catalog_complete", publisher=publisher, seen=summary[1])
    except AskBhaloError as exc:
        typer.echo(f"Catalog failed: {exc}", err=True)
        raise typer.Exit(1) from exc


@ingest_app.command("ieso-demand")
def ingest_ieso_demand(
    year: int | None = typer.Option(None, "--year", help="Historical backfill for a calendar year."),
    current: bool = typer.Option(False, "--current", help="Refresh the current IESO PUB_Demand.csv file."),
    file: Path | None = typer.Option(None, "--file", exists=True, help="Ingest a local CSV instead of HTTP."),
) -> None:
    """Ingest IESO Hourly Ontario and Market Demand."""
    if sum(bool(x) for x in (year, current, file)) != 1:
        typer.echo("Specify exactly one of --year, --current, or --file.", err=True)
        raise typer.Exit(2)
    log = get_logger("cli")
    try:
        with session_scope() as session:
            pipeline = IngestionPipeline(session)
            ingestion = pipeline.run(
                "ieso-demand",
                year=year,
                current=current,
                local_path=str(file) if file else None,
            )
            session.flush()
            log.info("cli_ingest_complete", status=ingestion.status, id=str(ingestion.id))
            typer.echo(
                f"Ingestion {ingestion.status}: discovered={ingestion.source_records_discovered} "
                f"parsed={ingestion.source_records_parsed} standardized={ingestion.source_records_standardized} "
                f"rejected={ingestion.source_records_quality_rejected} published={ingestion.source_records_published} "
                f"completeness={ingestion.completeness_state} origin={ingestion.quality_origin} "
                f"(hash={ingestion.content_hash})"
            )
    except AskBhaloError as exc:
        typer.echo(f"Ingestion failed: {exc}", err=True)
        raise typer.Exit(1) from exc


def _run_ephemeral(
    adapter_key: str,
    *,
    current: bool,
    backfill_window: bool,
    file: Path | None,
) -> None:
    if sum(bool(x) for x in (current, backfill_window, file)) != 1:
        typer.echo("Specify exactly one of --current, --backfill-window, or --file.", err=True)
        raise typer.Exit(2)
    log = get_logger("cli")
    from data_platform.orchestration.ephemeral_capture import EphemeralCapturePipeline

    try:
        with session_scope() as session:
            pipeline = EphemeralCapturePipeline(session)
            run = pipeline.run(
                adapter_key,
                current=current,
                backfill_window=backfill_window,
                local_path=str(file) if file else None,
            )
            session.flush()
            log.info("cli_ephemeral_complete", adapter=adapter_key, status=run.status, id=str(run.id))
            typer.echo(
                f"Capture {run.status}: discovered={run.files_discovered} new={run.new_files} "
                f"known={run.known_files} changed={run.changed_files} stored={run.raw_artifacts_stored} "
                f"success={run.ingest_success} failed={run.ingest_failed} quality={run.quality_result} "
                f"frontier={run.source_frontier}"
            )
    except AskBhaloError as exc:
        typer.echo(f"Capture failed: {exc}", err=True)
        raise typer.Exit(1) from exc


@ingest_app.command("ieso-dayahead")
def ingest_ieso_dayahead(
    current: bool = typer.Option(False, "--current", help="Capture the current Day-Ahead Totals XML."),
    backfill_window: bool = typer.Option(False, "--backfill-window", help="Capture every XML in the public window."),
    file: Path | None = typer.Option(None, "--file", exists=True, help="Local XML file or directory."),
) -> None:
    """Capture IESO Day-Ahead Totals (ephemeral public XML)."""
    _run_ephemeral("ieso-dayahead", current=current, backfill_window=backfill_window, file=file)


@ingest_app.command("ieso-predispatch")
def ingest_ieso_predispatch(
    current: bool = typer.Option(False, "--current", help="Capture the current Pre-dispatch Totals XML."),
    backfill_window: bool = typer.Option(False, "--backfill-window", help="Capture every XML in the public window."),
    file: Path | None = typer.Option(None, "--file", exists=True, help="Local XML file or directory."),
) -> None:
    """Capture IESO Pre-dispatch Totals (ephemeral public XML)."""
    _run_ephemeral("ieso-predispatch", current=current, backfill_window=backfill_window, file=file)


@ingest_app.command("ieso-realtime-totals")
def ingest_ieso_realtime_totals(
    current: bool = typer.Option(False, "--current", help="Capture the current Real-time Totals XML."),
    backfill_window: bool = typer.Option(False, "--backfill-window", help="Capture every XML in the public window."),
    file: Path | None = typer.Option(None, "--file", exists=True, help="Local XML file or directory."),
) -> None:
    """Capture IESO Real-time Totals (ephemeral public XML)."""
    _run_ephemeral("ieso-realtime-totals", current=current, backfill_window=backfill_window, file=file)


@ingest_app.command("ieso-adequacy")
def ingest_ieso_adequacy(
    current: bool = typer.Option(False, "--current", help="Capture the current Adequacy3 XML pointer."),
    backfill_window: bool = typer.Option(False, "--backfill-window", help="Capture every Adequacy XML in the public window."),
    file: Path | None = typer.Option(None, "--file", exists=True, help="Local Adequacy XML file or directory."),
    limit: int | None = typer.Option(None, "--limit", help="Optional max files for a resumable slice."),
    retry_failed: bool = typer.Option(
        False,
        "--retry-failed",
        help="Retry unresolved failed Adequacy retrievals only. Does not rediscover the public window.",
    ),
) -> None:
    """Capture IESO Adequacy3 forecast vintages (Track A)."""
    _run_track_a(
        "ieso-adequacy",
        current=current,
        backfill_window=backfill_window,
        file=file,
        limit=limit,
        retry_failed=retry_failed,
    )


@ingest_app.command("ieso-fsa")
def ingest_ieso_fsa(
    current: bool = typer.Option(False, "--current", help="Capture the current FSA ZIP pointer."),
    backfill_window: bool = typer.Option(False, "--backfill-window", help="Capture listed FSA ZIP files."),
    file: Path | None = typer.Option(None, "--file", exists=True, help="Local FSA ZIP file or directory."),
    recent_months: int | None = typer.Option(None, "--recent-months", help="Phase A: latest N complete months."),
    limit: int | None = typer.Option(None, "--limit", help="Optional max files for a resumable slice."),
) -> None:
    """Capture IESO Hourly Electricity Consumption by FSA (Track A)."""
    _run_track_a(
        "ieso-fsa",
        current=current,
        backfill_window=backfill_window,
        file=file,
        recent_months=recent_months,
        limit=limit,
    )


@ingest_app.command("ieso-industrial")
def ingest_ieso_industrial(
    current: bool = typer.Option(False, "--current", help="Capture the current Industrial Load XML."),
    backfill_window: bool = typer.Option(False, "--backfill-window", help="Capture the public Industrial archive."),
    file: Path | None = typer.Option(None, "--file", exists=True, help="Local Industrial XML file or directory."),
    limit: int | None = typer.Option(None, "--limit", help="Optional max files for a resumable slice."),
) -> None:
    """Capture IESO Industrial Load by Sector (Track A)."""
    _run_track_a("ieso-industrial", current=current, backfill_window=backfill_window, file=file, limit=limit)


@ingest_app.command("ieso-b1")
def ingest_ieso_b1(
    adapter: str = typer.Argument(..., help="Track B1 adapter key, e.g. ieso-tx-outage-d0-2"),
    current: bool = typer.Option(False, "--current", help="Capture the current public pointer."),
    backfill_window: bool = typer.Option(False, "--backfill-window", help="Capture listed archive files (recent first)."),
    file: Path | None = typer.Option(None, "--file", exists=True, help="Local file or directory."),
    limit: int | None = typer.Option(None, "--limit", help="Optional max files for a resumable slice."),
    retry_failed: bool = typer.Option(False, "--retry-failed", help="Retry unresolved failed retrievals only."),
) -> None:
    """Capture a Track B1 IESO family (transmission, intertie, TRA, tariff peak)."""
    _run_track_b1(adapter, current=current, backfill_window=backfill_window, file=file, limit=limit, retry_failed=retry_failed)


@ingest_app.command("oeb-rrr")
def ingest_oeb_rrr(
    adapter: str = typer.Argument("oeb-rrr-212", help="OEB RRR adapter key, e.g. oeb-rrr-212"),
    current: bool = typer.Option(False, "--current", help="Capture the current public RRR file."),
    backfill_window: bool = typer.Option(False, "--backfill-window", help="Capture catalogued current and archive files."),
    file: Path | None = typer.Option(None, "--file", exists=True, help="Local XML file or directory."),
    limit: int | None = typer.Option(None, "--limit", help="Optional max files for a resumable slice."),
    retry_failed: bool = typer.Option(False, "--retry-failed", help="Retry unresolved failed retrievals only."),
) -> None:
    """Capture an OEB RRR Wave 1 family (2.1.2, 2.1.5.4, 2.1.5.5, 2.1.4.2, 2.1.4.1)."""
    _run_oeb_rrr(adapter, current=current, backfill_window=backfill_window, file=file, limit=limit, retry_failed=retry_failed)


@ingest_app.command("oeb-rrr-212")
def ingest_oeb_rrr_212(
    current: bool = typer.Option(False, "--current"),
    backfill_window: bool = typer.Option(False, "--backfill-window"),
    file: Path | None = typer.Option(None, "--file", exists=True),
    limit: int | None = typer.Option(None, "--limit"),
    retry_failed: bool = typer.Option(False, "--retry-failed"),
) -> None:
    _run_oeb_rrr("oeb-rrr-212", current=current, backfill_window=backfill_window, file=file, limit=limit, retry_failed=retry_failed)


@ingest_app.command("oeb-rrr-2154")
def ingest_oeb_rrr_2154(
    current: bool = typer.Option(False, "--current"),
    backfill_window: bool = typer.Option(False, "--backfill-window"),
    file: Path | None = typer.Option(None, "--file", exists=True),
    limit: int | None = typer.Option(None, "--limit"),
    retry_failed: bool = typer.Option(False, "--retry-failed"),
) -> None:
    _run_oeb_rrr("oeb-rrr-2154", current=current, backfill_window=backfill_window, file=file, limit=limit, retry_failed=retry_failed)


@ingest_app.command("oeb-rrr-2155")
def ingest_oeb_rrr_2155(
    current: bool = typer.Option(False, "--current"),
    backfill_window: bool = typer.Option(False, "--backfill-window"),
    file: Path | None = typer.Option(None, "--file", exists=True),
    limit: int | None = typer.Option(None, "--limit"),
    retry_failed: bool = typer.Option(False, "--retry-failed"),
) -> None:
    _run_oeb_rrr("oeb-rrr-2155", current=current, backfill_window=backfill_window, file=file, limit=limit, retry_failed=retry_failed)


@ingest_app.command("oeb-rrr-2142")
def ingest_oeb_rrr_2142(
    current: bool = typer.Option(False, "--current"),
    backfill_window: bool = typer.Option(False, "--backfill-window"),
    file: Path | None = typer.Option(None, "--file", exists=True),
    limit: int | None = typer.Option(None, "--limit"),
    retry_failed: bool = typer.Option(False, "--retry-failed"),
) -> None:
    _run_oeb_rrr("oeb-rrr-2142", current=current, backfill_window=backfill_window, file=file, limit=limit, retry_failed=retry_failed)


@ingest_app.command("oeb-rrr-2141")
def ingest_oeb_rrr_2141(
    current: bool = typer.Option(False, "--current"),
    backfill_window: bool = typer.Option(False, "--backfill-window"),
    file: Path | None = typer.Option(None, "--file", exists=True),
    limit: int | None = typer.Option(None, "--limit"),
    retry_failed: bool = typer.Option(False, "--retry-failed"),
) -> None:
    _run_oeb_rrr("oeb-rrr-2141", current=current, backfill_window=backfill_window, file=file, limit=limit, retry_failed=retry_failed)


def _run_oeb_rrr(
    adapter_key: str,
    *,
    current: bool,
    backfill_window: bool,
    file: Path | None,
    limit: int | None = None,
    retry_failed: bool = False,
) -> None:
    flags = (current, backfill_window, file, retry_failed)
    if sum(bool(x) for x in flags) != 1:
        typer.echo(
            "Specify exactly one of --current, --backfill-window, --file, or --retry-failed.",
            err=True,
        )
        raise typer.Exit(2)
    log = get_logger("cli")
    from data_platform.commercial.oeb import certify_oeb_products
    from data_platform.ingestion.sources.oeb.rrr_fields import RRR_TARGETS
    from data_platform.orchestration.oeb_capture import OebRrrCapturePipeline

    if adapter_key not in RRR_TARGETS:
        typer.echo(f"Unknown OEB RRR adapter. Registered: {sorted(RRR_TARGETS)}", err=True)
        raise typer.Exit(2)
    _assert_no_live_ingest()
    if file is None:
        from data_platform.ingestion.retrieval import preflight_oeb_open_data

        preflight = preflight_oeb_open_data()
        if not preflight.get("ok"):
            typer.echo(
                f"OEB source unavailable ({preflight.get('reason')}). Not starting a large RRR backfill.",
                err=True,
            )
            raise typer.Exit(1)
    try:
        with session_scope() as session:
            pipeline = OebRrrCapturePipeline(session)
            run = pipeline.run(
                adapter_key,
                current=current,
                backfill_window=backfill_window,
                local_path=str(file) if file else None,
                limit=limit,
                retry_failed=retry_failed,
            )
            cert = certify_oeb_products(session)
            session.flush()
            log.info("cli_oeb_rrr_complete", adapter=adapter_key, status=run.status, id=str(run.id))
            typer.echo(
                f"Capture {run.status}: discovered={run.files_discovered} new={run.new_files} "
                f"known={run.known_files} stored={run.raw_artifacts_stored} "
                f"success={run.ingest_success} failed={run.ingest_failed}"
            )
            typer.echo("Certification: " + ", ".join(f"{k.split('.')[-1]}={v}" for k, v in cert.items()))
    except AskBhaloError as exc:
        typer.echo(f"Capture failed: {exc}", err=True)
        raise typer.Exit(1) from exc


def _run_track_a(
    adapter_key: str,
    *,
    current: bool,
    backfill_window: bool,
    file: Path | None,
    recent_months: int | None = None,
    limit: int | None = None,
    retry_failed: bool = False,
) -> None:
    flags = (current, backfill_window, file, retry_failed)
    if sum(bool(x) for x in flags) != 1:
        typer.echo(
            "Specify exactly one of --current, --backfill-window, --file, or --retry-failed.",
            err=True,
        )
        raise typer.Exit(2)
    log = get_logger("cli")
    from data_platform.commercial.track_a import certify_track_a_products
    from data_platform.orchestration.track_a_capture import TrackACapturePipeline

    try:
        with session_scope() as session:
            pipeline = TrackACapturePipeline(session)
            run = pipeline.run(
                adapter_key,
                current=current,
                backfill_window=backfill_window,
                local_path=str(file) if file else None,
                recent_months=recent_months,
                limit=limit,
                retry_failed=retry_failed,
            )
            cert = certify_track_a_products(session)
            session.flush()
            log.info("cli_track_a_complete", adapter=adapter_key, status=run.status, id=str(run.id))
            typer.echo(
                f"Capture {run.status}: discovered={run.files_discovered} new={run.new_files} "
                f"known={run.known_files} stored={run.raw_artifacts_stored} "
                f"success={run.ingest_success} failed={run.ingest_failed} frontier={run.source_frontier}"
            )
            typer.echo("Certification: " + ", ".join(f"{k.split('.')[-1]}={v}" for k, v in cert.items()))
    except AskBhaloError as exc:
        typer.echo(f"Capture failed: {exc}", err=True)
        raise typer.Exit(1) from exc


def _run_track_b1(
    adapter_key: str,
    *,
    current: bool,
    backfill_window: bool,
    file: Path | None,
    limit: int | None = None,
    retry_failed: bool = False,
) -> None:
    flags = (current, backfill_window, file, retry_failed)
    if sum(bool(x) for x in flags) != 1:
        typer.echo(
            "Specify exactly one of --current, --backfill-window, --file, or --retry-failed.",
            err=True,
        )
        raise typer.Exit(2)
    log = get_logger("cli")
    from data_platform.commercial.track_b1 import certify_track_b1_products
    from data_platform.orchestration.track_b1_capture import TRACK_B1_TARGETS, TrackB1CapturePipeline

    if adapter_key not in TRACK_B1_TARGETS:
        typer.echo(f"Unknown Track B1 adapter. Registered: {sorted(TRACK_B1_TARGETS)}", err=True)
        raise typer.Exit(2)
    _assert_no_live_ingest()
    if file is None:
        from data_platform.ingestion.retrieval import preflight_ieso_reports

        preflight = preflight_ieso_reports()
        if not preflight.get("ok"):
            typer.echo(
                f"IESO source unavailable ({preflight.get('reason')}). Not starting a large B1 backfill.",
                err=True,
            )
            raise typer.Exit(1)
    try:
        with session_scope() as session:
            pipeline = TrackB1CapturePipeline(session)
            run = pipeline.run(
                adapter_key,
                current=current,
                backfill_window=backfill_window,
                local_path=str(file) if file else None,
                limit=limit,
                retry_failed=retry_failed,
            )
            cert = certify_track_b1_products(session)
            session.flush()
            log.info("cli_track_b1_complete", adapter=adapter_key, status=run.status, id=str(run.id))
            typer.echo(
                f"Capture {run.status}: discovered={run.files_discovered} new={run.new_files} "
                f"known={run.known_files} stored={run.raw_artifacts_stored} "
                f"success={run.ingest_success} failed={run.ingest_failed} frontier={run.source_frontier}"
            )
            typer.echo("Certification: " + ", ".join(f"{k.split('.')[-1]}={v}" for k, v in cert.items()))
    except AskBhaloError as exc:
        typer.echo(f"Capture failed: {exc}", err=True)
        raise typer.Exit(1) from exc


@app.command("recover-orphaned-runs")
def recover_orphaned_runs(
    reason: str = typer.Option("SYSTEM_RESTART", "--reason", help="Recorded interruption_reason."),
    dry_run: bool = typer.Option(False, "--dry-run"),
) -> None:
    """Finalize CaptureRuns/Ingestions left RUNNING after a host restart. Does not delete rows."""
    from data_platform.orchestration.orphaned_runs import finalize_orphaned_runs, live_ingest_processes

    live = live_ingest_processes()
    if live:
        typer.echo("Live ingest process detected; not marking runs interrupted:")
        for row in live:
            typer.echo(f"  pid={row.get('pid')} {row.get('cmdline')}")
        raise typer.Exit(2)
    with session_scope() as session:
        result = finalize_orphaned_runs(session, reason=reason, live_processes=[])
        if dry_run:
            session.rollback()
            typer.echo("Dry run. Would repair:")
        else:
            session.flush()
        typer.echo(f"Capture runs repaired: {len(result['repaired_capture_runs'])}")
        for row in result["repaired_capture_runs"]:
            typer.echo(f"  {row['adapter_key']} {row['id']} -> {row['lifecycle']}")
        typer.echo(f"Ingestions repaired: {len(result['repaired_ingestions'])}")
        for row in result["repaired_ingestions"]:
            typer.echo(f"  {row['source_file_name']} {row['id']} -> {row['status']}")


def _assert_no_live_ingest() -> None:
    from data_platform.orchestration.orphaned_runs import live_ingest_processes

    live = live_ingest_processes()
    if live:
        typer.echo("A live ingest worker already exists. Not starting another.", err=True)
        for row in live:
            typer.echo(f"  pid={row.get('pid')} {row.get('cmdline')}", err=True)
        raise typer.Exit(2)


capture_app = typer.Typer(no_args_is_help=True, help="Scheduled / manual capture entrypoints")
app.add_typer(capture_app, name="capture")


@capture_app.command("ephemeral-ieso")
def capture_ephemeral_ieso(
    current: bool = typer.Option(False, "--current", help="Capture only current pointer files."),
) -> None:
    """Run all high-priority ephemeral IESO Totals captures (Day-Ahead, Pre-dispatch, Real-time)."""
    log = get_logger("cli")
    from data_platform.orchestration.ephemeral_capture import run_ephemeral_ieso

    try:
        with session_scope() as session:
            runs = run_ephemeral_ieso(session, current=current)
            session.flush()
            for run in runs:
                typer.echo(
                    f"{run.adapter_key}: {run.status} discovered={run.files_discovered} "
                    f"new={run.new_files} known={run.known_files} success={run.ingest_success} "
                    f"failed={run.ingest_failed}"
                )
            log.info("cli_ephemeral_ieso_complete", runs=len(runs))
    except AskBhaloError as exc:
        typer.echo(f"Ephemeral capture failed: {exc}", err=True)
        raise typer.Exit(1) from exc


def main() -> None:
    app()


if __name__ == "__main__":
    sys.exit(app())
