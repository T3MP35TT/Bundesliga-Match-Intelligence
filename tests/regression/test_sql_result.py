import sqlite3


def test_rolling_five_points_sql_against_hand_calculation():
    """A portable SQL result is checked against a manually calculated five-match sum."""
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE fact_team_match(team_id INTEGER,kickoff_utc TEXT,match_id INTEGER,points INTEGER)")
    values = [(1,f"2024-01-0{i}T12:00:00",i,p) for i,p in enumerate([3,1,0,3,3,1],start=1)]
    con.executemany("INSERT INTO fact_team_match VALUES(?,?,?,?)", values)
    rows = con.execute("""SELECT match_id,SUM(points) OVER(PARTITION BY team_id ORDER BY kickoff_utc,match_id
        ROWS BETWEEN 4 PRECEDING AND CURRENT ROW) rolling_points FROM fact_team_match ORDER BY match_id""").fetchall()
    # Last five points = 1 + 0 + 3 + 3 + 1 = 8.
    assert rows[-1] == (6, 8)
    assert sum([1,0,3,3,1]) == rows[-1][1]
