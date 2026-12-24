import copy
from unittest.mock import patch

import pytest

from honeybadger.config import Configuration
from honeybadger.contrib.aws_lambda import AWSLambdaPlugin
from honeybadger.core import Honeybadger
from honeybadger.plugins import PluginManager


@pytest.fixture
def sent_context():
    """Returns a function that notifies in Lambda and returns the sent context."""
    # Skip __init__, which needs a Lambda bootstrap module.
    plugin = AWSLambdaPlugin.__new__(AWSLambdaPlugin)
    plugin.name = "AWSLambda"
    manager = PluginManager()
    manager.register(plugin)

    def notify(context, before_notify=lambda notice: notice, **config):
        honeybadger = Honeybadger()
        honeybadger.config.set_config_from_dict(config)
        honeybadger.config.before_notify = before_notify
        with patch("honeybadger.payload.default_plugin_manager", manager), patch.object(
            Configuration, "is_aws_lambda_environment", True
        ), patch.object(honeybadger, "_connection") as connection:
            honeybadger.notify(error_class="TestError", context=context)
        _, notice = connection.return_value.send_notice.call_args[0]
        return notice.payload["request"]["context"]

    return notify


def test_context_is_filtered_without_changing_app_data(sent_context):
    context = {"user": {"name": "ann", "password": "x"}, "users": [{"password": "y"}]}
    original = copy.deepcopy(context)

    assert sent_context(context) == {
        "user": {"name": "ann", "password": "[FILTERED]"},
        "users": [{"password": "[FILTERED]"}],
    }
    assert context == original


def test_before_notify_edits_after_payload_is_built_are_sent(sent_context):
    user = {"email": "ann@example.com", "password": "x"}

    def before_notify(notice):
        held = notice.context["user"]
        notice.component  # Builds the payload.
        held.pop("email")
        notice.context["release"] = "1"
        notice.context.pop("secret_plan")
        return notice

    context = {"user": user, "users": [user], "secret_plan": 1}
    assert sent_context(context, before_notify) == {
        "user": {"password": "[FILTERED]"},
        "users": [{"password": "[FILTERED]"}],
        "release": "1",
    }


def test_app_data_added_by_before_notify_is_filtered_but_not_changed(sent_context):
    users = [{"password": "x"}]

    def before_notify(notice):
        notice.context["users"] = users
        notice.component  # Builds the payload.
        return notice

    assert sent_context({"a": 1}, before_notify) == {
        "a": 1,
        "users": [{"password": "[FILTERED]"}],
    }
    assert users == [{"password": "x"}]


def test_params_filters_can_filter_the_whole_context(sent_context):
    assert sent_context({"a": 1}, params_filters=["context"]) == "[FILTERED]"
