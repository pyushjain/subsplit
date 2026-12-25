from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.models.schemas import SLUGS, Mandate
from backend.services import sarvam as s


@pytest.fixture
def sdk(monkeypatch):
    client = Mock()
    monkeypatch.setattr(s, "get_sarvam", lambda: client)
    return client


def test_structured_parse_grounds_amount(sdk):
    sdk.chat.completions_v2.return_value.choices = [
        SimpleNamespace(
            message=SimpleNamespace(
                content='{"merchant":"zomato","gross_paise":2000,"category":"food","participant_slugs":["you"],"item_notes":["rice"]}'
            )
        )
    ]
    result = s.parse_order("Zomato ₹2,000.01 for all 4")
    assert result.intent.gross_paise == 200001
    assert result.intent.participant_slugs == list(SLUGS)
    assert result.source == "sarvam-105b"
    assert result.intent.item_notes == ["rice"]
    assert sdk.chat.completions_v2.call_args.kwargs["response_format"]["json_schema"][
        "strict"
    ]


def test_parser_fallback(sdk):
    sdk.chat.completions_v2.side_effect = RuntimeError()
    parse = s.parse_order("Zomato Rs. 1,200.5 for You, Bobby, Priya with wine")
    assert parse.source == "regex"
    assert parse.intent.gross_paise == 120050
    assert parse.intent.participant_slugs == ["you", "bobby", "priya"]
    assert parse.intent.category == "alcohol"
    for prompt in (
        "Zomato for all 4",
        "Zomato 0",
        "Zomato -50",
        "Zomato ₹12.333",
        "Zomato ₹50 or ₹40",
        "50",
    ):
        with pytest.raises(s.InputError):
            s.parse_order(prompt)


def test_prism_and_hard_constraints(sdk):
    decision = sdk.decisions.create
    decision.return_value.answers = {
        "payment": SimpleNamespace(choice="FLAGGED", confidence=0.8311)
    }
    mandate = Mandate(max_auto_paise=100)
    result = s.decide(90, "food", mandate, purpose="checkout")
    assert result.verdict == "FLAGGED" and result.confidence == 0.831
    assert decision.call_args.kwargs["model"] == "sarvam-prism"
    decision.return_value.answers["payment"].choice = "AUTO_APPROVED"
    assert s.decide(1, "alcohol", mandate, purpose="split").source == "ap2"
    assert s.decide(101, "food", mandate, purpose="checkout").verdict == "DISPUTED"
    decision.side_effect = TimeoutError()
    assert s.decide(1, "food", mandate, purpose="split").confidence is None
    assert (
        s.decide(1, "food", mandate, purpose="split", spent_today=500000).verdict
        == "DISPUTED"
    )


def test_dictate(sdk):
    sdk.dictate.transcribe.return_value.text = "  Bobby  "
    assert s.dictate(b"voice", "order.webm", "audio/webm") == "Bobby"
    assert sdk.dictate.transcribe.call_args.kwargs["vocabulary"] == [
        {"word": w} for w in s.KEYTERMS
    ]
    sdk.dictate.transcribe.return_value.text = ""
    with pytest.raises(s.InputError):
        s.dictate(b"voice", "order.webm", "audio/webm")


def test_vision(sdk, monkeypatch):
    monkeypatch.setattr(s.time, "sleep", lambda _: None)
    client = sdk.doc_ai
    client.extract.return_value.job_id = "abc"
    client.get_status.side_effect = [
        SimpleNamespace(status=status)
        for status in ("pending", "completed", "rejected")
    ]
    client.get_results.return_value.result = {
        "merchant": "Zomato",
        "total": "2,000.10",
        "line_items": ["biryani"],
        "service_charge": "10.01",
    }
    bill = s.vision(b"pdf", "bill.pdf", "application/pdf", "key")
    assert bill.gross_paise == 200010 and bill.service_charge_paise == 1001
    assert bill.line_items == ["biryani"]
    assert client.extract.call_args.kwargs["model"] == "sarvam-vision-v1"
    with pytest.raises(s.MediaError):
        s.vision(b"pdf", "bill.pdf", "application/pdf", "key")


@pytest.mark.parametrize(
    ("language", "script"),
    [("en-IN", "Paid"), ("hi-IN", "भुगतान"), ("te-IN", "చెల్లించారు")],
)
def test_native_audio(sdk, language, script):
    sdk.text.translate.return_value.translated_text = script
    convert = sdk.text_to_speech.convert
    convert.return_value.audios = ["UklGRg=="]
    assert s.speak("Paid", language) == "UklGRg=="
    assert convert.call_args.kwargs["text"] == script
    assert convert.call_args.kwargs["model"] == "bulbul:v4-flash"
    assert convert.call_args.kwargs["enable_preprocessing"]
    assert sdk.text.translate.called == (language != "en-IN")
    convert.side_effect = TimeoutError()
    assert s.speak("Paid", language) is None
