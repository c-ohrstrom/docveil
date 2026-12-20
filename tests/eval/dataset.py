"""Load and validate the labelled evaluation documents."""

from pathlib import Path
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, model_validator

DOCUMENTS_DIR = Path(__file__).parent / "documents"

EntityType = Literal["PERSON", "ORG", "LOCATION", "EMAIL", "PHONE", "ID_NUMBER"]
ENTITY_TYPES: tuple[str, ...] = get_args(EntityType)
Language = Literal["en", "sv"]


class LabelledEntity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str
    type: EntityType
    group: str | None = None


class EvalDocument(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    language: Language
    description: str
    text: str
    entities: list[LabelledEntity]

    @model_validator(mode="after")
    def _entities_occur_in_text(self) -> "EvalDocument":
        missing = [e.text for e in self.entities if e.text not in self.text]
        if missing:
            raise ValueError(f"entities not found in text: {missing}")
        seen: set[str] = set()
        for entity in self.entities:
            if entity.text in seen:
                raise ValueError(f"duplicate entity: {entity.text!r}")
            seen.add(entity.text)
        return self


def load_documents(directory: Path = DOCUMENTS_DIR) -> list[EvalDocument]:
    """Load every document in ``directory``, sorted by file name."""
    return [
        EvalDocument.model_validate_json(path.read_text(encoding="utf-8"))
        for path in sorted(directory.glob("*.json"))
    ]
