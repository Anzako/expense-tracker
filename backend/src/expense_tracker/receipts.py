from base64 import b64decode
from binascii import Error
from io import BytesIO
from uuid import UUID

from PIL import Image, ImageOps
from sqlalchemy import select
from sqlalchemy.orm import Session, undefer

from expense_tracker.access import AccessContext, require_membership
from expense_tracker.errors import InvalidData, NotFound
from expense_tracker.models import Group, Receipt
from expense_tracker.schemas import ExpenseRead, ExpenseWithReceipt
from expense_tracker.services import (
    begin_item_split_expense,
    create_expense,
    get_expense,
    replace_receipt_items,
    save_item_split,
)

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_REQUEST_BYTES = 4 * ((MAX_IMAGE_BYTES + 2) // 3) + 256 * 1024
FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}


def load_image(content: bytes) -> tuple[Image.Image, str]:
    """Validate receipt bytes and return a loaded copy. Does not store anything."""
    if not 0 < len(content) <= MAX_IMAGE_BYTES:
        raise InvalidData("Zdjęcie musi mieć najwyżej 10 MB.")
    try:
        with Image.open(BytesIO(content), formats=list(FORMATS)) as image:
            if (
                image.width * image.height > 25_000_000
                or getattr(image, "n_frames", 1) != 1
            ):
                raise InvalidData("Wybierz pojedynczy obraz o rozdzielczości do 25 MP.")
            image.load()
            if image.format not in FORMATS:
                raise InvalidData("Wybierz poprawny obraz JPG, PNG lub WebP.")
            oriented = ImageOps.exif_transpose(image)
            source = image if oriented is None else oriented
            try:
                loaded = source.copy()
            finally:
                if source is not image:
                    source.close()
            mime_type = FORMATS[image.format]
        return loaded, mime_type
    except InvalidData:
        raise
    except (ValueError, OSError, Image.DecompressionBombError) as exc:
        raise InvalidData("Wybierz poprawny obraz JPG, PNG lub WebP.") from exc


def decode_image(encoded: str) -> tuple[bytes, str]:
    try:
        content = b64decode(encoded, validate=True)
    except Error as exc:
        raise InvalidData("Wybierz poprawny obraz JPG, PNG lub WebP.") from exc
    image, mime_type = load_image(content)
    image.close()
    return content, mime_type


def create_with_receipt(
    session: Session, group_id: UUID, access: AccessContext, data: ExpenseWithReceipt
) -> ExpenseRead:
    require_membership(session, group_id, access)
    content, mime_type = decode_image(data.image_base64)
    if data.items and not session.scalar(
        select(Group.receipt_item_categories_enabled).where(Group.id == group_id)
    ):
        raise InvalidData("Kategoryzacja pozycji jest wyłączona w tej grupie.")
    if data.expense.split_mode == "items":
        if not data.items:
            raise InvalidData(
                "Podział według pozycji wymaga co najmniej jednej pozycji."
            )
        expense_row = begin_item_split_expense(session, group_id, data.expense, access)
        session.add(
            Receipt(
                expense_id=expense_row.id,
                group_id=group_id,
                mime_type=mime_type,
                content=content,
            )
        )
        session.flush()
        replace_receipt_items(
            session,
            expense_row.id,
            data.items,
            expense_row.total_minor,
            match_total=False,
        )
        save_item_split(session, expense_row, data.expense)
        return get_expense(session, group_id, expense_row.id, access)
    expense = create_expense(session, group_id, data.expense, access)
    session.add(
        Receipt(
            expense_id=expense.id,
            group_id=group_id,
            mime_type=mime_type,
            content=content,
        )
    )
    session.flush()
    if data.items:
        replace_receipt_items(session, expense.id, data.items, expense.total_minor)
    return get_expense(session, group_id, expense.id, access)


def get_receipt(
    session: Session, group_id: UUID, expense_id: UUID, access: AccessContext
) -> Receipt:
    require_membership(session, group_id, access)
    receipt = session.scalar(
        select(Receipt)
        .options(undefer(Receipt.content))
        .where(Receipt.group_id == group_id, Receipt.expense_id == expense_id)
    )
    if receipt is None:
        raise NotFound("Nie znaleziono paragonu.")
    return receipt
