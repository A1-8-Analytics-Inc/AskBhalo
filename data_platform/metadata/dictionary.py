from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_platform.models.semantic import CanonicalDataElement, DataElement, FieldElementMap


def register_source_field(
    session: Session,
    *,
    source_dataset_id,
    spec: dict,
    canonical_element: CanonicalDataElement | None = None,
    mapping_type: str = "exact",
) -> tuple[DataElement, str]:
    """Register a physical source field. Returns (row, created|unchanged|evolved)."""
    row = session.scalar(
        select(DataElement).where(
            DataElement.source_dataset_id == source_dataset_id,
            DataElement.source_field_name == spec["source_field_name"],
        )
    )
    payload = {k: v for k, v in spec.items() if k != "canonical"}
    if row is None:
        row = DataElement(source_dataset_id=source_dataset_id, status="active", schema_version="1", **payload)
        session.add(row)
        session.flush()
        status = "created"
    else:
        evolved = False
        if row.physical_data_type != spec.get("physical_data_type", row.physical_data_type):
            row.schema_version = str(int(row.schema_version or "1") + 1)
            row.physical_data_type = spec["physical_data_type"]
            evolved = True
        for key, value in payload.items():
            if key in {"physical_data_type", "source_field_name"}:
                continue
            setattr(row, key, value)
        status = "evolved" if evolved else "unchanged"
    if canonical_element is not None:
        existing = session.scalar(
            select(FieldElementMap).where(
                FieldElementMap.data_element_id == row.id,
                FieldElementMap.canonical_element_id == canonical_element.id,
            )
        )
        if existing is None:
            session.add(
                FieldElementMap(
                    data_element_id=row.id,
                    canonical_element_id=canonical_element.id,
                    mapping_type=mapping_type,
                    version="1.0.0",
                )
            )
    return row, status
