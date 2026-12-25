"""Small synchronous PostgREST boundary. Never select card secrets for room reads."""

from typing import Protocol

from backend.db import get_supabase

CARD_FIELDS = "id,agent_id,bank_code,card_code,card_label,monthly_cap_paise,cap_used_paise,is_shared_with_group,is_frozen"


class Store(Protocol):
    def rows(self, table: str, columns: str = "*", **filters) -> list[dict]: ...
    def insert(
        self, table: str, rows: list[dict], *, unique: str | None = None
    ) -> None: ...
    def update(self, table: str, values: dict, **filters) -> None: ...
    def release_unplanned(self, room: str, tx_id: str) -> None: ...
    def delete_room(self, room_id: str) -> None: ...


def _filter(query, filters):
    for field, value in filters.items():
        query = (
            query.in_(field, value)
            if isinstance(value, list)
            else query.eq(field, value)
        )
    return query


class SupabaseStore:
    def __init__(self):
        self.client = get_supabase()

    def rows(self, table, columns="*", **filters):
        result = []
        while True:
            query = _filter(self.client.table(table).select(columns), filters)
            order = (
                "created_at.asc,step_order.asc,id"
                if table == "agent_events"
                else "created_at.asc,id"
            )
            page = (
                query.order(order).range(len(result), len(result) + 499).execute().data
            )
            result.extend(page)
            if len(page) < 500:
                return result

    def insert(self, table, rows, *, unique=None):
        target = self.client.table(table)
        if unique:
            target.upsert(rows, on_conflict=unique, ignore_duplicates=True).execute()
        else:
            target.insert(rows).execute()

    def update(self, table, values, **filters):
        query = self.client.table(table).update(values)
        if not _filter(query, filters).execute().data:
            raise Conflict("Record changed during checkout. Retry the same key.")

    def release_unplanned(self, room, tx_id):
        self.client.table("transactions").delete().eq("room_id", room).eq(
            "id", tx_id
        ).eq("status", "PENDING").is_("receipt_ref", "null").execute()

    def delete_room(self, room_id):
        self.client.table("rooms").delete().eq("id", room_id).execute()


class NotFound(Exception):
    pass


class Conflict(Exception):
    pass


def one(store: Store, table: str, columns: str = "*", **filters) -> dict:
    rows = store.rows(table, columns, **filters)
    if not rows:
        raise NotFound("Room or record not found.")
    return rows[0]
