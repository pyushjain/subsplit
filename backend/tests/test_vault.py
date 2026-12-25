from types import SimpleNamespace

import pytest
from cryptography.exceptions import InvalidTag

from backend.services import vault


@pytest.fixture
def card(monkeypatch):
    monkeypatch.setattr(
        vault, "get_settings", lambda: SimpleNamespace(vault_master_key="test")
    )
    return vault.Vault().provision(
        {
            "id": "1",
            "agent_id": "2",
            "card_code": "HDFC_SWIGGY",
            "bank_code": "HDFC",
            "card_label": "Swiggy",
            "monthly_cap_paise": 1000,
            "cap_used_paise": 10,
            "is_frozen": False,
            "is_shared_with_group": True,
        }
    )


def test_binding_and_scope(card):
    service = vault.Vault()
    token = service.checkout_token(card, "2", "order1")
    assert len(token) == 64
    assert token == vault.Vault().checkout_token(card, "2", "order1")
    assert token != service.checkout_token(card, "2", "order2")
    assert card["encrypted_secret"] != service.provision(card)["encrypted_secret"]
    with pytest.raises(InvalidTag):
        service.checkout_token(dict(card, id="other"), "2", "order1")
    with pytest.raises(InvalidTag):
        service.checkout_token(
            dict(card, encrypted_secret="AAAA" + card["encrypted_secret"][4:]),
            "2",
            "order1",
        )
    with pytest.raises(PermissionError):
        service.checkout_token(card, "other", "order1")
    with pytest.raises(PermissionError):
        service.checkout_token(dict(card, is_frozen=True), "2", "order1")


def test_only_public_perks(card):
    assert vault.Vault.perks(card)[0].model_dump() == {
        "bank_code": "HDFC",
        "card_code": "HDFC_SWIGGY",
        "card_label": "Swiggy",
        "remaining_cap_paise": 990,
    }
    assert not vault.Vault.perks(dict(card, is_shared_with_group=False))


def test_ephemeral_fallback(monkeypatch):
    monkeypatch.setattr(
        vault, "get_settings", lambda: SimpleNamespace(vault_master_key="")
    )
    with pytest.warns(RuntimeWarning, match="Development"):
        vault.Vault()
