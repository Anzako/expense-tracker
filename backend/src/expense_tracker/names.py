"""Normalised participant names.

The stored key matches PostgreSQL ``lower()`` for Polish letters and ordinary
whitespace. Unicode casefold (for example ``ß`` → ``ss``) is intentionally not
used, so the database fallback in the migration agrees with this function.
The application always writes ``name_key`` itself. The SQL function only fills
a key when a raw insert or update omitted one.
"""

import re

_WHITESPACE = re.compile(r"\s+")


def normalise_display_name(value: str) -> str:
    """Trim the ends and collapse internal whitespace. Keep letter case."""
    return _WHITESPACE.sub(" ", value).strip()


def participant_name_key(value: str) -> str:
    """Case-insensitive key. ``Hania``, ``hania`` and `` Hania `` match."""
    return normalise_display_name(value).lower()
