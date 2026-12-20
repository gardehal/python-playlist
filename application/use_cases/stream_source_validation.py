from typing import Union

from enums.StreamSourceType import StreamSourceType
from exceptions.domain_exceptions import StreamSourceError


def normalize_stream_source_type_id(stream_source_type_id: Union[int, str]) -> int:
    """Normalize and validate a StreamSource type ID from a form or caller."""
    if isinstance(stream_source_type_id, bool) or not isinstance(stream_source_type_id, (int, str)):
        raise StreamSourceError("Stream source type ID must be a valid type number.")

    try:
        normalized_type_id = int(stream_source_type_id)
    except ValueError as error:
        raise StreamSourceError("Stream source type ID must be a valid type number.") from error

    valid_type_ids = {0, *(source_type.value for source_type in StreamSourceType)}
    if normalized_type_id not in valid_type_ids:
        raise StreamSourceError(f"Stream source type ID {normalized_type_id} is not supported.")

    return normalized_type_id