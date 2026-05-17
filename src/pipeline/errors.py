"""Exception hierarchy for the pipeline.

Two broad categories:

- PipelineError subclasses signal conditions the pipeline cannot
  meaningfully recover from on its own (bad config, wrong file shape,
  unreadable source). These should propagate and exit non-zero.

- ValidationError is row-scoped. The pipeline catches it deliberately,
  records the offending row with a reason, and continues. It is never
  caught silently elsewhere.
"""

from dataclasses import dataclass
from typing import Optional


class PipelineError(Exception):
    """Base class for pipeline-level failures."""


class ConfigError(PipelineError):
    """Raised when the caller supplies an unusable configuration."""


class SchemaError(PipelineError):
    """Raised when the input file is missing required columns or
    contains a column shape we cannot interpret."""


class DuplicateKeyError(PipelineError):
    """Raised when a primary key collision is detected across rows.

    This is fatal because downstream loads assume uniqueness; silently
    keeping the first or last occurrence would produce results that
    look correct but are wrong.
    """

    def __init__(self, key: str, first_line: int, second_line: int):
        self.key = key
        self.first_line = first_line
        self.second_line = second_line
        super().__init__(
            f"duplicate transaction_id {key!r} at lines "
            f"{first_line} and {second_line}"
        )


@dataclass
class ValidationError(Exception):
    """A single record failed validation.

    `field` is None when the error spans the whole record (e.g. a
    cross-field rule). `line` is the 1-based source line for reporting.
    """

    field: Optional[str]
    value: object
    reason: str
    line: Optional[int] = None

    def __str__(self) -> str:
        loc = f"line {self.line}" if self.line is not None else "row"
        if self.field is None:
            return f"{loc}: {self.reason}"
        return f"{loc}: field {self.field!r} = {self.value!r}: {self.reason}"
