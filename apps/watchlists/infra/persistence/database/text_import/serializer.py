from apps.watchlists.core.domain.text_import import TextImport
from apps.watchlists.infra.persistence.database.text_import.text_import import (
    TextImportRow,
)


def serialize_text_import(text_import: TextImport) -> TextImportRow:
    return TextImportRow(
        id=text_import.id,
        user_id=text_import.user_id,
        extractor=text_import.extractor.value,
        titles_count=text_import.titles_count,
        input_tokens=text_import.input_tokens,
        output_tokens=text_import.output_tokens,
        created_at=text_import.created_at,
    )
