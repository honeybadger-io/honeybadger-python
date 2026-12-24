import time
from unittest.mock import patch

from collections import ChainMap, UserDict, defaultdict
from collections.abc import Mapping
from types import MappingProxyType

from honeybadger.utils import (
    filter_dict,
    filter_env_vars,
    filtered_copy,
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


def test_ignores_dict_with_tuple_key():
    data = {("foo", "bar"): "baz", "key": "value"}
    expected = {"key": "value"}
    filter_keys = ["foo"]
    assert filter_dict(data, filter_keys) == expected


def test_filtered_copy_filters_at_every_depth():
    data = {"a": [{"password": "x"}, ({"password": "y"},)], "b": {"password": "z"}}
    expected = {
        "a": [{"password": "[FILTERED]"}, ({"password": "[FILTERED]"},)],
        "b": {"password": "[FILTERED]"},
    }
    assert filtered_copy(data, ["password"]) == expected


def nested(levels, value):
    """value inside `levels` lists, so that value is at nesting level `levels`."""
    for _ in range(levels):
        value = [value]
    return value


def test_filtered_copy_copies_data_nested_19_levels():
    data = nested(19, {"a": 1, "b": "text"})

    assert filtered_copy(data, []) == data


def test_filtered_copy_replaces_a_container_at_level_20():
    for container in ({"a": 1}, [1], (1,)):
        data = nested(20, container)

        assert filtered_copy(data, []) == nested(20, "[DEPTH]")

    assert filtered_copy(nested(500, 1), []) == nested(20, "[DEPTH]")
    # A value that is not a container is not replaced.
    assert filtered_copy(nested(20, "text"), []) == nested(20, "text")


def test_filtered_copy_filters_a_key_above_the_depth_limit():
    data = nested(19, {"password": {"a": 1}, "deep": {"password": "secret"}})

    assert filtered_copy(data, ["password"]) == nested(
        19, {"password": "[FILTERED]", "deep": "[DEPTH]"}
    )


def test_filtered_copy_does_not_change_data():
    data = {"nested": {"password": "x"}, "list": [{"password": "y"}]}
    filtered_copy(data, ["password"])
    assert data == {"nested": {"password": "x"}, "list": [{"password": "y"}]}


def test_filtered_copy_filters_mapping_wrappers():
    expected = {"password": "[FILTERED]", "a": 1}
    for mapping in (
        ChainMap({"password": "x"}, {"a": 1}),
        UserDict({"password": "x", "a": 1}),
        MappingProxyType({"password": "x", "a": 1}),
    ):
        assert filtered_copy({"m": mapping}, ["password"]) == {"m": expected}


class UnreadableMapping(Mapping):
    def __getitem__(self, key):
        raise AssertionError("must not be read")

    def __iter__(self):
        raise AssertionError("must not be read")

    def __len__(self):
        raise AssertionError("must not be read")


def test_filtered_copy_does_not_read_other_mappings():
    mapping = UnreadableMapping()
    assert filtered_copy({"m": mapping}, [])["m"] is mapping


def test_filtered_copy_does_not_add_keys_to_a_defaultdict_in_a_chain_map():
    first = defaultdict(list)
    data = {"m": ChainMap(first, {"mode": "prod"})}
    assert filtered_copy(data, []) == {"m": {"mode": "prod"}}
    assert first == {}


def test_filtered_copy_reads_chain_map_layers_as_chain_map_does():
    inner = ChainMap(defaultdict(list), UserDict({"b": "inner", "c": "inner"}))
    chain = ChainMap({"a": "first"}, MappingProxyType({"a": "x", "b": "second"}), inner)
    copy = filtered_copy(chain, [])
    assert copy == {"a": "first", "b": "second", "c": "inner"}
    assert list(copy) == ["b", "c", "a"] == list(chain)


def test_filtered_copy_does_not_read_other_mappings_in_a_chain_map():
    chain = ChainMap({"a": 1}, UnreadableMapping(), ["not a mapping"])
    assert filtered_copy({"m": chain}, []) == {"m": {"a": 1}}


def test_filtered_copy_does_not_read_filtered_values():
    data = {"password": UserDict({"a": UnreadableMapping()})}
    data["password"].items = None
    assert filtered_copy(data, ["password"]) == {"password": "[FILTERED]"}


def test_filtered_copy_drops_keys_json_does_not_support():
    data = {("a", "b"): 1, frozenset(): 2, "ok": 3, 4: 5, None: 6}
    assert filtered_copy(data, []) == {"ok": 3, 4: 5, None: 6}


def test_filtered_copy_marks_containers_that_contain_themselves():
    data = {"password": "x", "list": []}
    data["self"] = data
    data["list"].append(data["list"])
    assert filtered_copy(data, ["password"]) == {
        "password": "[FILTERED]",
        "list": ["[REPEATED]"],
        "self": "[REPEATED]",
    }


def test_filtered_copy_copies_a_container_only_once():
    shared = {"password": "x", "a": 1}
    row = [0, 0]
    data = {"a": shared, "b": [shared], "matrix": [row, row, row]}
    assert filtered_copy(data, ["password"]) == {
        "a": {"password": "[FILTERED]", "a": 1},
        "b": ["[REPEATED]"],
        "matrix": [[0, 0], "[REPEATED]", "[REPEATED]"],
    }


def test_filtered_copy_does_not_mark_empty_containers():
    data = {"a": ((), ()), "b": (), "c": [{}, []]}
    assert filtered_copy(data, []) == data


class Unreadable:
    @property  # type: ignore[misc]
    def __class__(self):
        raise AssertionError("must not be read")


def test_filtered_copy_does_not_inspect_filtered_values():
    data = {"password": Unreadable(), "a": 1}
    assert filtered_copy(data, ["password"]) == {"password": "[FILTERED]", "a": 1}


def test_filtered_copy_does_not_evaluate_lazy_values():
    lazy = Unreadable()
    copy = filtered_copy({"a": lazy, "b": [lazy]}, ["password"])
    assert copy["a"] is lazy
    assert copy["b"][0] is lazy


def test_filtered_copy_does_not_evaluate_lazy_keys():
    assert filtered_copy({"a": {Unreadable(): 1, "b": 2}}, []) == {"a": {"b": 2}}


def test_filtered_copy_does_not_grow_when_containers_share_each_other():
    nodes = [[] for _ in range(30)]
    for node in nodes:
        node.extend(peer for peer in nodes if peer is not node)

    def count(value):
        return 1 + sum(count(item) for item in value if isinstance(item, list))

    assert count(filtered_copy(nodes, [])) == 31

    # Under the depth limit, so only "[REPEATED]" keeps the copy small.
    tree = ("leaf",)
    for _ in range(15):
        tree = (tree, tree)
    copy = filtered_copy(tree, [])
    for _ in range(15):
        assert copy[1] == "[REPEATED]"
        copy = copy[0]
    assert copy == ("leaf",)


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
