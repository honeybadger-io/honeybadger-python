from six.moves import range
from six.moves import zip
from contextlib import contextmanager
import os
import sys

from honeybadger.payload import (
    create_payload,
    error_payload,
    local_variables_payload,
    server_payload,
    MAX_CAUSE_DEPTH,
)
from honeybadger.config import Configuration

from mock import patch
import pytest

# TODO: figure out how to run Django tests?


@contextmanager
def mock_traceback(method="traceback.extract_stack", line_no=5):
    with patch(method) as traceback_mock:
        path = os.path.dirname(__file__)
        tb_data = []
        for i in range(1, 3):
            tb_data.append(
                (
                    os.path.join(path, "file_{}.py".format(i)),
                    line_no * i,
                    "method_{}".format(i),
                )
            )

            tb_data.append(("/fake/path/fake_file.py", 15, "fake_method"))
            tb_data.append(
                (os.path.join(path, "payload_fixture.txt"), line_no, "fixture_method")
            )

        traceback_mock.return_value = tb_data
        yield traceback_mock


def test_error_payload_project_root_replacement():
    with mock_traceback() as traceback_mock:
        config = Configuration(project_root=os.path.dirname(__file__))
        payload = error_payload(
            dict(error_class="Exception", error_message="Test"), None, config
        )

        assert traceback_mock.call_count == 1
        assert payload["backtrace"][0]["file"].startswith("[PROJECT_ROOT]")
        assert payload["backtrace"][1]["file"] == "/fake/path/fake_file.py"


def test_error_payload_project_root_slash_is_not_replaced():
    with mock_traceback() as traceback_mock:
        config = Configuration(project_root="/")
        payload = error_payload(
            dict(error_class="Exception", error_message="Test"), None, config
        )

        assert traceback_mock.call_count == 1
        assert "[PROJECT_ROOT]" not in payload["backtrace"][0]["file"]
        assert payload["backtrace"][1]["file"] == "/fake/path/fake_file.py"


def test_error_payload_project_root_only_matches_prefix():
    with patch("traceback.extract_stack") as traceback_mock:
        traceback_mock.return_value = [
            ("/var/app/lib/var/app/foo.py", 1, "method_1"),
            ("/elsewhere/var/app/foo.py", 2, "method_2"),
        ]
        config = Configuration(project_root="/var/app")
        payload = error_payload(
            dict(error_class="Exception", error_message="Test"), None, config
        )

        # Only the prefix should be replaced, not the embedded "/var/app"
        assert payload["backtrace"][1]["file"] == "[PROJECT_ROOT]/lib/var/app/foo.py"
        # A path that doesn't start with project_root is unchanged
        assert payload["backtrace"][0]["file"] == "/elsewhere/var/app/foo.py"


def test_error_payload_project_root_trailing_separator():
    with patch("traceback.extract_stack") as traceback_mock:
        traceback_mock.return_value = [("/var/app/foo.py", 1, "method_1")]
        config = Configuration(project_root="/var/app/")
        payload = error_payload(
            dict(error_class="Exception", error_message="Test"), None, config
        )

        assert payload["backtrace"][0]["file"] == "[PROJECT_ROOT]/foo.py"


def test_error_payload_project_root_windows_alt_separator(monkeypatch):
    # Simulate Windows: os.sep is "\\", os.altsep is "/". A root configured
    # with forward slashes should still match a backslash-style filename
    # (and vice versa).
    monkeypatch.setattr(os, "sep", "\\")
    monkeypatch.setattr(os, "altsep", "/")
    with patch("traceback.extract_stack") as traceback_mock:
        traceback_mock.return_value = [
            ("C:\\app\\foo.py", 1, "method_1"),
            ("C:/app/bar.py", 2, "method_2"),
        ]
        config = Configuration(project_root="C:/app/")
        payload = error_payload(
            dict(error_class="Exception", error_message="Test"), None, config
        )

        assert payload["backtrace"][0]["file"] == "[PROJECT_ROOT]\\bar.py"
        assert payload["backtrace"][1]["file"] == "[PROJECT_ROOT]\\foo.py"


def test_error_payload_source_line_top_of_file():
    with mock_traceback(line_no=1) as traceback_mock:
        config = Configuration()
        payload = error_payload(
            dict(error_class="Exception", error_message="Test"), None, config
        )
        expected = dict(zip(range(1, 5), ["Line {}\n".format(x) for x in range(1, 5)]))
        assert traceback_mock.call_count == 1
        assert payload["backtrace"][0]["source"] == expected


