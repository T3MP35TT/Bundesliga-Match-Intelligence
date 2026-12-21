"""Flatten nested OpenLigaDB match JSON into relational records."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def _int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _bool(value: Any) -> bool:
    return bool(value) if value is not None else False


def _goal_minute(value: Any) -> int | None:
    """Normalize the legacy OpenLigaDB 90+x encoding to elapsed minutes.

    A historical Bundesliga source row stores 90+1 as 901. Convert this
    compact 90x representation to the elapsed minute (901 -> 91), while
    leaving ordinary minutes and missing source values untouched.
    """
    minute = _int(value)
    if minute is not None and 451 <= minute <= 490:
        return minute - 405
    if minute is not None and 901 <= minute <= 940:
        return minute - 810
    return minute


def _parse_datetime(value: Any, source_timezone: str | None = None) -> datetime | None:
    """Return UTC; naive source timestamps require an explicit source timezone.

    OpenLigaDB historically returns Windows timezone identifiers. Bundesliga
    local kickoff/update values are interpreted as Europe/Berlin, including DST.
    Unknown or absent timezone metadata is not silently treated as UTC.
    """
    if not value:
        return None
    try:
        text = str(value).replace("Z", "+00:00")
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is None:
            aliases = {
                "W. Europe Standard Time": "Europe/Berlin",
                "Central Europe Standard Time": "Europe/Berlin",
                "Central European Standard Time": "Europe/Berlin",
            }
            zone_name = aliases.get(str(source_timezone or ""), source_timezone)
            if not zone_name:
                return None
            parsed = parsed.replace(tzinfo=ZoneInfo(zone_name))
        return parsed.astimezone(timezone.utc)
    except (ValueError, ZoneInfoNotFoundError):
        return None


def matchday_id(match: dict[str, Any]) -> int | None:
    group = match.get("group") or {}
    return _int(group.get("groupOrderID") or group.get("groupOrderId"))


def _select_result(
    results: list[dict[str, Any]],
    result_type_id: int,
    names: tuple[str, ...] = (),
    kinds: tuple[str, ...] = (),
) -> dict[str, Any] | None:
    """Select by the API's stable resultTypeKind, then name, then legacy ID.

    OpenLigaDB's resultTypeID has varied in historical records. For example,
    some 2. Bundesliga 2010/11 matches label both Endergebnis and Halbzeit
    with resultTypeID=0. The resultName is the reliable semantic discriminator.
    """
    if not results:
        return None

    normalised_kinds = {token.casefold().replace("_", "") for token in kinds}
    typed_kind = [
        row for row in results
        if str(row.get("resultTypeKind") or "").casefold().replace("_", "") in normalised_kinds
    ]
    if typed_kind:
        return max(
            typed_kind,
            key=lambda row: (
                _int(row.get("resultOrderID")) if _int(row.get("resultOrderID")) is not None else -1,
                _int(row.get("resultID")) if _int(row.get("resultID")) is not None else -1,
            ),
        )

    normalised_names = tuple(token.casefold().replace("-", " ") for token in names)
    named = []
    for row in results:
        name = str(row.get("resultName") or "").casefold().replace("-", " ")
        if any(token in name for token in normalised_names):
            named.append(row)
    if named:
        # Prefer the earliest explicitly ordered result when more than one
        # semantic-name candidate is present. Missing order sorts last.
        return min(
            named,
            key=lambda row: (
                _int(row.get("resultOrderID")) if _int(row.get("resultOrderID")) is not None else 10**9,
                _int(row.get("resultID")) if _int(row.get("resultID")) is not None else 10**9,
            ),
        )

    typed = [r for r in results if _int(r.get("resultTypeID")) == result_type_id]
    if typed:
        return max(typed, key=lambda r: (_int(r.get("resultOrderID")) or 0, _int(r.get("resultID")) or 0))
    return None


def parse_match(match: dict[str, Any], league_shortcut: str, season_start_year: int) -> tuple[dict, list[dict], list[dict], list[dict]]:
    match_id = _int(match.get("matchID"))
    if match_id is None:
        raise ValueError("Match record has no valid matchID")
    home = match.get("team1") or {}
    away = match.get("team2") or {}
    venue = match.get("location") or {}
    results = match.get("matchResults") or []
    # `resultTypeKind` is now the API's preferred, stable machine-readable field.
    # Historical rows may contain "Unknown" or omit it, so semantic names remain
    # the compatibility fallback before the old numeric resultTypeID convention.
    final = _select_result(
        results, 2,
        ("endergebnis", "endstand", "final", "full time", "full-time"),
        ("After90Minutes",),
    )
    if final is None:
        final = _select_result(results, 3, (), ("AfterExtraTime",))
    if final is None:
        final = _select_result(results, 4, (), ("AfterPenalties",))
    half = _select_result(results, 1, ("half", "halbzeit", "half-time"), ("HalfTime",))

    kickoff = _parse_datetime(
        match.get("matchDateTimeUTC") or match.get("matchDateTime"),
        match.get("timeZoneID"),
    )
    if kickoff is None:
        raise ValueError(f"Match {match_id} has no parseable kickoff timestamp; raw record retained for review")
    if _int(home.get("teamId")) is None or _int(away.get("teamId")) is None:
        raise ValueError(f"Match {match_id} has missing home/away team identifier; raw record retained for review")

    match_row = {
        "match_id": match_id,
        "league_shortcut": league_shortcut,
        "season_start_year": int(season_start_year),
        "matchday": matchday_id(match),
        "group_name": (match.get("group") or {}).get("groupName"),
        "group_id": _int((match.get("group") or {}).get("groupID")),
        "source_league_id": _int(match.get("leagueId")),
        "source_league_name": match.get("leagueName"),
        "timezone_id": match.get("timeZoneID"),
        "kickoff_utc": kickoff,
        "home_team_id": _int(home.get("teamId")),
        "away_team_id": _int(away.get("teamId")),
        "home_goals_ht": _int(half.get("pointsTeam1")) if half else None,
        "away_goals_ht": _int(half.get("pointsTeam2")) if half else None,
        "home_goals_ft": _int(final.get("pointsTeam1")) if final else None,
        "away_goals_ft": _int(final.get("pointsTeam2")) if final else None,
        "is_finished": _bool(match.get("matchIsFinished")),
        "attendance": _int(match.get("numberOfViewers")),
        "venue_id": _int(venue.get("locationID")),
        "last_update_utc": _parse_datetime(match.get("lastUpdateDateTime"), match.get("timeZoneID")),
    }

    teams = []
    for item in (home, away):
        team_id = _int(item.get("teamId"))
        if team_id is not None:
            teams.append({
                "team_id": team_id,
                "team_name": str(item.get("teamName") or f"Unknown team {team_id}"),
                "short_name": item.get("shortName"),
                "icon_url": item.get("teamIconUrl"),
                "team_group_name": item.get("teamGroupName"),
                "tla": item.get("tla"),
                "wikidata_id": item.get("wikidataId"),
            })
    venues = []
    venue_id = _int(venue.get("locationID"))
    if venue_id is not None:
        venues.append({"venue_id": venue_id, "city": venue.get("locationCity"), "stadium": venue.get("locationStadium")})

    goals = []
    # OpenLigaDB's current Goal schema explicitly marks scoreTeam1/scoreTeam2 nullable.
    # scoringTeamId can safely reconstruct a missing running score only while the prior
    # score sequence is known. If it is not known, retain NULL rather than inventing data.
    running_home: int | None = 0
    running_away: int | None = 0
    for goal in match.get("goals") or []:
        goal_id = _int(goal.get("goalID"))
        if goal_id is None:
            raise ValueError(f"Goal event in match {match_id} has no valid goalID; raw match retained for review")

        score_home = _int(goal.get("scoreTeam1"))
        score_away = _int(goal.get("scoreTeam2"))
        scoring_team_id = _int(goal.get("scoringTeamId"))
        reconstructed = False

        inferred_home = inferred_away = None
        if running_home is not None and running_away is not None:
            if scoring_team_id == _int(home.get("teamId")):
                inferred_home, inferred_away = running_home + 1, running_away
            elif scoring_team_id == _int(away.get("teamId")):
                inferred_home, inferred_away = running_home, running_away + 1

        if score_home is None and inferred_home is not None:
            score_home = inferred_home
            reconstructed = True
        if score_away is None and inferred_away is not None:
            score_away = inferred_away
            reconstructed = True

        # Keep the next event's baseline only when the complete score is known.
        if score_home is not None and score_away is not None:
            running_home, running_away = score_home, score_away
        else:
            running_home = running_away = None

        goals.append({
            "goal_id": goal_id,
            "match_id": match_id,
            "minute": _goal_minute(goal.get("matchMinute")),
            "scorer_id": _int(goal.get("goalGetterID")),
            "scorer_name": goal.get("goalGetterName"),
            "scoring_team_id": scoring_team_id,
            "score_home_after": score_home,
            "score_away_after": score_away,
            "score_is_reconstructed": reconstructed,
            "is_penalty": _bool(goal.get("isPenalty")),
            "is_own_goal": _bool(goal.get("isOwnGoal")),
            "is_overtime": _bool(goal.get("isOvertime")),
            "event_comment": goal.get("comment"),
        })
    return match_row, teams, venues, goals


def parse_match_results(match: dict[str, Any]) -> list[dict[str, Any]]:
    """Preserve every source result (half-time, 90 minutes, extra time, penalties)."""
    match_id = _int(match.get("matchID"))
    if match_id is None:
        return []
    output: list[dict[str, Any]] = []
    for index, row in enumerate(match.get("matchResults") or [], start=1):
        if not isinstance(row, dict):
            continue
        order_id = _int(row.get("resultOrderID"))
        if order_id is None:
            order_id = index
        output.append({
            "match_id": match_id,
            "result_order_id": order_id,
            "source_result_id": _int(row.get("resultID")),
            "result_name": row.get("resultName"),
            "home_points": _int(row.get("pointsTeam1")),
            "away_points": _int(row.get("pointsTeam2")),
            "result_type_id": _int(row.get("resultTypeID")),
            "result_type_kind": row.get("resultTypeKind"),
            "result_description": row.get("resultDescription"),
            "raw_record": row,
        })
    return output



def parse_result_type_catalog(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Parse the global getresulttypes catalogue, not per-match result instances.

    This endpoint defines the stable mapping from result type ID to semantic kind.
    Historical MatchResult rows can reuse legacy numeric IDs with inconsistent meanings,
    so their ``resultTypeKind`` is kept on the individual fact_match_result row instead.
    """
    output: dict[int, dict[str, Any]] = {}
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        type_id = _int(row.get("id"))
        if type_id is None:
            continue
        output[type_id] = {
            "result_type_id": type_id,
            "result_type_name": row.get("name"),
            "result_type_kind": row.get("kind"),
            "raw_record": row,
        }
    return list(output.values())

