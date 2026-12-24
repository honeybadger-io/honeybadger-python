import copy
import json
import logging
import sys

import pytest
from mock import MagicMock, patch

from honeybadger import Honeybadger
from honeybadger.contrib.logger import HoneybadgerHandler
from honeybadger.notice_json import (
    MAX_NOTICE_BYTES,
    MAX_STRING_LENGTH,
    encode_notice,
)
from honeybadger.utils import StringReprJSONEncoder

from .utils import mock_urlopen

TRUNCATED_PART = {"[TRUNCATED]": "This was removed because the notice was too large."}
SOURCE = {str(n): "    line of source code %d\n" % n for n in range(1, 8)}


def frames(count, source=SOURCE, file="/app/models/user.py"):
    return [
        {"number": n, "file": file, "method": "method_%d" % n, "source": dict(source)}
        for n in range(count)
    ]


def make_payload(**request):
    return {
        "notifier": {"name": "Honeybadger for Python", "url": "u", "version": "1"},
        "error": {
            "token": "abc",
            "class": "ValueError",
            "message": "Test.",
            "backtrace": frames(3),
            "causes": [],
            "tags": [],
        },
        "server": {"project_root": "/app", "pid": 1, "stats": {}},
        "request": {"context": {}, "local_variables": None, **request},
    }


