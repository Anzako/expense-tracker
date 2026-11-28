from collections.abc import Callable
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError
from python_multipart.exceptions import FormParserError
from python_multipart.multipart import MultipartParser, parse_options_header
from sqlalchemy.orm import Session

from expense_tracker.access import AccessContext, get_access_context
from expense_tracker.anthropic_receipts import AnthropicReceiptAnalyzer
from expense_tracker.auth_dependencies import protect_mutation
from expense_tracker.balance_entries import (
    cancel_balance_entry,
    create_balance_entry,
    list_balance_entries,
)
from expense_tracker.balances import get_group_balances
from expense_tracker.dependencies import commit_session, get_session
from expense_tracker.errors import (
    Conflict,
    ConflictingExpensePeriods,
    Forbidden,
    InvalidData,
    NotFound,
    UnbalancedBalances,
)
from expense_tracker.models import Group, GroupParticipant
from expense_tracker.receipt_ai import (
    consume_receipt_attempt,
    draft_from_image,
    receipt_ai_enabled,
    require_group_member,
)
from expense_tracker.receipt_analysis import ReceiptAnalysisError
from expense_tracker.receipts import (
    MAX_IMAGE_BYTES,
    MAX_REQUEST_BYTES,
    create_with_receipt,
    get_receipt,
)
from expense_tracker.schemas import (
    AppCapabilities,
    BalanceEntryCreate,
    BalanceEntryList,
    BalanceEntryRead,
    ExpensePeriodSummary,
    ExpenseRead,
    ExpenseUpdate,
    ExpenseWithReceipt,
    ExpenseWrite,
    GroupBalances,
    GroupCreate,
    GroupRead,
    GroupUpdate,
    ParticipantCreate,
    ParticipantRead,
    ParticipantRename,
    ReceiptDraftRead,
)
from expense_tracker.services import (
    add_participant,
    create_expense,
    create_group,
    get_expense,
    list_expense_page,
    list_groups,
    list_participants,
    rename_participant,
    retire_participant,
    summarize_expenses,
    update_expense,
    update_group,
    void_expense,
)


def protect_write(request: Request) -> None:
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        protect_mutation(
            request,
            request.app.state.settings,
            request.headers.get("X-CSRF-Protection"),
        )


router = APIRouter(
    prefix="/api", dependencies=[Depends(get_access_context), Depends(protect_write)]
)
session_dependency = Depends(get_session)
access_dependency = Depends(get_access_context)


def _call[T](action: Callable[[], T]) -> T:
    try:
        return action()
    except NotFound as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc
    except Forbidden as exc:
        raise HTTPException(status_code=403, detail=exc.message) from exc
    except Conflict as exc:
        raise HTTPException(status_code=409, detail=exc.message) from exc
    except ConflictingExpensePeriods as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    except InvalidData as exc:
        raise HTTPException(status_code=422, detail=exc.message) from exc
    except UnbalancedBalances as exc:
        raise HTTPException(status_code=500, detail=exc.message) from exc


_AI_STATUS = {
    "provider_disabled": 503,
    "receipt_analysis_error": 503,
    "provider_unavailable": 503,
    "provider_auth": 503,
    "provider_rate_limit": 429,
    "user_rate_limit": 429,
    "image_too_large": 413,
    "provider_invalid_response": 502,
    "provider_bad_request": 422,
    "provider_error": 502,
}


def _ai_http_error(exc: ReceiptAnalysisError) -> HTTPException:
    status = _AI_STATUS.get(exc.code, 502)
    headers = {"Retry-After": "60"} if status == 429 else None
    return HTTPException(status_code=status, detail=str(exc), headers=headers)


@router.get("/capabilities", response_model=AppCapabilities)
def get_capabilities(request: Request) -> AppCapabilities:
    return AppCapabilities(
        receipt_ai_enabled=receipt_ai_enabled(request.app.state.settings)
    )


@router.get("/groups", response_model=list[GroupRead])
def get_groups(
    session: Session = session_dependency,
    access: AccessContext = access_dependency,
) -> list[Group]:
    return list_groups(session, access)


@router.post("/groups", response_model=GroupRead, status_code=201)
def post_group(
    payload: GroupCreate,
    session: Session = session_dependency,
    access: AccessContext = access_dependency,
) -> Group:
    group = _call(lambda: create_group(session, payload, access))
    commit_session(session)
    return group


