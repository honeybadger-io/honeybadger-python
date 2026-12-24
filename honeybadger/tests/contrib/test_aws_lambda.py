import copy
import json
from collections import ChainMap, UserDict
from types import MappingProxyType
from unittest.mock import patch

import pytest
from werkzeug.datastructures import MultiDict

from honeybadger.config import Configuration
from honeybadger.contrib.aws_lambda import AWSLambdaPlugin
from honeybadger.core import Honeybadger
from honeybadger.plugins import PluginManager
from honeybadger.utils import StringReprJSONEncoder


@pytest.fixture
def sent_request():
    """Returns a function that notifies in Lambda and returns the sent request."""
    # Skip __init__, which needs a Lambda bootstrap module.
    plugin = AWSLambdaPlugin.__new__(AWSLambdaPlugin)
    plugin.name = "AWSLambda"
    manager = PluginManager()
    manager.register(plugin)

    def notify(context, before_notify=lambda notice: notice, event=None, **config):
        honeybadger = Honeybadger()
        honeybadger.config.set_config_from_dict(config)
        honeybadger.config.before_notify = before_notify
        with patch("honeybadger.payload.default_plugin_manager", manager), patch.object(
            Configuration, "is_aws_lambda_environment", True
        ), patch(
            "honeybadger.contrib.aws_lambda.current_event", return_value=event
        ), patch.object(
            honeybadger, "_connection"
        ) as connection:
            honeybadger.notify(error_class="TestError", context=context)
        _, notice = connection.return_value.send_notice.call_args[0]
        return notice.payload["request"]

    return notify


def test_context_is_filtered_without_changing_app_data(sent_request):
    context = {"user": {"name": "ann", "password": "x"}, "users": [{"password": "y"}]}
    original = copy.deepcopy(context)

    assert sent_request(context)["context"] == {
        "user": {"name": "ann", "password": "[FILTERED]"},
        "users": [{"password": "[FILTERED]"}],
    }
    assert context == original


def test_before_notify_edits_after_payload_is_built_are_sent(sent_request):
    user = {"email": "ann@example.com", "password": "x"}

    def before_notify(notice):
        held = notice.context["user"]
        notice.component  # Builds the payload.
        held.pop("email")
        notice.context["release"] = "1"
        notice.context.pop("secret_plan")
        return notice

    context = {"user": user, "users": [user], "secret_plan": 1}
    assert sent_request(context, before_notify)["context"] == {
        "user": {"password": "[FILTERED]"},
        "users": [{"password": "[FILTERED]"}],
        "release": "1",
    }


def test_app_data_added_by_before_notify_is_filtered_but_not_changed(sent_request):
    users = [{"password": "x"}]

    def before_notify(notice):
        notice.context["users"] = users
        notice.component  # Builds the payload.
        return notice

    assert sent_request({"a": 1}, before_notify)["context"] == {
        "a": 1,
        "users": [{"password": "[FILTERED]"}],
    }
    assert users == [{"password": "x"}]


def test_event_is_filtered_without_changing_app_data(sent_request):
    event = {"body": {"password": "x"}, "records": [{"password": "y"}]}
    original = copy.deepcopy(event)

    assert sent_request({}, event=event)["params"] == {
        "event": {
            "body": {"password": "[FILTERED]"},
            "records": [{"password": "[FILTERED]"}],
        }
    }
    assert event == original


def test_before_notify_edits_to_data_shared_by_event_and_context(sent_request):
    user = {"email": "ann@example.com", "password": "x"}

    def before_notify(notice):
        notice.component  # Builds the payload.
        notice.context["user"].pop("email")
        notice.params["added"] = {"password": "y"}
        return notice

    request = sent_request({"user": user}, before_notify, event={"owner": user})
    assert request["context"] == {"user": {"password": "[FILTERED]"}}
    assert request["params"] == {
        "event": {"owner": {"password": "[FILTERED]"}},
        "added": {"password": "[FILTERED]"},
    }


@pytest.mark.parametrize("key", ["params", "context"])
def test_params_filters_can_filter_whole_sections(sent_request, key):
    request = sent_request({"a": 1}, event={"b": 2}, params_filters=[key])
    assert request[key] == "[FILTERED]"


@pytest.mark.parametrize("wrap", [ChainMap, UserDict, MappingProxyType, MultiDict])
@pytest.mark.parametrize("section", ["params", "context", "request"])
def test_wrapped_data_is_filtered(sent_request, wrap, section):
    def before_notify(notice):
        request = notice.payload["request"]
        if section == "request":
            notice.payload["request"] = wrap(request)
        else:
            request[section] = wrap(request[section])
        return notice

    secret = {"password": "secret-value"}
    request = sent_request({"user": secret}, before_notify, event=secret)

    assert "secret-value" not in json.dumps(request, cls=StringReprJSONEncoder)
    assert request["context"]["user"] == {"password": "[FILTERED]"}
    assert request["params"]["event"] == {"password": "[FILTERED]"}


def test_data_is_filtered_when_before_notify_changes_the_environment(monkeypatch):
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "test")
    honeybadger = Honeybadger()

    def before_notify(notice):
        notice.component  # Builds the payload.
        monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME")
        return notice

    honeybadger.config.before_notify = before_notify
    with patch.object(honeybadger, "_connection") as connection:
        honeybadger.notify(error_class="TestError", context={"password": "x"})
    _, notice = connection.return_value.send_notice.call_args[0]
    assert notice.payload["request"]["context"] == {"password": "[FILTERED]"}
