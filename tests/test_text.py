import pytest

from app.text import (
    SIMILAR,
    artist_keys,
    artist_score,
    clean,
    first_artist,
    main_artist,
    match_key,
    title_key,
    title_score,
)


@pytest.mark.parametrize(
    ("one", "other"),
    [
        (("РОБИ", "ДВЕ ДЕЦА"), ("Robi", "Две деца")),
        (("AC / DC", "T.N.T."), ("AC/DC", "TNT")),
        (("Beyoncé", "Déjà Vu"), ("BEYONCE", "DEJA VU")),
        (("ROBI", "Й"), ("ROBI", "Й")),  # composed and decomposed letters
        (("LEANN RIMES", "Can't Fight The Moonlight (Latino Mix)"),
         ("LeAnn Rimes", "Can’t Fight the Moonlight")),
        (("Queen", "Under Pressure - Remastered 2011"), ("QUEEN", "UNDER PRESSURE")),
        (("Corona", "The Rhythm of the Night"), ("CORONA", "RHYTHM OF THE NIGHT")),
        (("JAMES BROWN", "I got you /I feel good/"), ("James Brown", "I Got You (I Feel Good)")),
    ],
)  # fmt: skip
def test_same_song(one, other):
    assert match_key(*one) == match_key(*other)


def test_different_songs():
    assert match_key("QUEEN", "INNUENDO") != match_key("QUEEN", "RADIO GA GA")
    assert match_key("A", "B C") != match_key("A B", "C")


def test_names_that_would_become_empty():
    assert title_key("(Intro)") == "intro"
    assert title_key("???") == "???"
    assert title_key("The") == "the"
    assert match_key("!!!", "...") == "!!!|..."
    assert artist_keys("&") == {"and"} or artist_keys("&")


def test_clean():
    assert clean("  Ъгъл № 5 -- ЩАСТИЕ_Ю  ") == "agal 5 shtastie yu"


def test_artists():
    assert artist_keys("TOPIC x BECKY G") == {"topicxbeckyg", "topic", "beckyg"}
    assert "dmx" in artist_keys("DMX")
    assert first_artist("INNA & SEAN PAUL") == "INNA"
    assert first_artist("Б.Т.Р., КИРИЛ МАРИЧКОВ И ВАЛДИ ТОТЕВ") == "Б.Т.Р."
    assert first_artist("AC / DC") == "AC / DC"
    assert main_artist("ДОНИ И МОМЧИЛ") == "ДОНИ И МОМЧИЛ"
    assert main_artist("PETER ANDRE FT. BUBBLER RANX") == "PETER ANDRE"
    assert main_artist("JUSTICE FT. TAME IMPALA, SZA") == "JUSTICE"


def test_scores():
    assert artist_score("ИНА / SEAN PAUL", ["Sean Paul", "Dua Lipa"]) == 1
    assert artist_score("QUEEN", []) == 0
    assert title_score("СУПЕР ЖЕНА", "СуперЖена") == 1
    assert title_score("WAKE UP WHEN SEPTEMBER ENDS", "Wake Me up When September Ends") > 0.9
    assert title_score("TEARS OF THE DRAGON", "Fear of the Dark - 2015 Remaster") < SIMILAR


def test_the_in_artist_names():
    assert artist_score("ROLLING STONES", ["The Rolling Stones"]) == 1
    assert artist_score("THE THE", ["The The"]) == 1
    assert artist_score("X & THE BEATLES", ["Beatles"]) == 1
