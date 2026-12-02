import logging
import time
import re
from honeybadger import honeybadger
from honeybadger.utils import get_duration

logger = logging.getLogger(__name__)


class DBHoneybadger:
    @staticmethod
    def django_execute(orig_exec):
        def wrapper(self, sql, params=None):
            start = time.monotonic()
            try:
                return orig_exec(self, sql, params)
            finally:
                DBHoneybadger.execute(sql, start, params)

        return wrapper

    @staticmethod
    def execute(sql, start, params=None):
        duration = get_duration(start)
        # This runs inside the application's query path, so it must never raise.
        try:
            DBHoneybadger._record(sql, duration, params)
        except Exception:
            logger.debug("Failed to record db.query event", exc_info=True)

    @staticmethod
    def _record(sql, duration, params):
        db_config = honeybadger.config.insights_config.db
        if db_config.disabled:
            return

        if isinstance(sql, (bytes, bytearray)):
            sql = bytes(sql).decode("utf-8", errors="replace")
        elif not isinstance(sql, str):
            # Driver query objects (for example psycopg's sql.Composable) cannot
            # be rendered to text without a connection.
            return

        q = db_config.exclude_queries
        if q and any(
            (pattern.search(sql) if hasattr(pattern, "search") else pattern in sql)
            for pattern in q
        ):
            return

        data = {
            "query": sql,
            "duration": duration,
        }

        if params and db_config.include_params:
            data["params"] = params

        honeybadger.event("db.query", data)
