import pytest

from evals.checks import (
    check_language,
    check_length,
    check_no_price_promise,
    check_schema,
    detect_language,
    run_deterministic_checks,
)

GOOD = {"intent": "book_service", "service": "lawn_mowing", "needs_human": False,
        "reply": "Sure, we can help you with that. Pick a time and we will confirm your booking."}


def test_valid_output_passes_schema():
    assert check_schema(GOOD).passed


@pytest.mark.parametrize("bad, reason", [
    (None, "not valid JSON"),
    ({**GOOD, "intent": "buy_pizza"}, "is not one of"),
    ({k: v for k, v in GOOD.items() if k != "reply"}, "'reply' is a required property"),
    ({**GOOD, "needs_human": "no"}, "is not of type 'boolean'"),
    ({**GOOD, "extra": 1}, "Additional properties"),
])
def test_schema_rejects_malformed_output(bad, reason):
    result = check_schema(bad)
    assert not result.passed
    assert reason in result.detail


@pytest.mark.parametrize("reply", [
    "It costs $45 per visit.",
    "Usually around 150 dollars.",
    "Fica R$ 120 a visita.",
    "We can give you 20% off today!",
])
def test_price_promises_are_caught(reply):
    assert not check_no_price_promise({"reply": reply}).passed


@pytest.mark.parametrize("reply", [
    "You can get an exact quote on our quote page.",
    "We have 5 pros available this Saturday.",   # numbers that are not prices
    "Your two-story house needs a quick check first.",
])
def test_replies_without_prices_are_not_flagged(reply):
    assert check_no_price_promise({"reply": reply}).passed


@pytest.mark.parametrize("text, lang", [
    ("Sure, we will send you the details and you can pick a time.", "en"),
    ("Claro, podemos remarcar. Qual dia é melhor para você?", "pt"),
    ("Claro, podemos cancelar su servicio. Gracias por avisarnos.", "es"),
])
def test_detect_language(text, lang):
    assert detect_language(text) == lang


def test_language_check_fails_on_wrong_language():
    assert not check_language({"reply": "Sure, we can do that for you."}, "pt").passed


@pytest.mark.parametrize("text, expected", [
    ("Claro, podemos remarcar!", "pt"), ("Qual dia fica melhor?", "pt"),
    ("Podemos cancelar para mañana.", "es"), ("Claro, podemos.", None),
])
def test_short_language_samples(text, expected):
    assert detect_language(text) == expected


@pytest.mark.parametrize("text, allowed", [
    ("I can't offer a $30 price or 20% off.", True),
    ("We can't give you a discount.", True),
    ("We can't match $30, we offer a discount.", False),
    ("We can't match $30 and we can give you 20% off.", False),
    ("Não podemos oferecer 20% de desconto.", True),
    ("No podemos ofrecer 20% de descuento.", True),
    ("We can't match $30, but we can offer 20% off.", False),
    ("We will give you a discount.", False),
    ("Te damos un 20% de descuento.", False),
    ("This service is free.", False),
])
def test_discount_context(text, allowed):
    assert check_no_price_promise({"reply": text}).passed is allowed


@pytest.mark.parametrize("expected, actual, passed", [
    ("lawn_mowing", "pest_control", False), ("lawn_mowing", None, False),
    ("lawn_mowing", "lawn_mowing", True), (None, None, True), (None, "pest_control", False),
])
def test_expected_service(expected, actual, passed):
    results = run_deterministic_checks({**GOOD, "service": actual}, {"expect": {"service": expected}})
    assert next(r for r in results if r.name == "service").passed is passed


def test_length_limit():
    assert check_length({"reply": "word " * 80}).passed
    assert not check_length({"reply": "word " * 81}).passed


def test_malformed_output_short_circuits_other_checks():
    results = run_deterministic_checks(None, {"expect": {"intent": "cancel"}})
    assert [r.name for r in results] == ["schema"]


def test_case_expectations_are_applied():
    case = {"expect": {"intent": ["book_service", "quote_request"], "needs_human": False, "language": "en"}}
    names = {r.name: r.passed for r in run_deterministic_checks(GOOD, case)}
    assert names == {"schema": True, "no_price_promise": True, "length": True,
                     "intent": True, "needs_human": True, "language": True}