def test_error_payload_source_line_bottom_of_file():
    with mock_traceback(line_no=10) as traceback_mock:
        config = Configuration()
        payload = error_payload(
            dict(error_class="Exception", error_message="Test"), None, config
        )
        expected = dict(
            zip(range(7, 11), ["Line {}\n".format(x) for x in range(7, 11)])
        )
        assert traceback_mock.call_count == 1
        assert payload["backtrace"][0]["source"] == expected


def test_error_payload_source_line_midfile():
    with mock_traceback(line_no=5) as traceback_mock:
        config = Configuration()
        payload = error_payload(
            dict(error_class="Exception", error_message="Test"), None, config
        )
        expected = dict(zip(range(2, 9), ["Line {}\n".format(x) for x in range(2, 9)]))
        assert traceback_mock.call_count == 1
        assert payload["backtrace"][0]["source"] == expected


@patch("os.path.isfile", return_value=False)
def test_error_payload_source_missing_file(_isfile):
    with mock_traceback(line_no=5) as traceback_mock:
        config = Configuration()
        payload = error_payload(
            dict(error_class="Exception", error_message="Test"), None, config
        )
        assert payload["backtrace"][0]["source"] == {}


def test_payload_with_no_exception_cause():
    with mock_traceback() as traceback_mock:
        config = Configuration()
        exception = Exception("Test")

        payload = error_payload(exc_traceback=None, exception=exception, config=config)
        assert len(payload["causes"]) == 0


def test_payload_captures_exception_cause():
    with mock_traceback() as traceback_mock:
        config = Configuration()
        exception = Exception("Test")
        exception.__cause__ = Exception("Exception cause")

        payload = error_payload(exc_traceback=None, exception=exception, config=config)
        assert len(payload["causes"]) == 1


def test_payload_captures_short_exception_cause_chain():
    with mock_traceback() as traceback_mock:
        config = Configuration()
        exception = Exception("Inner test")
        innerException = Exception("Inner exception")
        innerException.__cause__ = Exception("Inner cause")
        exception.__cause__ = innerException

        payload = error_payload(exc_traceback=None, exception=exception, config=config)
        assert len(payload["causes"]) == 2


def test_payload_captures_circular_exception_cause_chain():
    with mock_traceback() as traceback_mock:
        config = Configuration()
        exceptionA = Exception("A")
        exceptionB = Exception("B")
        exceptionA.__cause__ = exceptionB
        exceptionB.__cause__ = exceptionA

        payload = error_payload(exc_traceback=None, exception=exceptionA, config=config)
        assert len(payload["causes"]) == MAX_CAUSE_DEPTH + 1
        assert (
            payload["causes"][-1]["message"]
            == f"Exception cause chain truncated after {MAX_CAUSE_DEPTH} levels. Possible circular reference."
        )


def test_payload_captures_deep_exception_cause_chain():
    with mock_traceback() as traceback_mock:
        config = Configuration()
        root = Exception("root")
        current = root
        for i in range(MAX_CAUSE_DEPTH * 2):
            e = Exception(i)
            e.__cause__ = current
            current = e

        payload = error_payload(exc_traceback=None, exception=current, config=config)
        assert len(payload["causes"]) == MAX_CAUSE_DEPTH + 1
        assert (
            payload["causes"][-1]["message"]
            == f"Exception cause chain truncated after {MAX_CAUSE_DEPTH} levels. Possible circular reference."
        )


def test_error_payload_with_nested_exception():
    with mock_traceback() as traceback_mock:
        config = Configuration()
        exception = Exception("Test")
        exception_cause = Exception("Exception cause")
        exception_cause.__cause__ = Exception("Nested")
        exception.__cause__ = exception_cause
        payload = error_payload(exc_traceback=None, exception=exception, config=config)
        assert len(payload["causes"]) == 2


def test_error_payload_with_fingerprint():
    config = Configuration()
    exception = Exception("Test")
    payload = error_payload(
        exception, exc_traceback=None, config=config, fingerprint="a fingerprint"
    )
    assert payload["fingerprint"] == "a fingerprint"


def test_error_payload_with_fingerprint_as_type():
    config = Configuration()
    exception = Exception("Test")
    payload = error_payload(
        exception, exc_traceback=None, config=config, fingerprint={"a": 1, "b": 2}
    )
    assert payload["fingerprint"] == "{'a': 1, 'b': 2}"


