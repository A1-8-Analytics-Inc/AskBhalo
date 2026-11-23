# Governance notes (Increment 01)

* Source datasets and data products are separate registry objects.
* Metrics live in a catalogue; meaning is not only a column name.
* Quality results are persisted per ingestion. Completeness states distinguish open current days (`EXPECTED_PARTIAL`) from closed-period gaps (`MISSING`).
* `quality_origin` attributes issues to SOURCE or BHALO.
* Critical quality failures block curated publication.
* Raw artifacts are retained with content hashes.
* Product contract `1.0.0` is the consumer compatibility surface.
* Tests run against `askbhalo_test` and do not mutate the developer database.
