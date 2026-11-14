"""Authenticated receipt draft analysis. Never inserts expenses or images."""

import asyncio
from base64 import b64encode
from io import BytesIO
from uuid import UUID

from PIL import Image
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from expense_tracker.access import AccessContext, require_membership
from expense_tracker.anthropic_receipts import MAX_ANTHROPIC_BASE64_BYTES
from expense_tracker.config import Settings
from expense_tracker.rate_limit import AuthRateLimiter, RateLimitExceeded
from expense_tracker.receipt_analysis import (
    ReceiptAnalysis,
    ReceiptAnalysisError,
    ReceiptAnalyzer,
    fold_label,
    without_receipt_headers,
)
from expense_tracker.receipts import MAX_IMAGE_BYTES, load_image
from expense_tracker.schemas import ReceiptDraftItemRead, ReceiptDraftRead

RECEIPT_AI_PER_MINUTE = 8
ANALYSIS_MAX_EDGE = 1600
KNOWN_CATEGORIES = (
    "Zakupy spożywcze",
    "Dom i rachunki",
    "Higiena i kosmetyki",
    "Transport",
    "Przyjemności",
    "Pozostałe",
)
_CATEGORY_BY_LABEL = {fold_label(name): name for name in KNOWN_CATEGORIES}


def receipt_ai_enabled(settings: Settings) -> bool:
    if settings.receipt_ai_provider != "anthropic":
        return False
    key = settings.anthropic_api_key
    return key is not None and bool(key.get_secret_value().strip())


def canonical_category(value: str | None) -> str | None:
    if value is None:
        return None
    return _CATEGORY_BY_LABEL.get(fold_label(value))


def _jpeg_bytes(image: Image.Image, quality: int) -> bytes:
    frame = image if image.mode == "RGB" else image.convert("RGB")
    buffer = BytesIO()
    frame.save(buffer, format="JPEG", quality=quality, optimize=True)
    if frame is not image:
        frame.close()
    return buffer.getvalue()


def _resize(image: Image.Image, edge: int) -> Image.Image:
    width, height = image.size
    longest = max(width, height)
    if longest <= edge:
        return image
    scale = edge / longest
    size = (max(1, round(width * scale)), max(1, round(height * scale)))
    return image.resize(size, Image.Resampling.LANCZOS)


def fit_image_for_analysis(content: bytes) -> str:
    """Return base64 that fits Claude's encoded image limit.

    Pillow already validates receipt images, so resizing uses that library.
    The original bytes are not stored.
    """
    image, _mime = load_image(content)
    try:
        encoded = b64encode(content).decode("ascii")
        if (
            len(encoded) <= MAX_ANTHROPIC_BASE64_BYTES
            and max(image.size) <= ANALYSIS_MAX_EDGE
        ):
            return encoded
        edge = min(ANALYSIS_MAX_EDGE, max(image.size))
        while True:
            resized = _resize(image, edge)
            try:
                for quality in (85, 70, 55, 40):
                    blob = _jpeg_bytes(resized, quality)
                    if len(blob) > MAX_IMAGE_BYTES:
                        continue
                    encoded = b64encode(blob).decode("ascii")
                    if len(encoded) <= MAX_ANTHROPIC_BASE64_BYTES:
                        return encoded
            finally:
                if resized is not image:
                    resized.close()
            if edge <= 640:
                break
            edge = max(640, edge * 3 // 4)
    finally:
        image.close()
    raise ReceiptAnalysisError(
        "Obraz jest za duży do analizy AI (limit 10 MB Base64).",
        code="image_too_large",
    )


def receipt_draft_read(draft: ReceiptAnalysis) -> ReceiptDraftRead:
    merchant = draft.store
    items = [
        ReceiptDraftItemRead(
            name=item.name,
            amount_minor=item.amount_minor,
            suggested_category=canonical_category(item.suggested_category),
        )
        for item in (draft.items or [])
    ]
    return ReceiptDraftRead(
        title=merchant,
        merchant=merchant,
        purchase_date=draft.purchase_date,
        total_minor=draft.total_minor,
        items=items,
        warnings=list(draft.warnings),
    )


def require_group_member(engine: Engine, group_id: UUID, access: AccessContext) -> None:
    """Check membership on a short-lived session and release the connection."""
    session = Session(engine)
    try:
        require_membership(session, group_id, access)
    finally:
        session.close()


def consume_receipt_attempt(limiter: AuthRateLimiter, user_id: UUID) -> None:
    """Count one authenticated attempt before any image work or provider call."""
    try:
        limiter.check(
            namespace="receipt-ai",
            key=str(user_id),
            limit=RECEIPT_AI_PER_MINUTE,
        )
    except RateLimitExceeded as exc:
        raise ReceiptAnalysisError(
            "Zbyt wiele analiz paragonów. Spróbuj za minutę.",
            code="user_rate_limit",
        ) from exc


def draft_from_image(image: bytes, analyzer: ReceiptAnalyzer) -> ReceiptDraftRead:
    """Scale and call the analyzer away from the request event loop.

    The database session must already be closed. This function does not write.
    """
    prepared = fit_image_for_analysis(image)
    draft = asyncio.run(analyzer.analyze(prepared))
    return receipt_draft_read(without_receipt_headers(draft))
