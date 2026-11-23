# OEB catalog

The inventory is discovered from the Drupal `view-open-data` listing. Dataset count is not hard-coded.

Each row yields:

- title and inventory description
- detail-page URL
- update frequency as published

The adapter then visits each detail page and records:

- current file URL(s)
- archival files and their “Data published …” labels
- file types
- access level
- last updated note
- start year when the description states it
- blank-to-zero language when OEB states it

Cataloguing a dataset sets `productization_status=catalogued`. Priority RRR/GIS sources may be `profiled`. None are commercial products in Increment 04.
