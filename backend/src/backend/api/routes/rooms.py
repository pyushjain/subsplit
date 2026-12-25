from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from pydantic import ValidationError

from backend.models.schemas import MandatePatch, Order, OrderResult, RoomState, Slug
from backend.services import orchestrator as core
from backend.services.store import Store, SupabaseStore

router = APIRouter(prefix="/rooms", tags=["rooms"])
MAX_UPLOAD = 10 * 1024 * 1024
AUDIO = {
    "audio/webm": "webm",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/ogg": "ogg",
    "audio/mp4": "m4a",
    "audio/mpeg": "mp3",
    "audio/flac": "flac",
}
BILLS = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
    "application/pdf": "pdf",
}


def get_store() -> Store:
    try:
        return SupabaseStore()
    except RuntimeError:
        raise HTTPException(503, "Configure Supabase to use rooms.") from None


Database = Annotated[Store, Depends(get_store)]


@router.post("", status_code=201)
def create_room(db: Database) -> RoomState:
    return core.seed(db)


@router.get("/{room_id}")
def room_state(room_id: UUID, db: Database) -> RoomState:
    return core.state(db, str(room_id))


@router.delete("/{room_id}", status_code=204)
def remove_room(room_id: UUID, db: Database) -> None:
    with core.room_lock(str(room_id)):
        db.delete_room(str(room_id))


@router.post("/{room_id}/orders/run")
def run(room_id: UUID, order: Order, db: Database) -> OrderResult:
    return core.run_order(db, str(room_id), order)


def media_options(
    requested_by_slug: Annotated[Slug, Form()] = "you",
    idempotency_key: Annotated[str | None, Form()] = None,
    include_audio: Annotated[bool, Form()] = True,
    participant_slugs: Annotated[list[Slug] | None, Form()] = None,
) -> Order:
    try:
        return Order(
            prompt="Media order",
            requested_by_slug=requested_by_slug,
            participant_slugs=participant_slugs,
            include_audio=include_audio,
            idempotency_key=idempotency_key or str(uuid4()),
        )
    except ValidationError:
        raise HTTPException(422, "Check participants and idempotency key.") from None


MediaOrder = Annotated[Order, Depends(media_options)]


def upload(file: UploadFile, kind: str) -> core.Upload:
    mime = (file.content_type or "").split(";")[0].lower()
    formats = AUDIO if kind == "voice" else BILLS
    if mime not in formats:
        raise HTTPException(415, "Unsupported upload format.")
    data = file.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "Maximum upload size is 10 MiB.")
    if not data:
        raise HTTPException(422, "Upload a nonempty file.")
    return core.Upload(kind, data, f"{kind}.{formats[mime]}", mime)


@router.post("/{room_id}/orders/voice")
def voice(
    room_id: UUID, file: UploadFile, order: MediaOrder, db: Database
) -> OrderResult:
    return core.run_order(
        db,
        str(room_id),
        order.model_copy(update={"prompt": "Voice order"}),
        upload(file, "voice"),
    )


@router.post("/{room_id}/orders/receipt")
def receipt(
    room_id: UUID, file: UploadFile, order: MediaOrder, db: Database
) -> OrderResult:
    return core.run_order(
        db,
        str(room_id),
        order.model_copy(update={"prompt": "Receipt order"}),
        upload(file, "receipt"),
    )


@router.patch("/{room_id}/agents/{agent_id}/mandate")
def mandate(
    room_id: UUID, agent_id: UUID, changes: MandatePatch, db: Database
) -> RoomState:
    return core.patch(db, str(room_id), str(agent_id), changes)


@router.post("/{room_id}/splits/{split_id}/confirm")
def confirm(
    room_id: UUID, split_id: UUID, db: Database, settle: bool = False
) -> RoomState:
    return core.confirm(db, str(room_id), str(split_id), settle)