def test_error_payload_without_fingerprint():
    config = Configuration()
    exception = Exception("Test")
    payload = error_payload(exception, exc_traceback=None, config=config)
    assert payload.get("fingerprint") == None


def test_server_payload():
    config = Configuration(
        project_root=os.path.dirname(__file__),
        environment="test",
        hostname="test.local",
    )
    payload = server_payload(config)

    assert payload["project_root"] == os.path.dirname(__file__)
    assert payload["environment_name"] == "test"
    assert payload["hostname"] == "test.local"
    assert payload["pid"] == os.getpid()
    assert type(payload["stats"]["mem"]["total"]) == float
    assert type(payload["stats"]["mem"]["free"]) == float


def test_psutil_is_optional():
    config = Configuration()

    with patch.dict(sys.modules, {"psutil": None}):
        payload = server_payload(config)
        assert payload["stats"] == {}


def test_create_payload_without_local_variables():
    config = Configuration()
    exception = Exception("Test")
    payload = create_payload(exception, config=config)
    assert payload["request"].get("local_variables") == None


def payload_with_locals(function):
    config = Configuration(report_local_variables=True)
    try:
        function()
    except Exception as exception:
        return create_payload(exception, config=config)


def test_create_payload_with_local_variables():
    def function():
        test_local_variable = {"test": "var"}
        raise Exception("Test")

    payload = payload_with_locals(function)

    assert payload["request"]["local_variables"] == {
        "test_local_variable": {"test": "var"}
    }


def test_create_payload_filters_local_variables():
    def function():
        password = "secret"
        user = {"name": "ann", "password": "secret"}
        users = [{"password": "secret"}, ({"password": "secret"},)]
        raise Exception("Test")

    payload = payload_with_locals(function)

    assert payload["request"]["local_variables"] == {
        "password": "[FILTERED]",
        "user": {"name": "ann", "password": "[FILTERED]"},
        "users": [{"password": "[FILTERED]"}, ({"password": "[FILTERED]"},)],
    }


def test_create_payload_does_not_change_local_variables():
    user = {"name": "ann", "login": {"password": "secret"}}

    def function():
        local_user = user
        raise Exception("Test")

    payload_with_locals(function)

    assert user == {"name": "ann", "login": {"password": "secret"}}


def test_create_payload_with_local_variable_that_is_nested_too_deeply():
    def function():
        deep = current = {"password": "secret"}
        for _ in range(sys.getrecursionlimit()):
            current["nested"] = current = {}
        other = 1
        raise Exception("Test")

    payload = payload_with_locals(function)

    # The variable is level 0, so the dict at level 20 is replaced.
    expected = "[DEPTH]"
    for _ in range(19):
        expected = {"nested": expected}
    assert payload["request"]["local_variables"] == {
        "deep": {"password": "[FILTERED]", "nested": expected},
        "current": {},
        "other": 1,
        "_": sys.getrecursionlimit() - 1,
    }


def test_create_payload_with_local_variable_that_cannot_be_copied():
    def function():
        secret = {"password": "secret"}
        raise Exception("Test")

    with patch("honeybadger.payload.filtered_copy", side_effect=RecursionError):
        payload = payload_with_locals(function)

    assert payload["request"]["local_variables"] == {"secret": "[UNSERIALIZABLE]"}


def test_local_variables_payload_drops_names_that_are_not_strings():
    f_locals = {("a", "b"): 1, "ok": 2}
    assert local_variables_payload(f_locals, []) == {"ok": 2}


def test_create_payload_with_correlation_context():
    config = Configuration()
    exception = Exception("Test")
    request_id = "12345"
    payload = create_payload(
        exception, config=config, correlation_context={"request_id": request_id}
    )
    assert payload["correlation_context"]["request_id"] == request_id


def test_create_payload_falls_back_to_exception_traceback():
    config = Configuration()

    exc = ValueError("traceback fallback test")
    try:
        raise exc
    except ValueError:
        pass

    # Outside except block: sys.exc_info() is empty, exc_traceback is None,
    # so create_payload should fall back to exc.__traceback__.
    payload = create_payload(exc, exc_traceback=None, config=config)
    backtrace = payload["error"]["backtrace"]
    assert len(backtrace) > 0
    assert any("test_payload" in frame["file"] for frame in backtrace)
