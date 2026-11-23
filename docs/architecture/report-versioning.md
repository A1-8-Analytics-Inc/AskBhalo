# Report versioning

`SourceReportVersion` is the first-class publisher artifact.

Latest-in-stem uses CreatedAt, then retrieved_at. `_vN` is not assumed later than the unversioned file.

`supersedes_version_id` chains versions of the same filename stem. `is_latest_known_version` marks the current head.

When a filename leaves the public listing, `no_longer_in_public_window_at` is set only if Ask Bhalo previously captured it while the scheduler was running.
