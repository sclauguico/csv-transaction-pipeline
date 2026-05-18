from dataclasses import dataclass
from typing import Optional


class PipelineError(Exception):
    pass


class ConfigError(PipelineError):
    pass


class SchemaError(PipelineError):
    pass


class DuplicateKeyError(PipelineError):
    def __init__(self, key: str, first_line: int, second_line: int):
        self.key = key
        self.first_line = first_line
        self.second_line = second_line
        super().__init__(
            f"duplicate transaction_id {key!r} at lines {first_line} and {second_line}"
        )


@dataclass
class ValidationError(Exception):
    field: Optional[str]
    value: object
    reason: str
    line: Optional[int] = None

    def __str__(self) -> str:
        loc = f"line {self.line}" if self.line is not None else "row"
        if self.field is None:
            return f"{loc}: {self.reason}"
        return f"{loc}: field {self.field!r} = {self.value!r}: {self.reason}"
