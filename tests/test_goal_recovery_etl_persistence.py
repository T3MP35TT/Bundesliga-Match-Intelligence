"""Guard against full season reloads deleting audited API goal recoveries."""
from src.database.loader import _delete_reloadable_goal_events


class _ScalarResult:
    def __init__(self, value):
        self.value = value

    def scalar_one(self):
        return self.value


class _Connection:
    def __init__(self, results):
        self.results = iter(results)
        self.calls = []

    def execute(self, statement, params=None):
        self.calls.append((str(statement), params))
        try:
            return next(self.results)
        except StopIteration:
            return _ScalarResult(None)


def test_reload_preserves_audit_linked_recovery_rows_and_deletes_only_source_rows():
    conn = _Connection([_ScalarResult(True), _ScalarResult(10), _ScalarResult(None)])

    preserved = _delete_reloadable_goal_events(conn, [63674, 66822, 66947])

    assert preserved == 10
    assert len(conn.calls) == 3
    assert "to_regclass('public.audit_api_football_goal_recovery_import')" in conn.calls[0][0]
    assert "COUNT(*)" in conn.calls[1][0]
    assert "JOIN public.audit_api_football_goal_recovery_import" in conn.calls[1][0]
    delete_sql = conn.calls[2][0]
    assert "DELETE FROM public.fact_goal AS goal" in delete_sql
    assert "NOT EXISTS" in delete_sql
    assert "recovery.goal_id = goal.goal_id" in delete_sql
    assert conn.calls[2][1] == {"ids": [63674, 66822, 66947]}


def test_reload_without_recovery_audit_keeps_original_delete_behavior():
    conn = _Connection([_ScalarResult(False), _ScalarResult(None)])

    preserved = _delete_reloadable_goal_events(conn, [123])

    assert preserved == 0
    assert len(conn.calls) == 2
    assert conn.calls[1][0] == "DELETE FROM public.fact_goal WHERE match_id = ANY(:ids)"


def test_empty_match_batch_does_not_issue_sql():
    conn = _Connection([])

    assert _delete_reloadable_goal_events(conn, []) == 0
    assert conn.calls == []
