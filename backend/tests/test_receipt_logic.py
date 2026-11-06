from base64 import b64encode
from io import BytesIO
from unittest.mock import Mock
from uuid import uuid4

import pytest
from PIL import Image
from sqlalchemy.orm import Session

from expense_tracker.access import AccessContext
from expense_tracker.errors import InvalidData, NotFound
from expense_tracker.receipts import decode_image, get_receipt


def test_valid_image_round_trips_as_bytes() -> None:
    output = BytesIO()
    Image.new("RGB", (40, 60), "white").save(output, format="PNG")
    image = output.getvalue()
    assert decode_image(b64encode(image).decode()) == (image, "image/png")


@pytest.mark.parametrize("encoded", ["not-base64!", "PHN2Zy8+", ""])
def test_non_image_is_rejected(encoded: str) -> None:
    with pytest.raises(InvalidData):
        decode_image(encoded)


def test_outsider_cannot_read_image_bytes() -> None:
    session = Mock(spec=Session)
    session.scalar.return_value = None
    with pytest.raises(NotFound):
        get_receipt(session, uuid4(), uuid4(), AccessContext(uuid4()))
    assert session.scalar.call_count == 1
