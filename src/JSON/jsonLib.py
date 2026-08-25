import json
from typing import Any


def serialize_json(body: Any) -> str:
    """Serializa el cuerpo en el mismo formato que se envía a Artemis."""

    if body is None:
        return ""

    return json.dumps(body, ensure_ascii=False, separators=(",", ":"))


# Alias conservado para no romper integraciones que importen el nombre anterior.
serializeJSON = serialize_json