def parse_available_group(match: dict[str, Any], league_shortcut: str, season_start_year: int) -> dict[str, Any] | None:
    """Return the matchday/group identity embedded in a match record."""
    group = match.get("group") or {}
    order_id = _int(group.get("groupOrderID") or group.get("groupOrderId"))
    if order_id is None:
        return None
    return {
        "league_shortcut": league_shortcut,
        "season_start_year": int(season_start_year),
        "group_order_id": order_id,
        "group_id": _int(group.get("groupID")),
        "group_name": group.get("groupName"),
        "raw_record": group,
    }


def parse_season(matches: list[dict], league_shortcut: str, season_start_year: int) -> dict[str, list[dict]]:
    output = {
        "matches": [], "teams": [], "venues": [], "goals": [],
        "match_results": [], "groups": [], "result_types": [], "competition_season": [],
    }
    for match in matches or []:
        match_row, teams, venues, goals = parse_match(match, league_shortcut, season_start_year)
        output["matches"].append(match_row)
        output["teams"].extend(teams)
        output["venues"].extend(venues)
        output["goals"].extend(goals)
        output["match_results"].extend(parse_match_results(match))
        group_row = parse_available_group(match, league_shortcut, season_start_year)
        if group_row is not None:
            output["groups"].append(group_row)
        if _int(match.get("leagueId")) is not None:
            output["competition_season"].append({
                "league_shortcut": league_shortcut,
                "season_start_year": int(season_start_year),
                "source_league_id": _int(match.get("leagueId")),
                "source_league_name": match.get("leagueName"),
                "source_league_season": _int(match.get("leagueSeason")),
                "raw_record": {
                    "leagueId": match.get("leagueId"),
                    "leagueName": match.get("leagueName"),
                    "leagueSeason": match.get("leagueSeason"),
                    "leagueShortcut": match.get("leagueShortcut"),
                },
            })
    output["matches"] = list({r["match_id"]: r for r in output["matches"]}.values())
    output["teams"] = list({r["team_id"]: r for r in output["teams"]}.values())
    output["venues"] = list({r["venue_id"]: r for r in output["venues"]}.values())
    output["goals"] = list({r["goal_id"]: r for r in output["goals"]}.values())
    output["match_results"] = list({(r["match_id"], r["result_order_id"]): r for r in output["match_results"]}.values())
    output["groups"] = list({(r["league_shortcut"], r["season_start_year"], r["group_order_id"]): r for r in output["groups"]}.values())
    output["competition_season"] = list({(r["league_shortcut"], r["season_start_year"]): r for r in output["competition_season"]}.values())
    return output


