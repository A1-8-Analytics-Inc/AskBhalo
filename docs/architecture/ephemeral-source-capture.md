# Ephemeral source capture

CLI:

```
askbhalo ingest ieso-dayahead --current
askbhalo ingest ieso-dayahead --backfill-window
askbhalo ingest ieso-predispatch --current
askbhalo ingest ieso-predispatch --backfill-window
askbhalo ingest ieso-realtime-totals --current
askbhalo ingest ieso-realtime-totals --backfill-window
askbhalo capture ephemeral-ieso
```

`capture ephemeral-ieso` runs all three high-priority Totals sources. The process is idempotent on `(dataset, filename, hash)`, retries HTTP three times, commits each artifact so a long backfill is restartable, writes `CaptureRun` rows, and stores immutable XML artifacts.

Schedule externally (Task Scheduler, cron) — do not introduce Airflow or Kubernetes for this increment.

```
python -m data_platform.cli capture ephemeral-ieso
```


Preferred parse format is XML. CSV companions are listed by IESO but are not required to reconstruct the canonical forecast model.
