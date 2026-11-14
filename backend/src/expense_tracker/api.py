from collections.abc import Callable
from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from pydantic import ValidationError
from sqlalchemy.orm import Session

from expense_tracker.access import AccessContext, get_access_context, require_membership
from expense_tracker.anthropic_receipts import AnthropicReceiptAnalyzer
from expense_tracker.auth_dependencies import protect_mutation
from expense_tracker.balances import get_group_balances
from expense_tracker.dependencies import commit_session, get_session
from expense_tracker.errors import Conflict, Forbidden, InvalidData, NotFound
from expense_tracker.models import Group, GroupParticipant
from expense_tracker.receipt_ai import analyze_group_receipt, receipt_ai_enabled
from expense_tracker.receipt_analysis import ReceiptAnalysisError
from expense_tracker.receipts import (
    MAX_IMAGE_BYTES,
    MAX_REQUEST_BYTES,
    create_with_receipt,
    get_receipt,
)
from expense_tracker.schemas import (
    AppCapabilities,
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
    list_expenses,
    list_groups,
    list_participants,
    rename_participant,
    retire_participant,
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
    except InvalidData as exc:
        raise HTTPException(status_code=422, detail=exc.message) from exc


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


@router.get("/groups/{group_id}/expenses", response_model=list[ExpenseRead])
def get_expenses(
    group_id: UUID,
    month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    session: Session = session_dependency,
    access: AccessContext = access_dependency,
) -> list[ExpenseRead]:
    return _call(lambda: list_expenses(session, group_id, access, month))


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


async def read_uploaded_image(upload: UploadFile) -> bytes:
    content = bytearray()
    while chunk := await upload.read(1024 * 1024):
        if len(content) + len(chunk) > MAX_IMAGE_BYTES:
            raise HTTPException(status_code=413, detail="Zdjęcie jest za duże.")
        content.extend(chunk)
    if not content:
        raise HTTPException(
            status_code=422, detail="Wybierz poprawny obraz JPG, PNG lub WebP."
        )
    return bytes(content)


@router.post(
    "/groups/{group_id}/receipts/analyze",
    response_model=ReceiptDraftRead,
)
async def post_analyze_receipt(
    group_id: UUID,
    request: Request,
    image: Annotated[UploadFile, File()],
    session: Session = session_dependency,
    access: AccessContext = access_dependency,
) -> ReceiptDraftRead:
    """Return a draft. This route does not commit an expense, receipt or items."""
    try:
        require_membership(session, group_id, access)
    except NotFound as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc
    except Forbidden as exc:
        raise HTTPException(status_code=403, detail=exc.message) from exc
    content = await read_uploaded_image(image)
    analyzer = getattr(request.app.state, "receipt_analyzer", None)
    if analyzer is None:
        analyzer = AnthropicReceiptAnalyzer(request.app.state.settings)
    try:
        return await analyze_group_receipt(
            session,
            group_id,
            access,
            content,
            analyzer,
            request.app.state.auth_limiter,
        )
    except ReceiptAnalysisError as exc:
        raise _ai_http_error(exc) from None
    except NotFound as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc
    except Forbidden as exc:
        raise HTTPException(status_code=403, detail=exc.message) from exc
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
