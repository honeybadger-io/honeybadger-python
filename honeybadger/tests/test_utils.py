import gc
import json
import time
import weakref
from collections import ChainMap, UserDict
from types import MappingProxyType
from unittest.mock import patch

from honeybadger.utils import (
    MAX_REPEATED_ITEMS,
    filter_dict,
    filter_env_vars,
    get_duration,
    sanitize_request_id,
)


def test_filter_dict():
    data = {"foo": "bar", "bar": "baz"}
    expected = {"foo": "[FILTERED]", "bar": "baz"}
    filter_keys = ["foo"]
    assert filter_dict(data, filter_keys) == expected


def test_filter_dict_with_nested_dict():
    data = {"foo": "bar", "bar": "baz", "nested": {"password": "helloworld"}}
    expected = {"foo": "bar", "bar": "baz", "nested": {"password": "[FILTERED]"}}
    filter_keys = ["password"]
    assert filter_dict(data, filter_keys) == expected


def test_filter_dict_does_not_mutate_input():
    data = {"password": "x", "nested": {"password": "y"}, "obj": object()}
    original_nested = data["nested"]
    filtered = filter_dict(data, ["password"])
    assert filtered["password"] == "[FILTERED]"
    assert filtered["nested"] == {"password": "[FILTERED]"}
    assert filtered["obj"] is data["obj"]
    assert data["password"] == "x"
    assert data["nested"] is original_nested
    assert original_nested == {"password": "y"}


def test_filter_dict_handles_cycles_and_repeated_references():
    items = [{"password": "secret"}]
    items.append((items,))
    data = {"first": items, "second": items}
    filtered = filter_dict(data, ["password"])
    expected = [{"password": "[FILTERED]"}, ("[CIRCULAR]",)]
    assert filtered == {"first": expected, "second": expected}
    assert items[0]["password"] == "secret"
    assert items[1][0] is items


def test_ignores_dict_with_tuple_key():
    data = {("foo", "bar"): "baz", "key": "value"}
    expected = {"key": "value"}
    filter_keys = ["foo"]
    assert filter_dict(data, filter_keys) == expected


def test_filter_env_vars_with_http_prefix():
    data = {
        "HTTP_HOST": "example.com",
        "HTTP_USER_AGENT": "Mozilla",
        "PATH": "/usr/bin",
        "TERM": "xterm",
    }
    expected = {"HTTP_HOST": "example.com", "HTTP_USER_AGENT": "Mozilla"}
    assert filter_env_vars(data) == expected


def test_filter_env_vars_with_cgi_allowlist():
    data = {
        "CONTENT_LENGTH": "256",
        "REMOTE_ADDR": "127.0.0.1",
        "SERVER_NAME": "localhost",
        "DATABASE_URL": "postgres://localhost",
        "AWS_SECRET_KEY": "secret123",
    }
    expected = {
        "CONTENT_LENGTH": "256",
        "REMOTE_ADDR": "127.0.0.1",
        "SERVER_NAME": "localhost",
    }
    assert filter_env_vars(data) == expected


def test_filter_env_vars_with_mixed_vars():
    data = {
        "HTTP_HOST": "example.com",
        "CONTENT_LENGTH": "256",
        "AWS_SECRET_KEY": "secret123",
        "DATABASE_URL": "postgres://localhost",
        "PATH": "/usr/bin",
    }
    expected = {"HTTP_HOST": "example.com", "CONTENT_LENGTH": "256"}
    assert filter_env_vars(data) == expected


def test_filter_env_vars_with_non_dict():
    assert filter_env_vars(None) is None
    assert filter_env_vars([]) == []
    assert filter_env_vars("string") == "string"


def test_filter_env_vars_empty_dict():
    assert filter_env_vars({}) == {}


def test_get_duration_returns_milliseconds():
    start = time.monotonic()
    time.sleep(0.05)
    duration = get_duration(start)
    assert isinstance(duration, float)
    assert 30 <= duration <= 200


def test_get_duration_returns_none_for_none():
    assert get_duration(None) is None


def test_get_duration_uses_monotonic():
    with patch("honeybadger.utils.time") as mock_time:
        mock_time.monotonic.return_value = 1000.150
        result = get_duration(1000.050)
        mock_time.monotonic.assert_called_once()
        assert result == 100.0


