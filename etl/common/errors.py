class ETLError(Exception):
    """Base ETL failure."""


class ValidationError(ETLError):
    """A dataset failed validation."""


class ExtractError(ETLError):
    """A source file could not be read."""
