from engine.api.highlight import highlight_words
from engine.contracts import Quote, Word
from engine.store.db import PageLayout

SENTENCE = "Here the light reactions take place (in the thylakoid membrane). They need light."


def layout(text: str, has_text_layer: bool = True) -> PageLayout:
    words = [Word(w, (10.0 * i, 0.0, 10.0 * i + 9, 12.0)) for i, w in enumerate(text.split())]
    return PageLayout(1, words, (600.0, 800.0), has_text_layer)


def test_quotes_join_neighbouring_words_and_put_the_longest_first():
    found = highlight_words(layout(SENTENCE), ["membrane", "light", "reaction"])
    assert len(found.boxes) == 4
    assert found.quotes == (
        Quote("Here the", "light reactions", "take place (in the thylakoid"),
        Quote("take place (in the thylakoid", "membrane", "). They need light."),
        Quote("the thylakoid membrane). They need", "light", "."),
    )


def test_scanned_pages_have_boxes_but_no_quotes():
    found = highlight_words(layout(SENTENCE, has_text_layer=False), ["light"])
    assert len(found.boxes) == 2
    assert found.quotes == ()


def test_nothing_to_highlight():
    assert highlight_words(layout(SENTENCE), []) is None
    assert highlight_words(layout(SENTENCE), ["zebra"]) is None
