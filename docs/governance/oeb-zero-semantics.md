# OEB zero semantics

For several RRR files OEB states that blanks were populated with zeros.

Ask Bhalo records this as a `SOURCE_PUBLISHER_TRANSFORMATION` (`oeb_blank_to_zero`) and `SourceValueSemantics.status=UNKNOWN_ZERO_ORIGIN`.

A published `0` is retained as `0`. It is not converted to NULL. It is not claimed to be a reported zero. Ask Bhalo imputations, if ever applied, would use `ASK_BHALO_IMPUTED` and a distinct transformation origin.
