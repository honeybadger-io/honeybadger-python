import copy

import pytest
import threading
from unittest.mock import patch

from honeybadger.config import Configuration
from honeybadger.contrib.asgi import ASGIHoneybadger
from honeybadger.contrib.aws_lambda import AWSLambdaPlugin
from honeybadger.notice import Notice
from honeybadger.plugins import PluginManager


def test_notice_initialization_with_exception():
    # Test with exception
    exception = Exception("Test exception")
    notice = Notice(exception=exception)
    assert notice.exception == exception
    assert notice.error_class is None
    assert notice.error_message is None


def test_notice_initialization_with_error_class_and_error_message():
    # Test with error_class and error_message
    notice = Notice(error_class="TestError", error_message="Test message")
    assert notice.exception == {
        "error_class": "TestError",
        "error_message": "Test message",
    }
    assert notice.error_class == "TestError"
    assert notice.error_message == "Test message"


def test_notice_initialization_with_exception_and_error_message():
    # Test with exception and error_message
    exception = Exception("Test exception")
    notice = Notice(exception=exception, error_message="Test message")
    assert notice.exception == exception
    assert notice.context["error_message"] == "Test message"


def test_notice_excluded_exception():
    config = Configuration(excluded_exceptions=["TestError", "Exception"])

    # Test with excluded exception
    notice = Notice(
        error_class="TestError", error_message="Test message", config=config
    )
    assert notice.excluded_exception() is True

    # Test with non-excluded exception
    notice = Notice(
        error_class="NonExcludedError", error_message="Test message", config=config
    )
    assert notice.excluded_exception() is False

    # Test with exception
    notice = Notice(exception=Exception("Test exception"), config=config)
    assert notice.excluded_exception() is True


def test_notice_payload():
    config = Configuration()

    # Test with exception
    notice = Notice(exception=Exception("Test exception"), config=config)
    payload = notice.payload
    assert payload["error"]["class"] == "Exception"
    assert payload["error"]["message"] == "Test exception"

    # Test with error_class and error_message
    notice = Notice(
        error_class="TestError", error_message="Test message", config=config
    )
    payload = notice.payload
    assert payload["error"]["class"] == "TestError"
    assert payload["error"]["message"] == "Test message"


def test_notice_with_tags():
    config = Configuration()

    notice = Notice(
        error_class="TestError",
        error_message="Test message",
        tags="tag1, tag2",
        config=config,
    )
    payload = notice.payload
    assert "tag1" in payload["error"]["tags"]
    assert "tag2" in payload["error"]["tags"]


def test_notice_with_multiple_tags():
    config = Configuration()

    notice = Notice(
        error_class="TestError",
        error_message="Test message",
        tags=["tag1, tag2", "tag3"],
        config=config,
    )
    payload = notice.payload
    assert "tag1" in payload["error"]["tags"]
    assert "tag2" in payload["error"]["tags"]
    assert "tag3" in payload["error"]["tags"]


def test_notice_with_request_id():
    config = Configuration()

    notice = Notice(
        error_class="TestError",
        error_message="Test message",
        request_id="12345",
        config=config,
    )
    payload = notice.payload
    assert payload["correlation_context"]["request_id"] == "12345"


@pytest.mark.parametrize("plugin_class", [ASGIHoneybadger, AWSLambdaPlugin])
@pytest.mark.parametrize("context", [{}, {"asgi": True, "email": "ann@example.com"}])
def test_context_and_tag_edits_after_payload_is_built(plugin_class, context):
    # Skip __init__, which registers the plugin globally.
    plugin = plugin_class.__new__(plugin_class)
    plugin.name = "test"
    plugin.supports = lambda config, context: True
    manager = PluginManager()
    manager.register(plugin)
    user = {"name": "ann", "password": "secret"}

    with patch("honeybadger.payload.default_plugin_manager", manager):
        notice = Notice(
            error_class="TestError",
            context={**context, "user": user} if context else {},
            tags=["one"],
            config=Configuration(),
        )
        held_context = notice.context
        payload = notice.payload

    held_context.pop("email", None)
    notice.context["release"] = "x"
    notice.tags.append("two")

    sent = payload["request"]["context"]
    assert "email" not in sent
    assert sent["release"] == "x"
    assert payload["error"]["tags"] == ["one", "two"]
    if context:
        notice.context["user"]["plan"] = "pro"
        assert sent["user"] == {
            "name": "ann",
            "password": "[FILTERED]",
            "plan": "pro",
        }
    assert user == {"name": "ann", "password": "secret"}


def test_notice_does_not_change_the_callers_context():
    context = {"email": "ann@example.com"}
    notice = Notice(
        error_class="TestError",
        error_message="Test message",
        context=context,
        config=Configuration(),
    )
    notice.context.pop("email")
    assert context == {"email": "ann@example.com"}


def test_payload_when_params_filters_match_payload_keys():
    plugin = ASGIHoneybadger.__new__(ASGIHoneybadger)
    plugin.name = "test"
    plugin.supports = lambda config, context: True
    manager = PluginManager()
    manager.register(plugin)

    with patch("honeybadger.payload.default_plugin_manager", manager), patch(
        "honeybadger.honeybadger.config",
        Configuration(params_filters=["request", "error"]),
    ):
        payload = Notice(
            error_class="TestError", context={"a": 1}, config=Configuration()
        ).payload

    assert payload["request"] == "[FILTERED]"
    assert payload["error"] == "[FILTERED]"


def test_edits_through_nested_references_taken_before_payload_is_built():
    plugin = AWSLambdaPlugin.__new__(AWSLambdaPlugin)
    plugin.name = "test"
    plugin.supports = lambda config, context: True
    manager = PluginManager()
    manager.register(plugin)
    context = {
        "user": {"email": "ann@example.com", "password": "secret"},
        "users": [{"email": "bob@example.com"}],
        "pair": ({"email": "cat@example.com"},),
    }
    original = copy.deepcopy(context)

    with patch("honeybadger.payload.default_plugin_manager", manager):
        notice = Notice(error_class="E", context=context, config=Configuration())
        user = notice.context["user"]
        listed = notice.context["users"][0]
        paired = notice.context["pair"][0]
        payload = notice.payload

    for held in (user, listed, paired):
        held.pop("email")

    assert payload["request"]["context"] == {
        "user": {"password": "[FILTERED]"},
        "users": [{}],
        "pair": ({},),
    }
    assert context == original
