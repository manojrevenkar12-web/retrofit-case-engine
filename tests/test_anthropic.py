import json

import httpx

from rce.extract.anthropic import AnthropicReader
from rce.world.documents import Document


def doc(mt="application/pdf"):
    return Document("d1", "energy_certificate", 1.0, meta={"bytes": b"%PDF-1.4 fake", "media_type": mt})


def tool_reply(fields):
    return httpx.Response(
        200,
        json={
            "content": [{"type": "tool_use", "name": "record_fields", "input": fields}],
            "usage": {"input_tokens": 1000, "output_tokens": 200},
        },
    )


def test_sends_the_file_and_forces_the_tool():
    seen = {}

    def handler(req):
        seen.update(json.loads(req.content))
        return tool_reply(
            {
                "living_area": {"value": "1.250", "unit": "m² AN", "where": "p1 Gebäudenutzfläche", "confidence": 0.9},
                "year_built": {"value": 1964, "unit": "year", "where": "", "confidence": 0.9},
                "units": None,
            }
        )

    reader = AnthropicReader(httpx.Client(transport=httpx.MockTransport(handler), base_url="https://api.anthropic.com"), "k")
    out, call = reader.read(doc(), "fast", ["living_area", "year_built", "units"])
    block = seen["messages"][0]["content"][0]
    assert block["type"] == "document" and block["source"]["media_type"] == "application/pdf"
    assert seen["tool_choice"] == {"type": "tool", "name": "record_fields"}
    assert [r.field for r in out] == ["living_area"]  # no location, no value; null stays out
    assert call.eur > 0


def test_photos_go_as_images():
    seen = {}

    def handler(req):
        seen.update(json.loads(req.content))
        return tool_reply({})

    AnthropicReader(httpx.Client(transport=httpx.MockTransport(handler), base_url="https://a"), "k").read(
        doc("image/jpeg"), "fast", ["roof_done"]
    )
    assert seen["messages"][0]["content"][0]["type"] == "image"


def test_overload_is_retried_with_retry_after_and_errors_give_nothing():
    calls, waits = [], []

    def handler(req):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(529, headers={"retry-after": "3"})
        return tool_reply({"units": {"value": 12, "unit": "flats", "where": "p1", "confidence": 0.8}})

    out, _ = AnthropicReader(httpx.Client(transport=httpx.MockTransport(handler), base_url="https://a"), "k", sleep=waits.append).read(
        doc(), "strong", ["units"]
    )
    assert waits == [3.0] and out[0].value == 12
    bad = AnthropicReader(httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500)), base_url="https://a"), "k")
    assert bad.read(doc(), "fast", ["units"])[0] == []