def big(size):
    """A dict of about `size` bytes in JSON, with no long string in it."""
    return {"key_%d" % n: "x" * 990 for n in range(size // 1000)}


def encode(payload):
    body = encode_notice(payload)
    assert isinstance(body, bytes)
    return body, json.loads(body.decode("utf-8"))


class CountsRepr:
    def __init__(self):
        self.count = 0

    def __repr__(self):
        self.count += 1
        return "<CountsRepr>"


# A notice under the limit


def test_a_normal_notice_is_sent_unchanged(caplog):
    payload = make_payload(context={"user_id": 1, "obj": object}, params={"q": "a"})

    with caplog.at_level(logging.WARNING):
        body = encode_notice(payload)

    assert body == json.dumps(payload, cls=StringReprJSONEncoder).encode("utf-8")
    assert caplog.records == []


def test_a_notice_just_under_the_limit_is_sent_unchanged(caplog):
    payload = make_payload(context=big(200000), local_variables=big(50000))
    expected = json.dumps(payload).encode("utf-8")
    assert MAX_STRING_LENGTH < len(expected) <= MAX_NOTICE_BYTES

    with caplog.at_level(logging.WARNING):
        body = encode_notice(payload)

    assert body == expected
    assert caplog.records == []


@pytest.mark.parametrize("context_size", [0, 100000, 400000])
def test_repr_of_an_app_object_is_called_once(context_size):
    obj = CountsRepr()
    payload = make_payload(context=big(context_size), local_variables={"obj": obj})

    encode_notice(payload)

    assert obj.count == 1


# Long strings


def test_a_long_string_is_cut():
    payload = make_payload(context={"long": "a" * 70000, "short": "b" * 65536})

    body, sent = encode(payload)

    assert sent["request"]["context"]["long"] == "a" * 65536 + "[TRUNCATED]"
    assert sent["request"]["context"]["short"] == "b" * 65536
    assert len(body) <= MAX_NOTICE_BYTES


def test_a_long_repr_is_cut():
    class LongRepr:
        def __repr__(self):
            return "r" * 400000

    payload = make_payload(local_variables={"items": [{"obj": LongRepr()}]})

    body, sent = encode(payload)

    variable = sent["request"]["local_variables"]["items"][0]["obj"]
    assert variable == "r" * 65536 + "[TRUNCATED]"
    assert len(body) <= MAX_NOTICE_BYTES


def test_a_long_error_message_is_cut():
    payload = make_payload()
    payload["error"]["message"] = "m" * 300000

    body, sent = encode(payload)

    assert sent["error"]["message"] == "m" * 65536 + "[TRUNCATED]"
    assert len(body) <= MAX_NOTICE_BYTES


# The removal steps, in order


def test_local_variables_are_removed_first(caplog):
    payload = make_payload(
        local_variables=big(300000), context={"a": 1}, params={"q": "a"}
    )

    with caplog.at_level(logging.WARNING):
        body, sent = encode(payload)

    assert sent["request"]["local_variables"] == TRUNCATED_PART
    assert sent["request"]["context"] == {"a": 1}
    assert sent["request"]["params"] == {"q": "a"}
    assert sent["error"] == payload["error"]
    assert len(body) <= MAX_NOTICE_BYTES
    (record,) = caplog.records
    assert record.levelname == "WARNING"
    assert "local variables" in record.getMessage()
    assert "context" not in record.getMessage()


@pytest.mark.parametrize("part", ["params", "session", "context", "cgi_data"])
def test_request_data_is_removed_second(part, caplog):
    payload = make_payload(local_variables={"a": 1})
    payload["request"][part] = big(300000)

    with caplog.at_level(logging.WARNING):
        body, sent = encode(payload)

    assert sent["request"]["local_variables"] == TRUNCATED_PART
    assert sent["request"][part] == TRUNCATED_PART
    assert sent["request"].get("url") == payload["request"].get("url")
    assert sent["error"] == payload["error"]
    assert len(body) <= MAX_NOTICE_BYTES
    (record,) = caplog.records
    assert "local variables" in record.getMessage()
    assert "params, session, context and cgi_data" in record.getMessage()
    assert "source" not in record.getMessage()


def test_an_empty_request_part_is_left_as_it_is():
    payload = make_payload(context=big(300000), params={}, local_variables=None)

    _, sent = encode(payload)

    assert sent["request"]["local_variables"] is None
    assert sent["request"]["params"] == {}
    assert "session" not in sent["request"]


def test_source_code_is_removed_third(caplog):
    payload = make_payload(context={"a": 1})
    payload["error"]["backtrace"] = frames(800)
    payload["error"]["causes"] = [
        {"token": "t", "class": "KeyError", "message": "k", "backtrace": frames(800)},
        {"token": "t", "class": "HoneybadgerWarning", "message": "No backtrace."},
    ]

    with caplog.at_level(logging.WARNING):
        body, sent = encode(payload)

    assert sent["request"]["context"] == TRUNCATED_PART
    assert sent["error"]["backtrace"] == frames(800, source={})
    assert sent["error"]["causes"][0]["backtrace"] == frames(800, source={})
    assert sent["error"]["causes"][1] == payload["error"]["causes"][1]
    assert len(body) <= MAX_NOTICE_BYTES
    (record,) = caplog.records
    assert "source code" in record.getMessage()
    assert "frames" not in record.getMessage()


def test_middle_frames_are_removed_fourth(caplog):
    payload = make_payload()
    payload["error"]["backtrace"] = frames(3000)
    payload["error"]["causes"] = [
        {"token": "t", "class": "KeyError", "message": "k", "backtrace": frames(40)},
    ]

    with caplog.at_level(logging.WARNING):
        body, sent = encode(payload)

    all_frames = frames(3000, source={})
    marker = {"number": None, "file": "[TRUNCATED]", "method": "[TRUNCATED]"}
    assert sent["error"]["backtrace"] == all_frames[:25] + [marker] + all_frames[-25:]
    # A short backtrace keeps all of its frames.
    assert sent["error"]["causes"][0]["backtrace"] == frames(40, source={})
    assert sent["error"]["message"] == "Test."
    assert len(body) <= MAX_NOTICE_BYTES
    (record,) = caplog.records
    assert "middle frames" in record.getMessage()
    assert "1024" not in record.getMessage()


def test_strings_are_cut_shorter_as_the_last_step(caplog):
    # A message that each cause repeats: nothing else here can be removed.
    payload = make_payload(context={"a": 1})
    payload["error"]["message"] = "m" * 60000
    payload["error"]["causes"] = [
        {"token": "t", "class": "KeyError", "message": "m" * 60000, "backtrace": []}
        for _ in range(5)
    ]

    with caplog.at_level(logging.WARNING):
        body, sent = encode(payload)

    assert sent["error"]["message"] == "m" * 1024 + "[TRUNCATED]"
    assert sent["error"]["causes"][4]["message"] == "m" * 1024 + "[TRUNCATED]"
    assert sent["error"]["class"] == "ValueError"
    assert len(body) <= MAX_NOTICE_BYTES
    (record,) = caplog.records
    assert "1024" in record.getMessage()


def test_the_size_is_measured_in_bytes_not_characters():
    # 65,536 characters, so the string is not cut. But it is 786,432 bytes.
    payload = make_payload(context={"emoji": "\U0001f600" * 65536})

    body, sent = encode(payload)

    assert sent["request"]["context"] == TRUNCATED_PART
    assert len(body) <= MAX_NOTICE_BYTES


def test_a_notice_that_cannot_be_made_small_enough_is_still_returned(caplog):
    payload = make_payload()
    payload["details"] = big(300000)

    with caplog.at_level(logging.WARNING):
        body, sent = encode(payload)

    assert sent["details"] == payload["details"]
    (record,) = caplog.records
    assert "still" in record.getMessage()


def test_data_with_an_unexpected_shape_does_not_raise():
    payload = make_payload(context=big(300000))
    payload["error"]["backtrace"] = "not a list"
    payload["error"]["causes"] = [None, "text", {"backtrace": [None, "text"]}]

    encode(payload)

    payload["error"] = None
    encode(payload)

    payload["request"] = "not a dict"
    payload["details"] = big(300000)
    encode(payload)

    encode([big(300000)])
    encode("x" * 300000)


# Values that json.dumps cannot encode


@pytest.mark.skipif(sys.version_info < (3, 11), reason="No int digit limit")
def test_an_integer_that_is_too_large_to_encode_is_replaced():
    payload = make_payload(
        context={"huge": 10**5000, "user_id": 1},
        local_variables={"n": 10**5000, "items": [10**5000], "name": "alice"},
    )

    body, sent = encode(payload)

    assert sent["request"]["context"] == {"huge": "[UNSERIALIZABLE]", "user_id": 1}
    assert sent["request"]["local_variables"] == {
        "n": "[UNSERIALIZABLE]",
        "items": "[UNSERIALIZABLE]",
        "name": "alice",
    }
    assert sent["error"] == payload["error"]
    assert sent["server"] == payload["server"]


def test_a_dict_key_that_is_not_valid_in_json_is_dropped():
    payload = make_payload()
    payload["details"] = {"section": {("a", "b"): 1, "c": 2, 3: 4}}

    _, sent = encode(payload)

    assert sent["details"] == {"section": {"c": 2, "3": 4}}
    assert sent["error"] == payload["error"]


def test_a_circular_reference_is_replaced():
    loop = {"name": "loop"}
    loop["self"] = loop
    payload = make_payload()
    payload["details"] = {"loop": loop, "other": {"a": 1}}

    _, sent = encode(payload)

    assert sent["details"] == {
        "loop": {"name": "loop", "self": "[UNSERIALIZABLE]"},
        "other": {"a": 1},
    }
    assert sent["error"] == payload["error"]


def test_a_payload_that_is_not_a_dict_does_not_raise():
    loop = []
    loop.append(loop)

    _, sent = encode(loop)

    assert sent == "[UNSERIALIZABLE]"


def test_a_large_notice_with_a_value_that_cannot_be_encoded_is_cut_down():
    loop = []
    loop.append(loop)
    payload = make_payload(context={"loop": loop}, local_variables=big(300000))

    body, sent = encode(payload)

    assert sent["request"]["context"] == {"loop": "[UNSERIALIZABLE]"}
    assert sent["request"]["local_variables"] == TRUNCATED_PART
    assert len(body) <= MAX_NOTICE_BYTES


# Logging


@pytest.mark.parametrize("payload", [make_payload(context=big(300000)), [big(300000)]])
def test_logging_that_raises_does_not_stop_the_notice(payload):
    def raising_filter(record):
        raise RuntimeError("The log filter of the app failed.")

    logger = logging.getLogger("honeybadger.notice_json")
    logger.addFilter(raising_filter)
    try:
        body = encode_notice(payload)
    finally:
        logger.removeFilter(raising_filter)

    assert json.loads(body.decode("utf-8"))


def test_the_log_handler_does_not_report_the_size_warning():
    # A notice about the warning could be too large too, and warn again.
    handler = HoneybadgerHandler(api_key="aaa")
    handler.honeybadger.configure(force_sync=True, force_report_data=True)
    handler.setLevel(logging.WARNING)
    requests = []

    def respond(request):
        requests.append(request)
        return MagicMock(**{"getcode.return_value": 201})

    root = logging.getLogger()
    root.addHandler(handler)
    try:
        with patch("six.moves.urllib.request.urlopen", side_effect=respond):
            handler.honeybadger.notify(
                error_class="Exception", error_message="Test.", context=big(300000)
            )
    finally:
        root.removeHandler(handler)
        handler.honeybadger.shutdown()

    assert len(requests) == 1
    assert len(requests[0].data) <= MAX_NOTICE_BYTES


# The app's data


def test_the_payload_is_not_changed():
    payload = make_payload(
        context={"long": "a" * 70000, "huge": 10**5000, ("a", "b"): 1},
        local_variables=big(300000),
        params=big(300000),
    )
    payload["error"]["backtrace"] = frames(3000)
    request = payload["request"]
    before = copy.deepcopy(payload)

    encode_notice(payload)

    assert payload == before
    assert payload["request"] is request


# Through Honeybadger.notify


def sent_body(hb, **notify_kwargs):
    """Call hb.notify and return the bytes that were sent to the API."""
    sent = []

    with mock_urlopen(lambda request: sent.append(request.data)):
        hb.notify(**notify_kwargs)
    return sent[0]


def configured_honeybadger(**config):
    hb = Honeybadger()
    hb.configure(api_key="aaa", force_report_data=True, force_sync=True, **config)
    return hb


def recurse(n=0):
    return recurse(n + 1)


def recursion_error():
    limit = sys.getrecursionlimit()
    sys.setrecursionlimit(1100)
    try:
        recurse()
    except RecursionError as error:
        return error
    finally:
        sys.setrecursionlimit(limit)


def test_notify_sends_a_recursion_error_under_the_limit(caplog):
    hb = configured_honeybadger()
    error = recursion_error()

    # Without the cap, this notice is too large.
    payload = hb_payload(hb, error)
    assert len(payload["error"]["backtrace"]) > 900
    assert len(json.dumps(payload, cls=StringReprJSONEncoder)) > MAX_NOTICE_BYTES

    with caplog.at_level(logging.WARNING, logger="honeybadger"):
        body = sent_body(hb, exception=error)

    sent = json.loads(body.decode("utf-8"))
    assert len(body) <= MAX_NOTICE_BYTES
    assert sent["error"]["class"] == "RecursionError"
    assert sent["error"]["backtrace"][0]["method"] == "recurse"
    assert sent["error"]["backtrace"][-1]["method"] == "recursion_error"
    assert "source code" in caplog.text


def hb_payload(hb, error):
    from honeybadger.notice import Notice

    return Notice(exception=error, config=hb.config).payload


@pytest.mark.skipif(sys.version_info < (3, 11), reason="No int digit limit")
def test_notify_sends_a_notice_with_an_integer_that_is_too_large_to_encode():
    context = {"huge": 10**5000, "user_id": 1}

    body = sent_body(
        configured_honeybadger(),
        error_class="Exception",
        error_message="Test.",
        context=context,
    )

    sent = json.loads(body.decode("utf-8"))
    assert sent["request"]["context"] == {"huge": "[UNSERIALIZABLE]", "user_id": 1}
    assert sent["error"]["message"] == "Test."
    assert context == {"huge": 10**5000, "user_id": 1}


def test_notify_does_not_change_the_data_of_the_app():
    rows = [{"n": n, "text": "x" * 990} for n in range(400)]
    context = {"rows": rows, "long": "a" * 70000}
    before = copy.deepcopy(context)

    body = sent_body(
        configured_honeybadger(),
        error_class="Exception",
        error_message="Test.",
        context=context,
    )

    sent = json.loads(body.decode("utf-8"))
    assert len(body) <= MAX_NOTICE_BYTES
    assert sent["request"]["context"] == TRUNCATED_PART
    assert context == before
    assert context["rows"] is rows


def test_notify_sends_deeply_nested_data_under_the_limit():
    deep = 1
    for _ in range(990):
        deep = [deep]

    hb = configured_honeybadger()

    def notify(frames_below):
        # An app calls notify with many frames on the stack already.
        if frames_below:
            return notify(frames_below - 1)
        return sent_body(
            hb,
            error_class="Exception",
            error_message="Test.",
            context={"deep": deep, **big(300000)},
        )

    body = notify(200)

    sent = json.loads(body.decode("utf-8"))
    assert len(body) <= MAX_NOTICE_BYTES
    assert sent["request"]["context"] == TRUNCATED_PART
