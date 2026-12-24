import json
import time
import re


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


def filter_dict(data, filter_keys, remove_keys=False):
    """Return a filtered copy of data. Nested dicts are copied too, so the
    caller's dicts are never modified; other values are not copied."""
    if type(data) != dict:
        return data

    filtered = {}
    for key, value in data.items():
        # While tuples are considered valid dictionary keys,
        # they are not json serializable
        # so we remove them from the dictionary
        if type(key) == tuple:
            continue

        if key in filter_keys:
            if not remove_keys:
                filtered[key] = "[FILTERED]"
        elif type(value) == dict:
            filtered[key] = filter_dict(value, filter_keys)
        else:
            filtered[key] = value

    return filtered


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