def test_sanitize_request_id():
    assert sanitize_request_id("abc123-def456") == "abc123-def456"
    assert sanitize_request_id("abc_123@def#456") == "abc123def456"
    assert sanitize_request_id("a" * 300) == "a" * 255
    assert sanitize_request_id("  abc123  ") == "abc123"
    assert sanitize_request_id("@#$%^&*()") is None
    assert sanitize_request_id(None) is None
    assert sanitize_request_id("") is None
    assert sanitize_request_id("   ") is None


def test_filter_dict_is_bounded_for_densely_linked_data():
    # Small enough to finish, and fail, if the limit is ever removed.
    nodes = [{"id": i, "password": "secret"} for i in range(8)]
    for node in nodes:
        node["peers"] = [peer for peer in nodes if peer is not node]

    with patch("honeybadger.utils.MAX_REPEATED_ITEMS", 100):
        serialized = json.dumps(filter_dict({"nodes": nodes}, ["password"]))

    assert "secret" not in serialized
    assert "[TRUNCATED]" in serialized
    assert serialized.count('"id"') <= 100


def test_filter_dict_does_not_keep_app_data_alive():
    class Secret:
        pass

    secret = Secret()
    ref = weakref.ref(secret)
    data = {"nested": {"password": secret}}
    gc.disable()
    try:
        filter_dict(data, ["password"])
        del data, secret
        assert ref() is None
    finally:
        gc.enable()


def test_filter_dict_does_not_truncate_large_data_without_repeats():
    data = {"rows": [{"id": i} for i in range(MAX_REPEATED_ITEMS + 1)]}
    assert filter_dict(data, ["password"]) == data


def test_filter_dict_limits_repeated_text():
    text = "A" * 1000
    binary = text.encode()
    for leaf in ([text], {"": text}, {text: 1}, [binary], [bytearray(binary)]):
        data = {"leaves": [leaf] * 100}
        with patch("honeybadger.utils.MAX_REPEATED_TEXT", 10_000):
            leaves = filter_dict(data, ["password"])["leaves"]
        # The first one is not a repeat.
        assert leaves == [leaf] * 11 + ["[TRUNCATED]"] * 89


def test_filter_dict_does_not_count_filtered_text_as_repeated():
    account = {"id": 42, "password": "x" * 1000, ("a", "b"): "x" * 1000}
    with patch("honeybadger.utils.MAX_REPEATED_TEXT", 10_000):
        filtered = filter_dict({"rows": [account] * 100}, ["password"])
    assert filtered["rows"] == [{"id": 42, "password": "[FILTERED]"}] * 100


def test_filter_dict_copies_mapping_wrappers():
    inner = {"password": "x", "a": 1}
    for wrapper in (ChainMap({}, inner), UserDict(inner), MappingProxyType(inner)):
        filtered = filter_dict({"nested": [wrapper]}, ["password"])
        assert filtered == {"nested": [{"password": "[FILTERED]", "a": 1}]}
        assert type(filtered["nested"][0]) is dict
    assert inner == {"password": "x", "a": 1}


def test_filter_dict_keeps_ordinary_shared_data():
    rows = [{"id": i, "a": 1, "b": 2, "c": 3, "d": 4} for i in range(600)]
    data = {"rows": rows, "by_id": {row["id"]: row for row in rows}}
    assert filter_dict(data, ["password"]) == data


def test_filter_dict_limits_depth():
    chain = None
    for i in range(5000):
        chain = (i, {"password": "secret", "next": chain})

    filtered = filter_dict({"chain": chain, "other": 1}, ["password"])

    assert filtered["other"] == 1
    assert filtered["chain"][0] == 4999
    serialized = json.dumps(filtered)
    assert "secret" not in serialized
    assert "[DEPTH]" in serialized


def test_filter_dict_tolerates_dict_growing_while_it_is_copied():
    data = {"cache": {"a": 1}}

    class GrowingKey(str):
        # Stands in for another thread that writes to the dict mid-copy.
        __hash__ = str.__hash__

        def __eq__(self, other):
            data["cache"]["added"] = 2
            return str.__eq__(self, other)

    data["cache"] = {GrowingKey("k"): 1, "b": 2}
    filtered = filter_dict(data, ["password"])
    assert filtered["cache"]["b"] == 2