@router.patch("/groups/{group_id}", response_model=GroupRead)
def patch_group(
    group_id: UUID,
    payload: GroupUpdate,
    session: Session = session_dependency,
    access: AccessContext = access_dependency,
) -> Group:
    group = _call(lambda: update_group(session, group_id, payload, access))
    commit_session(session)
    return group


@router.get("/groups/{group_id}/participants", response_model=list[ParticipantRead])
def get_participants(
    group_id: UUID,
    session: Session = session_dependency,
    access: AccessContext = access_dependency,
) -> list[GroupParticipant]:
    return _call(lambda: list_participants(session, group_id, access))


@router.post(
    "/groups/{group_id}/participants",
    response_model=ParticipantRead,
    status_code=201,
    responses={
        200: {
            "model": ParticipantRead,
            "description": "Wznowiono wycofaną osobę o tym samym imieniu.",
        },
        201: {
            "model": ParticipantRead,
            "description": "Dodano nową osobę.",
        },
    },
)
def post_participant(
    group_id: UUID,
    payload: ParticipantCreate,
    response: Response,
    session: Session = session_dependency,
    access: AccessContext = access_dependency,
) -> GroupParticipant:
    saved = _call(lambda: add_participant(session, group_id, payload, access))
    if saved.reactivated:
        response.status_code = 200
    commit_session(session)
    return saved.participant


@router.patch(
    "/groups/{group_id}/participants/{participant_id}",
    response_model=ParticipantRead,
)
def patch_participant(
    group_id: UUID,
    participant_id: UUID,
    payload: ParticipantRename,
    session: Session = session_dependency,
    access: AccessContext = access_dependency,
) -> GroupParticipant:
    participant = _call(
        lambda: rename_participant(session, group_id, participant_id, payload, access)
    )
    commit_session(session)
    return participant


@router.post(
    "/groups/{group_id}/participants/{participant_id}/retire",
    response_model=ParticipantRead,
)
def post_retire_participant(
    group_id: UUID,
    participant_id: UUID,
    version: int = Query(ge=1),
    session: Session = session_dependency,
    access: AccessContext = access_dependency,
) -> GroupParticipant:
    participant = _call(
        lambda: retire_participant(session, group_id, participant_id, access, version)
    )
    commit_session(session)
    return participant


@router.get("/groups/{group_id}/balances", response_model=GroupBalances)
def get_balances(
    group_id: UUID,
    session: Session = session_dependency,
    access: AccessContext = access_dependency,
) -> GroupBalances:
    return _call(lambda: get_group_balances(session, group_id, access))


@router.get("/groups/{group_id}/balance-entries", response_model=BalanceEntryList)
def get_balance_entries(
    group_id: UUID,
    limit: int = Query(default=50),
    session: Session = session_dependency,
    access: AccessContext = access_dependency,
) -> BalanceEntryList:
    return _call(lambda: list_balance_entries(session, group_id, access, limit))


@router.post(
    "/groups/{group_id}/balance-entries",
    response_model=BalanceEntryRead,
    status_code=201,
)
def post_balance_entry(
    group_id: UUID,
    payload: BalanceEntryCreate,
    session: Session = session_dependency,
    access: AccessContext = access_dependency,
) -> BalanceEntryRead:
    saved = _call(lambda: create_balance_entry(session, group_id, payload, access))
    commit_session(session)
    return saved


@router.post(
    "/groups/{group_id}/balance-entries/{entry_id}/cancel",
    response_model=BalanceEntryRead,
)
def post_cancel_balance_entry(
    group_id: UUID,
    entry_id: UUID,
    session: Session = session_dependency,
    access: AccessContext = access_dependency,
) -> BalanceEntryRead:
    saved = _call(lambda: cancel_balance_entry(session, group_id, entry_id, access))
    commit_session(session)
    return saved


@router.get("/groups/{group_id}/expenses", response_model=list[ExpenseRead])
def get_expenses(
    group_id: UUID,
    response: Response,
    month: str | None = Query(default=None, pattern=r"^[0-9]{4}-[0-9]{2}$"),
    year: str | None = Query(default=None, pattern=r"^[0-9]{4}$"),
    q: str | None = Query(default=None),
    limit: int | None = Query(default=None, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=2**63 - 1),
    session: Session = session_dependency,
    access: AccessContext = access_dependency,
) -> list[ExpenseRead]:
    page = _call(
        lambda: list_expense_page(
            session,
            group_id,
            access,
            month=month,
            year=year,
            query=q,
            limit=limit,
            offset=offset,
        )
    )
    response.headers["X-Total-Count"] = str(page.total_count)
    response.headers["X-Total-Minor"] = str(page.total_minor)
    return page.expenses


