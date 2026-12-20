from pathlib import Path

import pytest

from tests.eval.dataset import DOCUMENTS_DIR, EvalDocument, load_documents

PATHS = sorted(DOCUMENTS_DIR.glob("*.json"))


def test_dataset_covers_both_languages() -> None:
    languages = {doc.language for doc in load_documents()}
    assert languages == {"en", "sv"}


@pytest.mark.parametrize("path", PATHS, ids=[p.stem for p in PATHS])
def test_document_is_valid(path: Path) -> None:
    doc = EvalDocument.model_validate_json(path.read_text(encoding="utf-8"))
    assert doc.id == path.stem
    assert path.stem.startswith(f"{doc.language}-")
    assert doc.entities


def test_rejects_entity_missing_from_text() -> None:
    with pytest.raises(ValueError, match="not found"):
        EvalDocument.model_validate(
            {
                "id": "x",
                "language": "en",
                "description": "",
                "text": "Hello",
                "entities": [{"text": "Bob", "type": "PERSON"}],
            }
        )
