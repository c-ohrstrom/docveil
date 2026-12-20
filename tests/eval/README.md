# Evaluation set

Labelled synthetic documents used to measure detection quality (recall first, then precision) per entity type, per detector and per language. See [docs/packages/docveil-core.md](../../docs/packages/docveil-core.md#evaluation).

**Everything here is made up.** Names, organisations, addresses and numbers are invented. Phone numbers come from ranges reserved for fiction (Swedish `070-174 06 xx`, UK `07700 900xxx`, US `555-01xx`), emails use `example.com`/`example.org`, and Swedish ID numbers are invented but checksum-valid so the rules detector can be tested on them. Never add real documents or real personal data.

## Format

One JSON file per document in `documents/`, named `<language>-<nnn>-<slug>.json`:

```json
{
  "id": "en-001-incident-report",
  "language": "en",
  "description": "What kind of document this imitates",
  "text": "The document text …",
  "entities": [
    {"text": "Margaret Holloway", "type": "PERSON", "group": "holloway"},
    {"text": "Ms Holloway", "type": "PERSON", "group": "holloway"}
  ]
}
```

- `entities` lists every distinct string that must be replaced. Each string must occur in `text` exactly as written; every occurrence counts.
- `type` is one of the entity types in `dataset.py` (`ENTITY_TYPES`).
- `group` ties aliases of the same real-world entity together, so alias grouping and consistent placeholders can be scored. Entities without aliases may leave it out.

`test_dataset.py` checks every file against this format. The scorer comes in M2.