@router.get("/groups/{group_id}/expenses/summary", response_model=ExpensePeriodSummary)
def get_expense_summary(
    group_id: UUID,
    month: str | None = Query(default=None, pattern=r"^[0-9]{4}-[0-9]{2}$"),
    year: str | None = Query(default=None, pattern=r"^[0-9]{4}$"),
    session: Session = session_dependency,
    access: AccessContext = access_dependency,
) -> ExpensePeriodSummary:
    return _call(lambda: summarize_expenses(session, group_id, access, month, year))


@router.post(
    "/groups/{group_id}/expenses",
    response_model=ExpenseRead,
    status_code=201,
)
def post_expense(
    group_id: UUID,
    payload: ExpenseWrite,
    session: Session = session_dependency,
    access: AccessContext = access_dependency,
) -> ExpenseRead:
    expense = _call(lambda: create_expense(session, group_id, payload, access))
    commit_session(session)
    return expense


async def read_receipt_payload(request: Request) -> ExpenseWithReceipt:
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_REQUEST_BYTES:
            raise HTTPException(413, "Zdjęcie jest za duże.")
        content.extend(chunk)
    try:
        return ExpenseWithReceipt.model_validate_json(content)
    except ValidationError:
        raise HTTPException(422, "Sprawdź dane wydatku i zdjęcie.") from None


receipt_payload_dependency = Depends(read_receipt_payload)


@router.post(
    "/groups/{group_id}/expenses/with-receipt",
    response_model=ExpenseRead,
    status_code=201,
)
def post_expense_with_receipt(
    group_id: UUID,
    payload: ExpenseWithReceipt = receipt_payload_dependency,
    session: Session = session_dependency,
    access: AccessContext = access_dependency,
) -> ExpenseRead:
    expense = _call(lambda: create_with_receipt(session, group_id, access, payload))
    commit_session(session)
    return expense


# Whole multipart body, slightly above the 10 MB image so the part headers fit.
ANALYZE_BODY_LIMIT = MAX_IMAGE_BYTES + 64 * 1024
FORM_REJECTED = (
    "Nie udało się odczytać przesłanego zdjęcia. Wyślij obraz JPG, PNG lub WebP."
)


def _content_length(request: Request) -> int | None:
    raw = request.headers.get("content-length")
    if raw is None:
        return None
    try:
        length = int(raw)
    except ValueError:
        raise HTTPException(
            status_code=400, detail="Niepoprawny rozmiar żądania."
        ) from None
    if length < 0:
        raise HTTPException(status_code=400, detail="Niepoprawny rozmiar żądania.")
    return length


async def read_capped_body(request: Request, limit: int) -> bytes:
    """Stop at the cap. Do not keep reading after the body is already too large."""
    announced = _content_length(request)
    if announced is not None and announced > limit:
        raise HTTPException(status_code=413, detail="Zdjęcie jest za duże.")
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > limit:
            raise HTTPException(status_code=413, detail="Zdjęcie jest za duże.")
        content.extend(chunk)
    return bytes(content)


class _ImagePart:
    """Keep the image field in memory. Never spool a receipt to disk."""

    def __init__(self) -> None:
        self._header_name = bytearray()
        self._header_value = bytearray()
        self._disposition = b""
        self._capture = False
        self.found = False
        self.too_big = False
        self.data = bytearray()

    def on_part_begin(self) -> None:
        self._capture = False
        self._disposition = b""
        self._header_name.clear()
        self._header_value.clear()

    def on_header_field(self, data: bytes, start: int, end: int) -> None:
        self._header_name.extend(data[start:end])

    def on_header_value(self, data: bytes, start: int, end: int) -> None:
        self._header_value.extend(data[start:end])

    def on_header_end(self) -> None:
        if bytes(self._header_name).lower() == b"content-disposition":
            self._disposition = bytes(self._header_value)
        self._header_name.clear()
        self._header_value.clear()

    def on_headers_finished(self) -> None:
        _mime, options = parse_options_header(self._disposition)
        if options.get(b"name") == b"image":
            self._capture = True
            self.found = True

    def on_part_data(self, data: bytes, start: int, end: int) -> None:
        if not self._capture or self.too_big:
            return
        piece = data[start:end]
        if len(self.data) + len(piece) > MAX_IMAGE_BYTES:
            self.too_big = True
            self.data.clear()
            return
        self.data.extend(piece)

    def on_part_end(self) -> None:
        self._capture = False

    def callbacks(self) -> dict[str, object]:
        return {
            "on_part_begin": self.on_part_begin,
            "on_part_data": self.on_part_data,
            "on_part_end": self.on_part_end,
            "on_header_field": self.on_header_field,
            "on_header_value": self.on_header_value,
            "on_header_end": self.on_header_end,
            "on_headers_finished": self.on_headers_finished,
        }


