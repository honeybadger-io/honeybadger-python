from functools import cached_property
from .payload import create_payload
from .utils import filter_dict


def _update_in_place(target, source):
    """
    Give target the contents of source, but keep target's own nested dicts and
    lists, so references to them stay valid.
    """
    if isinstance(target, dict) and isinstance(source, dict):
        merged = {k: _update_in_place(target.get(k), v) for k, v in source.items()}
        target.clear()
        target.update(merged)
        return target
    if isinstance(target, (list, tuple)) and type(target) is type(source):
        if len(target) == len(source):
            merged = [_update_in_place(t, s) for t, s in zip(target, source)]
            if isinstance(target, tuple):
                return tuple(merged)
            target[:] = merged
            return target
    return source


class Notice(object):
    def __init__(self, *args, **kwargs):
        self.exception = kwargs.get("exception", None)
        self.error_class = kwargs.get("error_class", None)
        self.error_message = kwargs.get("error_message", None)
        self.exc_traceback = kwargs.get("exc_traceback", None)
        self.fingerprint = kwargs.get("fingerprint", None)
        self.config = kwargs.get("config", None)
        context = kwargs.get("context", {})
        # Copy nested containers too, because we change them when the payload is
        # built, and before_notify callbacks may change them.
        self.context = (
            filter_dict(dict(context), []) if isinstance(context, dict) else context
        )
        self.request_id = kwargs.get("request_id", None)
        self.tags = self._construct_tags(kwargs.get("tags", []))

        self._process_exception()

    def _process_exception(self):
        if self.exception and self.error_message:
            self.context["error_message"] = self.error_message

        if self.exception is None:
            self.exception = {
                "error_class": self.error_class,
                "error_message": self.error_message,
            }

    @cached_property
    def payload(self):
        payload = create_payload(
            self.exception,
            self.exc_traceback,
            fingerprint=self.fingerprint,
            context=self.context,
            tags=self.tags,
            config=self.config,
            correlation_context=self._correlation_context(),
        )
        self._share_with_payload(payload)
        return payload

    def _share_with_payload(self, payload):
        """
        Plugins may put filtered copies of the context and tags in the payload.
        Move the filtered values into our own objects and put those in the
        payload, so later changes to notice.context and notice.tags are sent.
        """
        # params_filters can replace any of these values with "[FILTERED]".
        request = payload.get("request")
        context = request.get("context") if isinstance(request, dict) else None
        if (
            isinstance(context, dict)
            and isinstance(self.context, dict)
            and context is not self.context
        ):
            request["context"] = _update_in_place(self.context, context)

        error = payload.get("error")
        tags = error.get("tags") if isinstance(error, dict) else None
        if isinstance(tags, list) and tags is not self.tags:
            self.tags[:] = tags
            error["tags"] = self.tags

    # Convenience properties for accessing/modifying payload data in before_notify
    # callbacks. Accessing any of these triggers payload generation (cached on first
    # access). After that, use these properties or notice.payload directly to read/write
    # values — changes to notice.context or notice.tags will still be reflected since
    # the payload holds references to the same objects.
    @property
    def backtrace(self):
        return self.payload.get("error", {}).get("backtrace", [])

    @backtrace.setter
    def backtrace(self, value):
        self.payload["error"]["backtrace"] = value

    @property
    def url(self):
        return self.payload.get("request", {}).get("url", "")

    @url.setter
    def url(self, value):
        self.payload["request"]["url"] = value

    @property
    def component(self):
        return self.payload.get("request", {}).get("component", "")

    @component.setter
    def component(self, value):
        self.payload["request"]["component"] = value

    @property
    def action(self):
        return self.payload.get("request", {}).get("action", "")

    @action.setter
    def action(self, value):
        self.payload["request"]["action"] = value

    @property
    def params(self):
        return self.payload.get("request", {}).get("params", {})

    @params.setter
    def params(self, value):
        self.payload["request"]["params"] = value

    @property
    def cgi_data(self):
        return self.payload.get("request", {}).get("cgi_data", {})

    @cgi_data.setter
    def cgi_data(self, value):
        self.payload["request"]["cgi_data"] = value

    @property
    def session(self):
        return self.payload.get("request", {}).get("session", {})

    @session.setter
    def session(self, value):
        self.payload["request"]["session"] = value

    @property
    def local_variables(self):
        return self.payload.get("request", {}).get("local_variables")

    @local_variables.setter
    def local_variables(self, value):
        self.payload["request"]["local_variables"] = value

    @property
    def causes(self):
        return self.payload.get("error", {}).get("causes", [])

    @causes.setter
    def causes(self, value):
        self.payload["error"]["causes"] = value

    @property
    def id(self):
        return self.payload.get("error", {}).get("token")

    @property
    def controller(self):
        return self.component

    @controller.setter
    def controller(self, value):
        self.component = value

    def excluded_exception(self):
        if self.config.excluded_exceptions:
            if (
                self.exception
                and self.exception.__class__.__name__ in self.config.excluded_exceptions
            ):
                return True
            elif (
                self.error_class and self.error_class in self.config.excluded_exceptions
            ):
                return True
        return False

    def _correlation_context(self):
        if self.request_id:
            return {"request_id": self.request_id}
        return None

    def _construct_tags(self, tags):
        """
        Accepts either:
          - a single string (possibly comma-separated)
          - a list of strings (each possibly comma-separated)
        and returns a flat list of stripped tags.
        """
        raw = []
        if isinstance(tags, str):
            raw = [tags]
        elif isinstance(tags, (list, tuple)):
            raw = tags
        out = []
        for item in raw:
            if not isinstance(item, str):
                continue
            for part in item.split(","):
                t = part.strip()
                if t:
                    out.append(t)
        return out
