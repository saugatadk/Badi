"""Domain errors. The API layer maps each one to an HTTP status."""


class NotFoundError(LookupError):
    """A road or settlement id does not exist in the graph."""


class ConflictError(RuntimeError):
    """A road kept changing while a report was being recorded."""


class InvalidReportError(ValueError):
    """An observation asks for something its source is not allowed to do."""


class InvalidDatasetError(ValueError):
    """An uploaded topology is malformed. Nothing has been written."""


class GraphUnavailableError(RuntimeError):
    """FalkorDB cannot be reached."""

    def __init__(self) -> None:
        super().__init__("FalkorDB is unreachable. The graph database service is required.")
