import errno
import http.client
import json
import logging
import threading
import pytest
import socket
import ssl
from six import b
from mock import MagicMock, patch
from urllib.error import HTTPError, URLError
from .utils import mock_urlopen

from honeybadger.connection import send_notice
from honeybadger.contrib.logger import HoneybadgerHandler
from honeybadger.config import Configuration
from honeybadger.notice import Notice
import uuid


def test_connection_success():
    api_key = "badgerbadgermushroom"
    config = Configuration(api_key=api_key)
    notice = Notice(
        error_class="TestError", error_message="Test message", config=config
    )

    def test_request(request_object):
        assert request_object.get_header("X-api-key") == api_key
        assert request_object.get_full_url() == "{}/v1/notices/".format(config.endpoint)
        assert request_object.data == b(json.dumps(notice.payload))

    with mock_urlopen(test_request) as request_mock:
        send_notice(config, notice)


def test_connection_returns_notice_id():
    api_key = "badgerbadgermushroom"
    config = Configuration(api_key=api_key)
    notice = Notice(
        error_class="TestError", error_message="Test message", config=config
    )

    def test_payload(request_object):
        assert request_object.data == b(json.dumps(notice.payload))

    with mock_urlopen(test_payload) as request_mock:
        assert send_notice(config, notice) == notice.payload.get("error", {}).get(
            "token", None
        )


def send_with_urlopen(monkeypatch, force_sync, **urlopen_kwargs):
    """Send a notice and wait for it. Returns uncaught thread exceptions."""
    config = Configuration(api_key="badgerbadgermushroom", force_sync=force_sync)
    notice = Notice(
        error_class="TestError", error_message="Test message", config=config
    )
    uncaught = []
    monkeypatch.setattr(threading, "excepthook", uncaught.append)
    before = set(threading.enumerate())

    with patch("six.moves.urllib.request.urlopen", **urlopen_kwargs) as urlopen:
        assert send_notice(config, notice) == notice.payload["error"]["token"]
        for thread in set(threading.enumerate()) - before:
            thread.join(5)
        urlopen.assert_called_once()

    return uncaught


def connection_logs(caplog):
    return [
        (record.levelno, record.getMessage())
        for record in caplog.records
        if record.name == "honeybadger.connection"
    ]


@pytest.mark.parametrize("force_sync", [True, False])
@pytest.mark.parametrize("status", [403, 413, 429, 500])
def test_http_error_is_logged_and_not_raised(monkeypatch, caplog, force_sync, status):
    error = HTTPError("https://example.com", status, "nope", {}, None)

    uncaught = send_with_urlopen(monkeypatch, force_sync, side_effect=error)

    assert uncaught == []
    assert connection_logs(caplog) == [
        (
            logging.ERROR,
            "Received error response [{}] from Honeybadger API.".format(status),
        )
    ]


@pytest.mark.parametrize("force_sync", [True, False])
@pytest.mark.parametrize(
    "error, detail",
    [
        (
            URLError(ConnectionRefusedError(errno.ECONNREFUSED, "refused")),
            "ConnectionRefusedError",
        ),
        (URLError(TimeoutError("timed out")), "TimeoutError"),
        (URLError(socket.gaierror(socket.EAI_NONAME, "unknown")), "gaierror"),
        (
            URLError(ssl.SSLCertVerificationError(1, "bad certificate")),
            "SSLCertVerificationError",
        ),
        # Error text may quote headers, so only the type name is logged.
        (URLError(ValueError("Invalid header value b'secret'")), "ValueError"),
        (URLError("Invalid header value b'secret'"), "URLError"),
        # urlopen does not wrap errors raised while reading the response.
        (TimeoutError("timed out"), "TimeoutError"),
        (http.client.RemoteDisconnected("no response"), "RemoteDisconnected"),
        (ValueError("Invalid header value b'secret'"), "ValueError"),
    ],
)
def test_network_error_is_logged_and_not_raised(
    monkeypatch, caplog, force_sync, error, detail
):
    uncaught = send_with_urlopen(monkeypatch, force_sync, side_effect=error)

    assert uncaught == []
    assert connection_logs(caplog) == [
        (logging.ERROR, "Failed to send notice to Honeybadger API: " + detail)
    ]


@pytest.mark.parametrize("force_sync", [True, False])
def test_os_error_text_is_not_logged(monkeypatch, caplog, force_sync):
    # A custom urllib opener can put any text in strerror.
    error = URLError(OSError(errno.EINVAL, "Rejected header SECRETKEY"))
    caplog.set_level(logging.DEBUG)

    uncaught = send_with_urlopen(monkeypatch, force_sync, side_effect=error)

    assert uncaught == []
    assert connection_logs(caplog) == [
        (
            logging.ERROR,
            "Failed to send notice to Honeybadger API: OSError",
        )
    ]
    assert "SECRETKEY" not in caplog.text


@pytest.mark.parametrize("force_sync", [True, False])
def test_invalid_api_key_is_not_logged(caplog, force_sync):
    # http.client rejects the newline before it connects, and its ValueError
    # quotes the whole X-Api-Key header.
    config = Configuration(
        api_key="badgerbadgermushroom\n",
        endpoint="http://127.0.0.1:1",
        force_sync=force_sync,
    )
    notice = Notice(
        error_class="TestError", error_message="Test message", config=config
    )
    caplog.set_level(logging.DEBUG)
    before = set(threading.enumerate())

    send_notice(config, notice)
    for thread in set(threading.enumerate()) - before:
        thread.join(5)

    assert connection_logs(caplog) == [
        (logging.ERROR, "Failed to send notice to Honeybadger API: ValueError")
    ]
    assert "badgerbadgermushroom" not in caplog.text


@pytest.mark.parametrize("force_sync", [True, False])
def test_created_response_logs_nothing(monkeypatch, caplog, force_sync):
    response = MagicMock()
    response.getcode.return_value = 201

    uncaught = send_with_urlopen(monkeypatch, force_sync, return_value=response)

    assert uncaught == []
    assert connection_logs(caplog) == []


def test_log_handler_does_not_report_send_failures():
    # Reporting a failed send would fail too, and log again, without end.
    handler = HoneybadgerHandler(api_key="badgerbadgermushroom")
    handler.honeybadger.configure(force_sync=True, force_report_data=True)
    handler.setLevel(logging.ERROR)
    calls = []

    def fail(request_object):
        calls.append(request_object)
        if len(calls) < 5:  # bound the loop if the guard is missing
            raise HTTPError("https://example.com", 403, "nope", {}, None)
        return MagicMock(**{"getcode.return_value": 201})

    hb_logger = logging.getLogger("honeybadger")
    hb_logger.addHandler(handler)
    try:
        with patch("six.moves.urllib.request.urlopen", side_effect=fail):
            logging.getLogger("honeybadger.app_under_test").error("boom")
    finally:
        hb_logger.removeHandler(handler)
        handler.honeybadger.shutdown()

    assert len(calls) == 1
