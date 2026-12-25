"""Only the vault handles card ciphertext and plaintext. Each card has a random key."""

import base64
import hashlib
import hmac
import secrets
import warnings
from collections.abc import Mapping
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from backend.core.config import get_settings
from backend.models.schemas import Perk

_DEV_KEY = secrets.token_bytes(32)


class Vault:
    def __init__(self) -> None:
        master = get_settings().vault_master_key
        if not master:
            warnings.warn(
                "Development vault uses an ephemeral process key", RuntimeWarning
            )
        key = hashlib.sha256(master.encode()).digest() if master else _DEV_KEY
        self._cipher = AESGCM(key)

    @staticmethod
    def _context(card: Mapping[str, Any]) -> bytes:
        return f"{card['agent_id']}:{card['id']}:{card['card_code']}".encode()

    def provision(self, card: dict) -> dict:
        nonce = secrets.token_bytes(12)
        sealed = self._cipher.encrypt(
            nonce, secrets.token_bytes(32), self._context(card)
        )
        return {**card, "encrypted_secret": base64.b64encode(nonce + sealed).decode()}

    def checkout_token(self, card: Mapping[str, Any], agent_id: str, scope: str) -> str:
        if (
            card["agent_id"] != agent_id
            or card["is_frozen"]
            or not card["is_shared_with_group"]
        ):
            raise PermissionError("Card unavailable")
        raw = base64.b64decode(card["encrypted_secret"], validate=True)
        secret = self._cipher.decrypt(raw[:12], raw[12:], self._context(card))
        return hmac.digest(secret, scope.encode(), "sha256").hex()

    @staticmethod
    def perks(card: Mapping[str, Any]) -> list[Perk]:
        if not card["is_shared_with_group"]:
            return []
        return [
            Perk(
                bank_code=card["bank_code"],
                card_code=card["card_code"],
                card_label=card["card_label"],
                remaining_cap_paise=max(
                    0, card["monthly_cap_paise"] - card["cap_used_paise"]
                ),
            )
        ]

    def authorize(self, store, agent_id: str, card_id: str, scope: str) -> str:
        from backend.services.store import one

        card = one(store, "vault_cards", id=card_id, agent_id=agent_id)
        return self.checkout_token(card, agent_id, scope)
