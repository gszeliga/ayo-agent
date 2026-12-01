"""The reply: the turn's last text, the fallback and the closing message."""

from ayo_copilot.conversation.reply import CLOSED_REPLY, FALLBACK_REPLY, compose_reply


def test_the_last_non_empty_text_is_the_reply() -> None:
    texts = ["  Perfecto, ya tengo los cuatro datos. ", None, "", "  \n", "¿Qué evidencia tienes?"]
    assert compose_reply(texts, capped=False) == "¿Qué evidencia tienes?"


def test_a_text_written_with_the_tool_calls_and_again_after_is_sent_once() -> None:
    same = "Registro la medida: el fleje nuevo varía ±0,08 mm. ¿Cuál es la tolerancia?"
    assert compose_reply([same, same], capped=False) == same
    reworded = [
        "Registro que el proveedor nuevo coincide con el inicio. ¿Qué bobina había?",
        "He registrado el dato del proveedor nuevo. ¿Podéis sacar la bobina de cada parada?",
    ]
    assert compose_reply(reworded, capped=False) == reworded[1]


def test_an_earlier_text_is_used_when_the_last_call_has_none() -> None:
    assert compose_reply(["Apunto el dato.", None], capped=False) == "Apunto el dato."


def test_capped_appends_the_fallback_after_the_last_text() -> None:
    assert compose_reply(["Registro el dato.", "Y la zona."], capped=True) == (
        f"Y la zona.\n\n{FALLBACK_REPLY}"
    )
    assert compose_reply([None], capped=True) == FALLBACK_REPLY


def test_an_empty_reply_becomes_the_fallback() -> None:
    assert compose_reply([], capped=False) == FALLBACK_REPLY
    assert compose_reply([None, " "], capped=False) == FALLBACK_REPLY


def test_a_closing_turn_keeps_its_text_or_gets_the_closing_message() -> None:
    assert compose_reply(["Cierro el caso."], capped=False, closed=True) == "Cierro el caso."
    assert compose_reply([None, " "], capped=False, closed=True) == CLOSED_REPLY