def image_from_multipart(body: bytes, content_type: str | None) -> bytes:
    if not body or not content_type:
        raise HTTPException(status_code=400, detail=FORM_REJECTED)
    try:
        mime, params = parse_options_header(content_type)
        boundary = params.get(b"boundary")
        if mime != b"multipart/form-data" or not boundary:
            raise FormParserError("boundary")
        part = _ImagePart()
        parser = MultipartParser(boundary, part.callbacks(), max_size=max(len(body), 1))
        parser.write(body)
        parser.finalize()
    except FormParserError:
        raise HTTPException(status_code=400, detail=FORM_REJECTED) from None
    if part.too_big:
        raise HTTPException(status_code=413, detail="Zdjęcie jest za duże.")
    if not part.found or not part.data:
        raise HTTPException(
            status_code=422, detail="Wybierz poprawny obraz JPG, PNG lub WebP."
        )
    return bytes(part.data)


@router.post(
    "/groups/{group_id}/receipts/analyze",
    response_model=ReceiptDraftRead,
)
async def post_analyze_receipt(
    group_id: UUID,
    request: Request,
    session: Session = session_dependency,
    access: AccessContext = access_dependency,
) -> ReceiptDraftRead:
    """Return a draft. Auth runs before the body is read. Nothing is saved."""
    try:
        require_group_member(request.app.state.db_engine, group_id, access)
    except NotFound as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc
    except Forbidden as exc:
        raise HTTPException(status_code=403, detail=exc.message) from exc
    # The router session authenticated the user. Release it before image work.
    session.close()
    try:
        consume_receipt_attempt(request.app.state.auth_limiter, access.user_id)
    except ReceiptAnalysisError as exc:
        raise _ai_http_error(exc) from None
    body = await read_capped_body(request, ANALYZE_BODY_LIMIT)
    image = image_from_multipart(body, request.headers.get("content-type"))
    analyzer = getattr(request.app.state, "receipt_analyzer", None)
    if analyzer is None:
        analyzer = AnthropicReceiptAnalyzer(request.app.state.settings)
    try:
        return await run_in_threadpool(draft_from_image, image, analyzer)
    except ReceiptAnalysisError as exc:
        raise _ai_http_error(exc) from None
    except InvalidData as exc:
        raise HTTPException(status_code=422, detail=exc.message) from exc


@router.get("/groups/{group_id}/expenses/{expense_id}/receipt")
def read_receipt(
    group_id: UUID,
    expense_id: UUID,
    session: Session = session_dependency,
    access: AccessContext = access_dependency,
) -> Response:
    receipt = _call(lambda: get_receipt(session, group_id, expense_id, access))
    return Response(
        receipt.content,
        media_type=receipt.mime_type,
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.get("/groups/{group_id}/expenses/{expense_id}", response_model=ExpenseRead)
def get_one_expense(
    group_id: UUID,
    expense_id: UUID,
    session: Session = session_dependency,
    access: AccessContext = access_dependency,
) -> ExpenseRead:
    return _call(lambda: get_expense(session, group_id, expense_id, access))


@router.put("/groups/{group_id}/expenses/{expense_id}", response_model=ExpenseRead)
def put_expense(
    group_id: UUID,
    expense_id: UUID,
    payload: ExpenseUpdate,
    session: Session = session_dependency,
    access: AccessContext = access_dependency,
) -> ExpenseRead:
    expense = _call(
        lambda: update_expense(session, group_id, expense_id, payload, access)
    )
    commit_session(session)
    return expense


@router.delete("/groups/{group_id}/expenses/{expense_id}", status_code=204)
def remove_expense(
    group_id: UUID,
    expense_id: UUID,
    version: int = Query(ge=1),
    session: Session = session_dependency,
    access: AccessContext = access_dependency,
) -> Response:
    _call(lambda: void_expense(session, group_id, expense_id, access, version))
    commit_session(session)
    return Response(status_code=204)
