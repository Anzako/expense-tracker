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
from expense_tracker.schemas import ReceiptItemData
from expense_tracker.services import validate_receipt_total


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


def test_item_amounts_must_match_the_total_in_grosze() -> None:
    items = [
        ReceiptItemData(
            name="Mięso mielone", amount_minor=2500, category="Zakupy spożywcze"
        ),
        ReceiptItemData(
            name="Antyperspirant", amount_minor=2000, category="Higiena i kosmetyki"
        ),
    ]
    validate_receipt_total(items, 4500)
    with pytest.raises(InvalidData, match=r"\+1 gr"):
        validate_receipt_total(items, 4501)
