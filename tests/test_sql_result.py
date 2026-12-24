"""Required SQL result checked against a hand-calculated value."""
import sqlite3


def test_rolling_five_points_sql_matches_hand_calculation():
    connection = sqlite3.connect(":memory:")
    try:
        connection.execute(
            "CREATE TABLE fact_team_match (team_id INTEGER, kickoff_utc TEXT, match_id INTEGER, points INTEGER)"
        )
        values = [
            (1, f"2024-01-0{i}T12:00:00", i, points)
            for i, points in enumerate([3, 1, 0, 3, 3, 1], start=1)
        ]
        connection.executemany("INSERT INTO fact_team_match VALUES (?, ?, ?, ?)", values)
        rows = connection.execute("""
            SELECT match_id,
                   SUM(points) OVER (
                       PARTITION BY team_id ORDER BY kickoff_utc, match_id
                       ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
                   ) AS rolling_points
            FROM fact_team_match
            ORDER BY match_id
        """).fetchall()

        # The last five matches contain 1 + 0 + 3 + 3 + 1 = 8 points.
        assert rows[-1] == (6, 8)
        assert sum([1, 0, 3, 3, 1]) == rows[-1][1]
    finally:
        connection.close()
