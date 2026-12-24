import json
import time
import re
from collections import ChainMap, UserDict
from types import MappingProxyType


class StringReprJSONEncoder(json.JSONEncoder):
    def default(self, o):
        try:
            return repr(o)
        except:
            return "[unserializable]"


# List of allowed CGI environment variables
CGI_ALLOWLIST = [
    "AUTH_TYPE",
    "CONTENT_LENGTH",
    "CONTENT_TYPE",
    "GATEWAY_INTERFACE",
    "HOST",
    "HTTPS",
    "REMOTE_ADDR",
    "REMOTE_HOST",
    "REMOTE_IDENT",
    "REMOTE_USER",
    "REQUEST_METHOD",
    "SERVER_NAME",
    "SERVER_PORT",
    "SERVER_PROTOCOL",
    "SERVER_SOFTWARE",
]


def filter_env_vars(data):
    """Filter environment variables to only include HTTP_ prefixed vars and allowed CGI vars."""
    if type(data) != dict:
        return data

    filtered_data = {}
    for key, value in data.items():
        normalized_key = key.upper().replace(
            "-", "_"
        )  # Either CONTENT_TYPE or Content-Type is valid
        if normalized_key.startswith("HTTP_") or normalized_key in CGI_ALLOWLIST:
            filtered_data[key] = value
    return filtered_data


# Mappings that filter_dict copies to plain dicts. Other mapping types aren't
# included, because reading them may be slow or have side effects.
MAPPING_TYPES = (dict, ChainMap, UserDict, MappingProxyType)

# Containers nested deeper than this are replaced with "[DEPTH]".
MAX_DEPTH = 100

# Data that appears more than once is copied each time, which can grow
# exponentially when containers reference each other. After copying this many
# repeated items, further repeats are replaced with "[TRUNCATED]". Data that
# appears only once never counts towards the limit.
MAX_REPEATED_ITEMS = 10_000

# The same limit for the total length of the text in repeated containers. The
# Honeybadger API rejects notices larger than 256 KB, so copying more is no use.
MAX_REPEATED_TEXT = 256 * 1024


def _text_length(container, filter_keys):
    """Total length of the text directly in container that will be sent."""
    if isinstance(container, MAPPING_TYPES):
        items = []
        for key, value in list(container.items()):
            if isinstance(key, tuple):
                continue
            items.append(key)
            if key not in filter_keys:
                items.append(value)
    else:
        items = container
    return sum(len(item) for item in items if isinstance(item, (str, bytes, bytearray)))


def filter_dict(data, filter_keys, remove_keys=False):
    """Copy and redact nested dicts, lists and tuples without changing app data.

    remove_keys only removes top-level keys. Nested matches are always masked.
    """
    if type(data) != dict:
        return data

    active = set()
    seen = {}  # Holds the containers so their ids can't be reused.
    repeated_items = 0
    repeated_text = 0

    def redact(value, remove=False):
        nonlocal repeated_items, repeated_text

        if not isinstance(value, (*MAPPING_TYPES, list, tuple)):
            return value

        # Track only the current path so shared values are redacted on every path.
        if id(value) in active:
            return "[CIRCULAR]"
        if len(active) >= MAX_DEPTH:
            return "[DEPTH]"
        if id(value) in seen:
            if repeated_items + len(value) > MAX_REPEATED_ITEMS:
                return "[TRUNCATED]"
            repeated_items += len(value)
            text = _text_length(value, filter_keys)
            if repeated_text + text > MAX_REPEATED_TEXT:
                return "[TRUNCATED]"
            repeated_text += text

        seen[id(value)] = value
        active.add(id(value))
        try:
            if isinstance(value, list):
                return [redact(item) for item in value]
            if isinstance(value, tuple):
                return tuple(redact(item) for item in value)

            filtered = {}
            # Another thread may change the dict, so iterate over a snapshot.
            for key, item in list(value.items()):
                if isinstance(key, tuple):
                    continue  # JSON does not support tuple keys.
                if key in filter_keys:
                    if not remove:
                        filtered[key] = "[FILTERED]"
                else:
                    filtered[key] = redact(item)
            return filtered
        finally:
            active.remove(id(value))

    try:
        return redact(data, remove_keys)
    finally:
        # redact refers to itself, so without this the app's data would stay in
        # memory until the next garbage collection.
        seen.clear()


PREFIX = "HONEYBADGER_"


def extract_honeybadger_config(kwargs):
    return {
        key[len(PREFIX) :].lower(): value
        for key, value in kwargs.items()
        if key.startswith(PREFIX)
    }


def get_duration(start_time):
    """Get the duration in milliseconds since start_time."""
    if start_time is None:
        return None

    return round((time.monotonic() - start_time) * 1000, 4)


def matches_any_pattern(name, patterns):
    """Whether name matches any of patterns: compiled regexes are matched via
    .search(), anything else by equality. Used for exclude lists that accept
    both exact strings and re.Pattern objects."""
    if not patterns:
        return False
    return any(
        pattern.search(name) if hasattr(pattern, "search") else pattern == name
        for pattern in patterns
    )


def sanitize_request_id(request_id):
    """Sanitize a Request ID by keeping only alphanumeric characters and hyphens."""
    if not request_id:
        return None

    sanitized = re.sub(r"[^a-zA-Z0-9-]", "", request_id.strip())[:255]

    return sanitized or None