def parse_official_table(rows: list[dict], league_shortcut: str, season_start_year: int) -> list[dict]:
    """Parse an OpenLigaDB table and flag an all-zero historical placeholder.

    The API schema does not contain a rank field. ``official_rank`` is therefore
    populated only if a future/alternate response actually supplies ``rank``.
    A table where every team's standings statistics are zero is not a usable
    ground-truth table for a season whose matches have already been played.
    The raw response remains preserved in data/raw.
    """
    rows = rows or []
    statistic_fields = (
        "points", "matches", "won", "draw", "lost", "goals",
        "opponentGoals", "goalDiff",
    )
    all_zero_placeholder = bool(rows) and all(
        all((_int(row.get(field)) or 0) == 0 for field in statistic_fields)
        for row in rows
    )
    status = "SOURCE_UNUSABLE_ALL_ZERO" if all_zero_placeholder else "VALID"

    result = []
    for row in rows:
        team_id = _int(row.get("teamInfoId") or row.get("teamId"))
        if team_id is None:
            raise ValueError("Official table row is missing teamInfoId")
        points = _int(row.get("points"))
        if points is None:
            raise ValueError(f"Official table row for team {team_id} is missing points")
        result.append({
            "league_shortcut": league_shortcut,
            "season_start_year": int(season_start_year),
            "team_id": team_id,
            # Keep the source values as returned, including zero placeholders.
            # The status prevents these values from being treated as ground truth.
            "official_points": points,
            # OpenLigaDB's documented BlTableTeam schema has no rank attribute.
            "official_rank": _int(row.get("rank")),
            "official_matches": _int(row.get("matches")),
            "official_goals_for": _int(row.get("goals")),
            "official_goals_against": _int(row.get("opponentGoals")),
            "official_wins": _int(row.get("won")),
            "official_draws": _int(row.get("draw")),
            "official_losses": _int(row.get("lost")),
            "official_data_status": status,
        })
    return result
