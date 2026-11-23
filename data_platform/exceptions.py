"""Explicit failure types. Nothing in the pipeline should swallow these."""


class AskBhaloError(Exception):
    """Base platform error."""


class SourceUnavailableError(AskBhaloError):
    """Authoritative source could not be retrieved."""


class UnexpectedSchemaError(AskBhaloError):
    """Source artifact does not match the expected schema."""


class InvalidSourceContentError(AskBhaloError):
    """Source artifact is unreadable or structurally unusable."""


class ParseError(AskBhaloError):
    """Source records could not be parsed."""


class RawStorageError(AskBhaloError):
    """Immutable raw storage failed."""


class DatabaseError(AskBhaloError):
    """Persistence failed."""


class QualityFailureError(AskBhaloError):
    """Critical data-quality rules failed; curated publication is blocked."""
