"""POST + SSE allows the same connection to carry a JSON or multipart turn."""

import asyncio
import json
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ValidationError

from backend.api.routes.rooms import Database, MediaOrder, upload
from backend.models.schemas import Order
from backend.models.stream import ChatTurn, FollowUp, SplitEdit
from backend.services.chat import execute

router = APIRouter(prefix="/rooms/{room_id}", tags=["stream"])


def stream(db, room_id, order, mode, media=None, context=None):
    async def events():
        loop = asyncio.get_running_loop()
        queue = asyncio.Queue()

        def send(kind, data):
            payload = (
                data.model_dump_json(exclude_none=False)
                if isinstance(data, BaseModel)
                else json.dumps(data, ensure_ascii=False)
            )
            loop.call_soon_threadsafe(queue.put_nowait, (kind, payload))

        # A disconnect must not cancel a payment between reservation and receipt.
        worker = loop.run_in_executor(
            None, execute, db, str(room_id), order, mode, send, media, context
        )
        while True:
            try:
                kind, payload = await asyncio.wait_for(queue.get(), timeout=10)
            except TimeoutError:
                yield ": keep-alive\n\n"
                continue
            yield f"event: {kind}\ndata: {payload}\n\n"
            if kind == "done":
                await worker
                break

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/chat/stream")
def chat(room_id: UUID, turn: ChatTurn, db: Database):
    if isinstance(turn.context, SplitEdit) and turn.mode != "preview":
        raise HTTPException(422, "Apply split instructions to a preview first.")
    order = Order.model_validate(turn.model_dump(exclude={"mode", "context"}))
    return stream(db, room_id, order, turn.mode, context=turn.context)


@router.post("/chat/stream/{kind}")
def media_chat(
    room_id: UUID,
    kind: Literal["voice", "receipt"],
    file: UploadFile,
    order: MediaOrder,
    db: Database,
    context: str | None = Form(None, max_length=32000),
):
    try:
        draft = (
            FollowUp.model_validate_json(context)
            if context and kind == "voice"
            else None
        )
    except ValidationError:
        raise HTTPException(422, "Invalid conversation context.") from None
    return stream(db, room_id, order, "chat", upload(file, kind), draft)


@router.post("/orders/stream")
def checkout(
    room_id: UUID,
    order: Order,
    db: Database,
    mode: Literal["checkout", "preview"] = "checkout",
):
    return stream(db, room_id, order, mode)
