import httpx
import pytest

from app import feed
from app.feed import Entry, FeedError, parse
from tests.conftest import FIXTURES


def xml(*items):
    return f'<?xml version="1.0"?><nowplaying-info-list>{"".join(items)}</nowplaying-info-list>'


def item(timestamp="1798544550", **properties):
    inner = "".join(
        f'<property name="{name}"><![CDATA[{value}]]></property>'
        for name, value in properties.items()
    )
    return f'<nowplaying-info timestamp="{timestamp}" type="track">{inner}</nowplaying-info>'


def test_real_feed():
    entries = parse((FIXTURES / "feeds/BG_RADIOAAC_L.xml").read_bytes())
    assert len(entries) == 50
    assert entries == sorted(entries, key=lambda e: e.started_at)
    assert any(entry.artist == "ТРАМВАЙ 5" for entry in entries)
    assert all(entry.duration > 60 for entry in entries)


def test_incomplete_entries():
    entries = parse(
        xml(
            item(cue_title="B", track_artist_name=" A  &amp;\n C ", cue_time_duration="x"),
            item(cue_title="", track_artist_name="A"),
            item(cue_title="B"),
            item(timestamp="", cue_title="B", track_artist_name="A"),
            item(cue_title="B", track_artist_name="A", cue_time_start="1000", program_id="C1"),
        ).encode()
    )
    assert entries == [
        Entry(1000, "A", "B", None, "C1"),
        Entry(1798544550000, "A &amp; C", "B", None, None),
    ]


@pytest.mark.parametrize("content", [b"", b"<html><body></body></html>", b"{}"])
def test_not_a_feed(content):
    with pytest.raises(FeedError):
        parse(content)


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (lambda request: httpx.Response(503), "error 503"),
        (lambda request: httpx.Response(200, content=xml()), "no songs for M"),
    ],
)
def test_fetch_errors(monkeypatch, answer, message):
    client = httpx.Client(transport=httpx.MockTransport(answer))
    monkeypatch.setattr(feed.httpx, "get", client.get)
    with pytest.raises(FeedError, match=message):
        feed.fetch("M")


def test_fetch_unreachable(monkeypatch):
    def fail(*args, **kwargs):
        raise httpx.ConnectTimeout("slow")

    monkeypatch.setattr(feed.httpx, "get", fail)
    with pytest.raises(FeedError, match="could not be reached"):
        feed.fetch("M")
