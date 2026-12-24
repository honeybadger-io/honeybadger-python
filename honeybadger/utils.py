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


def filter_dict(data, filter_keys, remove_keys=False):
    if type(data) != dict:
        return data

    keys = list(data.keys())
    for key in keys:
        # While tuples are considered valid dictionary keys,
        # they are not json serializable
        # so we remove them from the dictionary
        if type(key) == tuple:
            data.pop(key)
            continue

        if type(data[key]) == dict:
            data[key] = filter_dict(data[key], filter_keys)

        if key in filter_keys:
            if remove_keys:
                data.pop(key)
            else:
                data[key] = "[FILTERED]"

    return data


# Mappings that filtered_copy copies to plain dicts. Other mappings are left
# for the JSON encoder to send as their repr: reading them can run app code,
# and some hide secrets in their repr (HTTPX headers, for example).
COPIED_MAPPING_TYPES = (dict, ChainMap, UserDict, MappingProxyType)
COPIED_TYPES = (*COPIED_MAPPING_TYPES, list, tuple)

JSON_KEY_TYPES = (str, int, float, bool, type(None))

# The same limit and marker as honeybadger-ruby.
MAX_DEPTH = 20


def _mapping_items(mapping):
    if not issubclass(type(mapping), ChainMap):
        return list(mapping.items())
    # ChainMap.items() looks up each key in each map, which adds the key to a
    # defaultdict. So merge the maps here, as ChainMap does: the first map
    # wins. Maps of other types aren't read, as elsewhere in filtered_copy.
    merged = {}
    for layer in reversed(list(mapping.maps)):
        if issubclass(type(layer), COPIED_MAPPING_TYPES):
            merged.update(_mapping_items(layer))
    return list(merged.items())


def filtered_copy(data, filter_keys):
    """Return a copy of the dicts, lists and tuples in data, with the values
    of filter_keys replaced at every depth. Other values aren't copied.

    Unlike filter_dict, this doesn't write to data, so it is safe for data the
    app still uses.

    A container at nesting level MAX_DEPTH becomes "[DEPTH]". data is level 0.

    A container that isn't empty is copied only once. If it appears again,
    including inside itself, it becomes "[REPEATED]". This keeps the copy from
    growing larger than data.
    """
    seen = set()  # ids of the containers that were copied

    def copy(value, level=0):
        # isinstance reads __class__, which makes lazy proxies (Django's
        # SimpleLazyObject, for example) evaluate. type() doesn't.
        if not issubclass(type(value), COPIED_TYPES):
            return value
        if level >= MAX_DEPTH:
            return "[DEPTH]"
        if id(value) in seen:
            return "[REPEATED]"

        # Another thread may change the container, so iterate over a snapshot.
        if isinstance(value, (list, tuple)):
            items = list(value)
        else:
            items = [
                (key, item)
                for key, item in _mapping_items(value)
                if issubclass(type(key), JSON_KEY_TYPES)
            ]

        # Python shares one empty tuple, so empty containers aren't tracked.
        if items:
            seen.add(id(value))

        if isinstance(value, list):
            return [copy(item, level + 1) for item in items]
        if isinstance(value, tuple):
            return tuple(copy(item, level + 1) for item in items)
        return {
            key: "[FILTERED]" if key in filter_keys else copy(item, level + 1)
            for key, item in items
        }

    return copy(data)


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
