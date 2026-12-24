"""Encodes a notice payload as the JSON to send, cut down to the size that the
API accepts."""

import json
import logging

from .utils import StringReprJSONEncoder

logger = logging.getLogger(__name__)

# The API rejects a larger notice with HTTP 413.
MAX_NOTICE_BYTES = 262144
# The same limit and marker as honeybadger-ruby.
MAX_STRING_LENGTH = 65536
TRUNCATED = "[TRUNCATED]"
# The API needs an object in these parts of the request data, not a string.
TRUNCATED_PART = {TRUNCATED: "This was removed because the notice was too large."}
# The API needs these three keys in each frame.
TRUNCATED_FRAMES = {"number": None, "file": TRUNCATED, "method": TRUNCATED}
# The frames to keep at each end of a backtrace that is cut.
KEPT_FRAMES = 25
SHORT_STRING_LENGTH = 1024


def encode_notice(payload):
    """Return payload as JSON bytes, no larger than MAX_NOTICE_BYTES if that
    is possible. Doesn't change payload and doesn't raise.

    repr of an app object can run app code, so the objects in payload are
    encoded only once when the payload encodes without an error. All later
    work is on the JSON. If a value can't be encoded, the parts of payload are
    encoded again on their own, which can call repr on an object a few times.
    """
    try:
        text = _dumps(payload)
    except Exception:
        text = json.dumps(_encodable_parts(payload, 3))
    body = text.encode("utf-8")
    # The JSON is ASCII, so this is also its size in bytes: it fits, and no
    # string in it is too long.
    if len(text) <= MAX_STRING_LENGTH:
        return body

    size = None
    removed = []
    try:
        data = json.loads(text)
        if _cut_strings(data, MAX_STRING_LENGTH):
            body = json.dumps(data).encode("utf-8")
        size = len(body)
        for name, remove in REMOVAL_STEPS:
            if len(body) <= MAX_NOTICE_BYTES:
                break
            if remove(data):
                removed.append(name)
                body = json.dumps(data).encode("utf-8")
    except Exception:
        _warn("Could not reduce the size of a notice.", exc_info=True)

    if size and size > MAX_NOTICE_BYTES:
        _warn(
            "The notice was too large for the Honeybadger API (%d bytes; "
            "the limit is %d). Removed: %s.%s",
            size,
            MAX_NOTICE_BYTES,
            "; ".join(removed) or "nothing",
            (
                " It is still too large, so the API will reject it."
                if len(body) > MAX_NOTICE_BYTES
                else ""
            ),
        )
    return body


def _warn(*args, **kwargs):
    try:
        logger.warning(*args, **kwargs)
    except Exception:
        # A log filter or handler of the app raised. Still send the notice.
        pass


def _dumps(value):
    # skipkeys drops a key that JSON can't have (a tuple, for example), as
    # filtered_copy does.
    return json.dumps(value, cls=StringReprJSONEncoder, skipkeys=True)


def _encodable_parts(value, depth):
    """Return value as JSON data, for a value that json.dumps raised on (an
    int with too many digits or a circular reference, for example). Each part
    is encoded on its own, down to depth levels, so only the part that can't
    be encoded is lost.
    """
    if not depth or not issubclass(type(value), dict):
        return "[UNSERIALIZABLE]"
    parts = {}
    # dict.items can't run app code, as an items method of a subclass could.
    for key, part in list(dict.items(value)):
        if type(key) is str:
            try:
                parts[key] = json.loads(_dumps(part))
            except Exception:
                parts[key] = _encodable_parts(part, depth - 1)
    return parts


def _cut_strings(data, limit):
    """Cut each string in data that is longer than limit. Return whether any
    string was cut."""
    cut = False
    for key, value in data.items() if isinstance(data, dict) else enumerate(data):
        if isinstance(value, str):
            if len(value) > limit:
                data[key] = value[:limit] + TRUNCATED
                cut = True
        elif isinstance(value, (dict, list)):
            cut = _cut_strings(value, limit) or cut
    return cut


def _remove_request_parts(*names):
    def remove(data):
        request = data.get("request")
        removed = False
        for name in names if isinstance(request, dict) else ():
            if request.get(name):
                request[name] = TRUNCATED_PART
                removed = True
        return removed

    return remove


def _errors_with_backtrace(data):
    """The error and its causes that have a backtrace."""
    error = data.get("error")
    causes = error.get("causes") if isinstance(error, dict) else None
    return [
        item
        for item in [error] + (causes if isinstance(causes, list) else [])
        if isinstance(item, dict) and isinstance(item.get("backtrace"), list)
    ]


def _remove_source(data):
    removed = False
    for error in _errors_with_backtrace(data):
        for frame in error["backtrace"]:
            if isinstance(frame, dict) and frame.get("source"):
                frame["source"] = {}
                removed = True
    return removed


def _remove_middle_frames(data):
    removed = False
    for error in _errors_with_backtrace(data):
        frames = error["backtrace"]
        if len(frames) > 2 * KEPT_FRAMES:
            error["backtrace"] = (
                frames[:KEPT_FRAMES] + [TRUNCATED_FRAMES] + frames[-KEPT_FRAMES:]
            )
            removed = True
    return removed


# In order. encode_notice stops at the first step after which the notice fits.
REMOVAL_STEPS = (
    ("local variables", _remove_request_parts("local_variables")),
    (
        "params, session, context and cgi_data",
        _remove_request_parts("params", "session", "context", "cgi_data"),
    ),
    ("source code in backtraces", _remove_source),
    ("middle frames of long backtraces", _remove_middle_frames),
    (
        "the end of strings longer than %d characters" % SHORT_STRING_LENGTH,
        lambda data: _cut_strings(data, SHORT_STRING_LENGTH),
    ),
)
