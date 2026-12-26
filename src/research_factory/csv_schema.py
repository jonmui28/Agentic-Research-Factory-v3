"""Read and validate the CSV column contract without collecting data rows."""

from pathlib import Path

from pydantic import Field

from .role_contracts import Contract
from .scientific_verification_worker import csv_columns


class Column(Contract):
    name: str = Field(min_length=1, max_length=256)
    type: str | None = Field(default=None, min_length=1, max_length=100)
    unit: str | None = Field(default=None, min_length=1, max_length=100)


class CsvSchema(Contract):
    columns: list[Column] = Field(min_length=1, max_length=256)


def read(path: Path, metadata: Path | None = None):
    header = csv_columns(path)
    if not header or len(set(header)) != len(header) or any(not col.strip() for col in header):
        raise ValueError("CSV inputs need a nonempty header with unique column names.")
    schema = (CsvSchema.model_validate_json(metadata.read_bytes()) if metadata is not None
              else CsvSchema(columns=[Column(name=name) for name in header]))
    if [column.name for column in schema.columns] != header:
        raise ValueError("The supplied CSV schema must match the file's exact header and column order.")
    return schema.model_dump(mode="json", exclude_none=True)
