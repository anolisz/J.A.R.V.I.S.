import pytest

from app.brain.reasoning import strip_reasoning


@pytest.mark.parametrize(
    ("raw", "expected", "found"),
    [
        ("Szia, hogy vagy?", "Szia, hogy vagy?", False),
        ("<think>a user köszön</think>\n\nSzia!", "Szia!", True),
        (
            "A user köszön, válaszolok.\n</think>\n\nSzia!",
            "Szia!",
            True,
        ),  # opening tag was in prompt
        ("Szia! <think>hm</think> Hogy vagy?", "Szia!  Hogy vagy?", True),
        ("<think>a</think>egy<think>b</think> kettő", "egy kettő", True),
        ("Szia!<think>félbeszakadt gondolat", "Szia!", True),
        ("<think>csak gondolkodás</think>", "", True),
        ("x</think>y</think>Válasz", "Válasz", True),
    ],
)
def test_strip_reasoning(raw, expected, found):
    assert strip_reasoning(raw) == (expected, found)
