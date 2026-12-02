import time
import re
from functools import wraps
from unittest.mock import patch, MagicMock
from honeybadger.tests.utils import with_config

import pytest

from honeybadger import honeybadger
from honeybadger.config import Configuration
from honeybadger.contrib.db import DBHoneybadger


@patch("honeybadger.honeybadger.event")
def test_execute_sends_event_when_enabled(mock_event):
    DBHoneybadger.execute("SELECT 1", start=0)
    mock_event.assert_called_once()
    args, kwargs = mock_event.call_args
    assert args[0] == "db.query"
    assert args[1]["query"] == "SELECT 1"
    assert args[1]["duration"] > 0
    assert "params" not in args[1]


@with_config({"insights_config": {"db": {"disabled": True}}})
@patch("honeybadger.honeybadger.event")
def test_execute_does_not_send_event_when_disabled(mock_event):
    DBHoneybadger.execute("SELECT 1", start=0)
    mock_event.assert_not_called()


@with_config({"insights_config": {"db": {"include_params": True}}})
@patch("honeybadger.honeybadger.event")
def test_execute_includes_params(mock_event):
    params = (123, "abc")
    DBHoneybadger.execute("SELECT x FROM t WHERE a=%s AND b=%s", start=0, params=params)
    args, kwargs = mock_event.call_args
    assert args[1]["params"] == params


@patch("honeybadger.honeybadger.event")
def test_execute_does_not_include_params_when_not_configured(mock_event):
    params = (1, 2)
    DBHoneybadger.execute("SELECT 1", start=0, params=params)
    args, kwargs = mock_event.call_args
    assert "params" not in args[1]


@with_config(
    {"insights_config": {"db": {"exclude_queries": [re.compile(r"SELECT 1")]}}}
)
@patch("honeybadger.honeybadger.event")
def test_execute_excludes_queries_for_regexes(mock_event):
    DBHoneybadger.execute("SELECT 1 abc", start=0)
    mock_event.assert_not_called()


@with_config({"insights_config": {"db": {"exclude_queries": ["PRAGMA"]}}})
@patch("honeybadger.honeybadger.event")
def test_execute_excludes_queries_for_strings(mock_event):
    DBHoneybadger.execute("PRAGMA (*)", start=0)
    mock_event.assert_not_called()


@patch("honeybadger.honeybadger.event")
def test_execute_decodes_bytes_queries(mock_event):
    DBHoneybadger.execute(b"SELECT 1", start=time.monotonic())
    args, kwargs = mock_event.call_args
    assert args[1]["query"] == "SELECT 1"


@patch("honeybadger.honeybadger.event")
def test_execute_applies_exclusions_to_bytes_queries(mock_event):
    DBHoneybadger.execute(b"PRAGMA table_info(t)", start=time.monotonic())
    mock_event.assert_not_called()


class ComposedQuery:
    """Stands in for a driver query object such as psycopg2.sql.SQL."""


@patch("honeybadger.honeybadger.event")
def test_execute_skips_queries_that_are_not_text(mock_event):
    DBHoneybadger.execute(ComposedQuery(), start=time.monotonic())
    mock_event.assert_not_called()


@patch("honeybadger.honeybadger.event", side_effect=RuntimeError("boom"))
def test_execute_does_not_raise_when_instrumentation_fails(mock_event):
    DBHoneybadger.execute("SELECT 1", start=time.monotonic())
    mock_event.assert_called_once()


def test_django_execute_keeps_the_database_error_for_non_text_queries():
    class DatabaseError(Exception):
        pass

    def failing_exec(self, sql, params=None):
        raise DatabaseError("relation does not exist")

    wrapped = DBHoneybadger.django_execute(failing_exec)
    with pytest.raises(DatabaseError):
        wrapped(object(), ComposedQuery())


def long_select(column_count):
    columns = ", ".join(f'"app_model"."column_{i}"' for i in range(column_count))
    return f'SELECT {columns} FROM "app_model" WHERE "app_model"."id" = %s LIMIT 21'


@patch("honeybadger.honeybadger.event")
def test_default_exclusions_stay_fast_for_long_queries(mock_event):
    sql = long_select(2000)
    started = time.monotonic()
    DBHoneybadger.execute(sql, start=started)
    elapsed = time.monotonic() - started
    mock_event.assert_called_once()
    assert len(sql) > 50_000
    assert elapsed < 0.5


@pytest.mark.parametrize(
    "sql",
    [
        'SELECT "django_migrations"."app" FROM "django_migrations"',
        'INSERT INTO "django_admin_log" ("action_time") VALUES (%s)',
        'SELECT "auth_permission"."id" FROM "auth_permission" WHERE "auth_permission"."codename" = %s',
        'SELECT "auth_group"."id" FROM "auth_group"',
        'DELETE FROM "auth_group_permissions" WHERE "auth_group_permissions"."group_id" = %s',
        'UPDATE "django_session" SET "expire_date" = %s WHERE "django_session"."session_key" = %s',
    ],
)
@patch("honeybadger.honeybadger.event")
def test_default_exclusions_match_django_internal_tables(mock_event, sql):
    DBHoneybadger.execute(sql, start=time.monotonic())
    mock_event.assert_not_called()


@pytest.mark.parametrize(
    "sql",
    [
        'SELECT "oauth_group"."id" FROM "oauth_group"',
        'SELECT "myapp_auth_groups"."id" FROM "myapp_auth_groups"',
        'SELECT "auth_permissions_audit"."id" FROM "auth_permissions_audit"',
        'SELECT "django_session_archive"."id" FROM "django_session_archive"',
        'SELECT "my_django_migrations"."id" FROM "my_django_migrations"',
        'SELECT "django_admin_logs"."id" FROM "django_admin_logs"',
    ],
)
@patch("honeybadger.honeybadger.event")
def test_default_exclusions_keep_user_tables_with_similar_names(mock_event, sql):
    DBHoneybadger.execute(sql, start=time.monotonic())
    mock_event.assert_called_once()


@patch("honeybadger.honeybadger.event")
def test_default_exclusions_match_schema_qualified_tables(mock_event):
    DBHoneybadger.execute("SELECT id FROM public.auth_group", start=time.monotonic())
    mock_event.assert_not_called()


class SlowNonMatchingPattern:
    def search(self, sql):
        time.sleep(0.05)
        return None


@with_config(
    {"insights_config": {"db": {"exclude_queries": [SlowNonMatchingPattern()]}}}
)
@patch("honeybadger.honeybadger.event")
def test_duration_does_not_include_exclusion_check(mock_event):
    DBHoneybadger.execute("SELECT 1", start=time.monotonic())
    args, kwargs = mock_event.call_args
    assert args[1]["duration"] < 50
