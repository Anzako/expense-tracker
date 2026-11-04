"""Normalised participant names.

Python is the source of truth. Services always store ``name_key`` from
``participant_name_key``. The database function is only a fallback for an
insert that omitted the key, and the trigger fills ``name_key`` only when it
is null or blank. It must not overwrite a key the service just set.

The fallback matches this function for ordinary spaces, Polish letters,
U+00A0, U+202F and ``İ`` (U+0130 → ``i`` + combining dot, the same result as
``str.lower()``). Full Unicode casefold (``ß`` → ``ss``) is not used.
"""

import re

_WHITESPACE = re.compile(r"\s+")
_NBSP = "\u00a0"
_NNBSP = "\u202f"
_DOTTED_I = "\u0130"
_DOTTED_I_LOWER = "i\u0307"
DISPLAY_NAME_LIMIT = 100

PARTICIPANT_NAME_KEY_FUNCTION_SQL = """
CREATE OR REPLACE FUNCTION participant_name_key(raw text)
RETURNS text
LANGUAGE sql
IMMUTABLE
PARALLEL SAFE
AS $$
    SELECT lower(
        replace(
            regexp_replace(
                regexp_replace(
                    replace(
                        replace(coalesce(raw, ''), chr(160), ' '),
                        chr(8239),
                        ' '
                    ),
                    '^[[:space:]]+|[[:space:]]+$',
                    '',
                    'g'
                ),
                '[[:space:]]+',
                ' ',
                'g'
            ),
            chr(304),
            chr(105) || chr(775)
        )
    );
$$
"""

FILL_NAME_KEY_FUNCTION_SQL = """
CREATE OR REPLACE FUNCTION group_participants_fill_name_key()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.name_key IS NULL OR btrim(NEW.name_key) = '' THEN
        NEW.name_key := participant_name_key(NEW.display_name);
    END IF;
    RETURN NEW;
END;
$$
"""


def normalise_display_name(value: str) -> str:
    """Trim the ends and collapse internal whitespace. Keep letter case."""
    prepared = value.replace(_NBSP, " ").replace(_NNBSP, " ")
    return _WHITESPACE.sub(" ", prepared).strip()


def participant_name_key(value: str) -> str:
    """Case-insensitive key. ``Hania``, ``hania`` and `` Hania `` match."""
    normalised = normalise_display_name(value)
    return normalised.replace(_DOTTED_I, _DOTTED_I_LOWER).lower()


def distinct_active_name(display_name: str, taken_keys: set[str]) -> tuple[str, str]:
    """Return a display name whose key is not already taken.

    The unchanged name wins when its key is free. Later copies get a visible
    suffix `` (2)``, `` (3)``, and so on, shortened so the name still fits
    in 100 characters.
    """
    key = participant_name_key(display_name)
    if key and key not in taken_keys:
        return display_name, key
    number = 2
    while number < 10000:
        suffix = f" ({number})"
        base = display_name
        if len(base) + len(suffix) > DISPLAY_NAME_LIMIT:
            base = base[: DISPLAY_NAME_LIMIT - len(suffix)].rstrip()
        candidate = f"{base}{suffix}"
        candidate_key = participant_name_key(candidate)
        if candidate_key and candidate_key not in taken_keys:
            return candidate, candidate_key
        number += 1
    raise RuntimeError("Nie udało się rozróżnić zdublowanych imion.")
