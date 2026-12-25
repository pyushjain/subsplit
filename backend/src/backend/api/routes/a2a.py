from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from backend.api.routes.rooms import Database
from backend.models.schemas import Order, Slug
from backend.services import orchestrator as core
from backend.services.a2a import RpcRequest
from backend.services.mcp_client import CommerceError
from backend.services.sarvam import InputError
from backend.services.store import Conflict, NotFound, Store, one

router = APIRouter(prefix="/rooms/{room_id}", tags=["A2A"])
METHODS = ("query_perks", "delegate_checkout", "verify_split")


@router.get("/agents/{slug}/.well-known/agent.json")
def discovery(room_id: UUID, slug: Slug, request: Request, db: Database) -> dict:
    agent = one(db, "agents", room_id=str(room_id), slug=slug)
    return {
        "name": agent["display_name"] + " · Personal Money Agent",
        "version": "1.0",
        "description": "SubSplit room-scoped sandbox money agent",
        "url": str(request.url_for("agent_rpc", room_id=str(room_id))),
        "preferredTransport": "JSONRPC",
        "capabilities": {"streaming": False},
        "defaultInputModes": ["application/json"],
        "defaultOutputModes": ["application/json"],
        "skills": [
            {
                "id": method,
                "name": method,
                "description": f"{method} for {slug}",
                "tags": ["commerce"],
            }
            for method in METHODS
        ],
    }


def error(code: int, message: str, rpc_id=None):
    return {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": code, "message": message}}


def execute(room: str, call: RpcRequest, db: Store):
    if call.method not in METHODS:
        return error(-32601, "Method not found", call.id)
    try:
        if call.method == "delegate_checkout":
            # External callers provide intent only. Always re-quote, rank and authorize server-side.
            params = call.params.copy()
            slug = params.pop("slug", None)
            if slug not in core.SLUGS:
                return error(-32602, "Invalid target", call.id)
            order = Order.model_validate(params)
            result = core.run_order(db, room, order, target=slug)
            return {
                "jsonrpc": "2.0",
                "id": call.id,
                "result": result.model_dump(mode="json"),
            }
        with core.room_lock(room):
            return core.mesh_for(db, room).dispatch(call)
    except (ValidationError, InputError):
        return error(-32602, "Invalid params", call.id)
    except (NotFound, CommerceError, Conflict) as exc:
        return error(-32000, str(exc), call.id)


@router.post("/a2a")
async def agent_rpc(room_id: UUID, request: Request, db: Database) -> dict:
    try:
        body = await request.json()
    except ValueError:
        return error(-32700, "Parse error")
    try:
        call = RpcRequest.model_validate(body)
    except ValidationError:
        return error(-32600, "Invalid Request")
    return await run_in_threadpool(execute, str(room_id), call, db)
