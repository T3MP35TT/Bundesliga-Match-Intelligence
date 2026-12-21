# SQL Analysis Queries — Project 2

This document contains the complete assignment SQL query source. The canonical executable file is `sql/03_analysis_queries.sql`; this document mirrors it for submission convenience. Query 18's actual EXPLAIN ANALYZE before/after execution is performed by `scripts/performance_benchmark.py`, which manages and restores the dedicated indexes and records real timings.

```sql
-- All 18 required analytical tasks from the Project 2 brief.
-- Run against PostgreSQL after src.pipeline has loaded the warehouse.

-- 01. Rebuild every final league table (3/1/0) and identify champions.
WITH totals AS (
  SELECT league_shortcut, season_start_year, team_id,
         COUNT(*) played, COUNT(*) FILTER (WHERE result='W') wins,
         COUNT(*) FILTER (WHERE result='D') draws, COUNT(*) FILTER (WHERE result='L') losses,
         SUM(goals_for) goals_for, SUM(goals_against) goals_against, SUM(points) points
  FROM fact_team_match GROUP BY 1,2,3
), ranked AS (
  SELECT *, goals_for-goals_against goal_difference,
         RANK() OVER (PARTITION BY league_shortcut,season_start_year
                      ORDER BY points DESC, goals_for-goals_against DESC, goals_for DESC) final_rank
  FROM totals
)
SELECT *, final_rank=1 AS champion FROM ranked
ORDER BY league_shortcut,season_start_year,final_rank,team_id;

-- 02. Home win, draw and away win percentages by season.
SELECT league_shortcut,season_start_year,COUNT(*) matches,
       100.0*COUNT(*) FILTER (WHERE home_goals_ft>away_goals_ft)/COUNT(*) home_win_pct,
       100.0*COUNT(*) FILTER (WHERE home_goals_ft=away_goals_ft)/COUNT(*) draw_pct,
       100.0*COUNT(*) FILTER (WHERE home_goals_ft<away_goals_ft)/COUNT(*) away_win_pct
FROM fact_match WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
GROUP BY 1,2 ORDER BY 1,2;

-- 03. 2020/21 home advantage versus adjacent seasons. NULL and zero attendance are shown separately.
SELECT league_shortcut,season_start_year,
       CASE WHEN attendance=0 THEN 'ZERO_ATTENDANCE' WHEN attendance IS NULL THEN 'MISSING_ATTENDANCE' ELSE 'ATTENDANCE_RECORDED' END attendance_group,
       COUNT(*) matches,
       100.0*COUNT(*) FILTER (WHERE home_goals_ft>away_goals_ft)/COUNT(*) home_win_pct
FROM fact_match WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
  AND season_start_year BETWEEN 2018 AND 2022
GROUP BY 1,2,3 ORDER BY 1,2,3;

-- 04a. Goals per match by season.
SELECT league_shortcut,season_start_year,COUNT(*) matches,
       SUM(home_goals_ft+away_goals_ft) total_goals,
       AVG(home_goals_ft+away_goals_ft)::numeric(6,3) goals_per_match
FROM fact_match WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
GROUP BY 1,2 ORDER BY 1,2;

-- 04b. Goals by 15-minute bucket (recorded added-time minutes fall in 46-60 or 91+ buckets).
-- All provider goal events are counted; UNKNOWN minutes are kept visible and source coverage is reported by DQ.
SELECT CASE WHEN minute IS NULL THEN 'UNKNOWN' WHEN minute<=15 THEN '01-15' WHEN minute<=30 THEN '16-30'
            WHEN minute<=45 THEN '31-45' WHEN minute<=60 THEN '46-60'
            WHEN minute<=75 THEN '61-75' WHEN minute<=90 THEN '76-90' ELSE '91+' END minute_bucket,
       COUNT(*) goals
FROM fact_goal GROUP BY 1
ORDER BY MIN(COALESCE(minute,999));

-- 05. Teams that trailed at halftime but won; probability of winning when leading at halftime.
WITH halftime AS (
  SELECT *, CASE WHEN home_goals_ht>away_goals_ht THEN 'H'
                 WHEN home_goals_ht<away_goals_ht THEN 'A' ELSE 'D' END half_leader,
            CASE WHEN home_goals_ft>away_goals_ft THEN 'H'
                 WHEN home_goals_ft<away_goals_ft THEN 'A' ELSE 'D' END full_result
  FROM fact_match WHERE is_finished AND home_goals_ht IS NOT NULL AND away_goals_ht IS NOT NULL
    AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
)
SELECT COUNT(*) FILTER (WHERE half_leader='H' AND full_result='A'
                         OR half_leader='A' AND full_result='H') trailing_team_wins,
       COUNT(*) FILTER (WHERE half_leader='H' AND full_result='H'
                         OR half_leader='A' AND full_result='A') matches_leader_won,
       COUNT(*) FILTER (WHERE half_leader IN ('H','A')) matches_with_half_leader,
       COUNT(*) FILTER (WHERE half_leader IN ('H','A') AND full_result=half_leader)::numeric /
         NULLIF(COUNT(*) FILTER (WHERE half_leader IN ('H','A')),0) probability_leading_team_wins
FROM halftime;


-- 06. Biggest two-goal comeback.
-- Only matches with a complete, chronologically valid goal-score sequence are eligible.
WITH ordered_goals AS (
  SELECT g.*, m.league_shortcut, m.season_start_year, m.kickoff_utc,
         m.home_team_id, m.away_team_id, m.home_goals_ft, m.away_goals_ft,
         ROW_NUMBER() OVER (PARTITION BY g.match_id ORDER BY g.minute, g.goal_id) AS event_number,
         COALESCE(LAG(g.score_home_after) OVER (PARTITION BY g.match_id ORDER BY g.minute, g.goal_id),0) AS prev_home,
         COALESCE(LAG(g.score_away_after) OVER (PARTITION BY g.match_id ORDER BY g.minute, g.goal_id),0) AS prev_away
  FROM fact_goal g JOIN fact_match m USING(match_id)
  WHERE m.is_finished AND m.home_goals_ft IS NOT NULL AND m.away_goals_ft IS NOT NULL
    AND g.minute IS NOT NULL AND g.score_home_after IS NOT NULL AND g.score_away_after IS NOT NULL
), reliable_matches AS (
  SELECT match_id, league_shortcut, season_start_year, kickoff_utc, home_team_id, away_team_id,
         home_goals_ft, away_goals_ft
  FROM ordered_goals
  GROUP BY match_id, league_shortcut, season_start_year, kickoff_utc, home_team_id, away_team_id,
           home_goals_ft, away_goals_ft
  HAVING COUNT(*) = home_goals_ft + away_goals_ft
     AND COUNT(*) FILTER (WHERE score_home_after + score_away_after <> event_number
                           OR score_home_after < prev_home OR score_away_after < prev_away) = 0
     AND (ARRAY_AGG(score_home_after ORDER BY minute DESC, goal_id DESC))[1] = home_goals_ft
     AND (ARRAY_AGG(score_away_after ORDER BY minute DESC, goal_id DESC))[1] = away_goals_ft
), comeback_candidates AS (
  SELECT m.match_id,m.league_shortcut,m.season_start_year,m.kickoff_utc,
         m.home_team_id AS comeback_team,'HOME' AS side,
         MAX(g.score_away_after-g.score_home_after) AS max_deficit,
         m.home_goals_ft AS winner_goals,m.away_goals_ft AS loser_goals
  FROM reliable_matches m JOIN ordered_goals g USING(match_id)
  WHERE m.home_goals_ft>m.away_goals_ft
  GROUP BY m.match_id,m.league_shortcut,m.season_start_year,m.kickoff_utc,
           m.home_team_id,m.home_goals_ft,m.away_goals_ft
  UNION ALL
  SELECT m.match_id,m.league_shortcut,m.season_start_year,m.kickoff_utc,
         m.away_team_id,'AWAY',MAX(g.score_home_after-g.score_away_after),
         m.away_goals_ft,m.home_goals_ft
  FROM reliable_matches m JOIN ordered_goals g USING(match_id)
  WHERE m.away_goals_ft>m.home_goals_ft
  GROUP BY m.match_id,m.league_shortcut,m.season_start_year,m.kickoff_utc,
           m.away_team_id,m.away_goals_ft,m.home_goals_ft
)
SELECT * FROM comeback_candidates WHERE max_deficit>=2
ORDER BY max_deficit DESC,(winner_goals-loser_goals) DESC,kickoff_utc LIMIT 1;

-- 07. Recorded goals after minute 85 that changed the lead state.
-- Exclude incomplete, unordered or non-reconciling provider event sequences.
WITH ordered_goals AS (
  SELECT g.*,m.home_team_id,m.away_team_id,m.league_shortcut,m.season_start_year,
         m.home_goals_ft,m.away_goals_ft,
         ROW_NUMBER() OVER(PARTITION BY g.match_id ORDER BY g.minute,g.goal_id) event_number,
         COALESCE(LAG(g.score_home_after) OVER(PARTITION BY g.match_id ORDER BY g.minute,g.goal_id),0) before_home,
         COALESCE(LAG(g.score_away_after) OVER(PARTITION BY g.match_id ORDER BY g.minute,g.goal_id),0) before_away
  FROM fact_goal g JOIN fact_match m USING(match_id)
  WHERE m.is_finished AND m.home_goals_ft IS NOT NULL AND m.away_goals_ft IS NOT NULL
    AND g.minute IS NOT NULL AND g.score_home_after IS NOT NULL AND g.score_away_after IS NOT NULL
), reliable_matches AS (
  SELECT match_id,home_goals_ft,away_goals_ft
  FROM ordered_goals GROUP BY match_id,home_goals_ft,away_goals_ft
  HAVING COUNT(*)=home_goals_ft+away_goals_ft
     AND COUNT(*) FILTER(WHERE score_home_after+score_away_after<>event_number
                          OR score_home_after<before_home OR score_away_after<before_away)=0
     AND (ARRAY_AGG(score_home_after ORDER BY minute DESC,goal_id DESC))[1]=home_goals_ft
     AND (ARRAY_AGG(score_away_after ORDER BY minute DESC,goal_id DESC))[1]=away_goals_ft
), changed AS (
 SELECT g.*,CASE WHEN before_home>before_away THEN 'H' WHEN before_home<before_away THEN 'A' ELSE 'D' END before_state,
           CASE WHEN score_home_after>score_away_after THEN 'H'
                WHEN score_home_after<score_away_after THEN 'A' ELSE 'D' END after_state
 FROM ordered_goals g JOIN reliable_matches r USING(match_id)
 WHERE g.minute>85
)
SELECT * FROM changed WHERE before_state<>after_state
ORDER BY minute DESC,match_id,goal_id;

-- 08. Top 10 scorers per season and penalty share.
-- Own goals count for the match score but are not credited to the own-goal player here.
-- Exclude matches whose event count does not reconcile or whose non-own-goal scorer identity is incomplete.
WITH reliable_matches AS (
 SELECT m.match_id,m.league_shortcut,m.season_start_year
 FROM fact_match m JOIN fact_goal g USING(match_id)
 WHERE m.is_finished AND m.home_goals_ft IS NOT NULL AND m.away_goals_ft IS NOT NULL
 GROUP BY m.match_id,m.league_shortcut,m.season_start_year,m.home_goals_ft,m.away_goals_ft
 HAVING COUNT(*)=m.home_goals_ft+m.away_goals_ft
    AND COUNT(*) FILTER(WHERE NOT g.is_own_goal AND (g.scorer_id IS NULL OR g.scorer_id=0 OR NULLIF(BTRIM(g.scorer_name),'') IS NULL))=0
), scorer AS (
 SELECT m.league_shortcut,m.season_start_year,g.scorer_id,g.scorer_name,
        COUNT(*) goals,COUNT(*) FILTER(WHERE g.is_penalty) penalties
 FROM fact_goal g JOIN reliable_matches m USING(match_id)
 WHERE NOT g.is_own_goal
 GROUP BY 1,2,3,4
), ranked AS (
 SELECT *,penalties::numeric/NULLIF(goals,0) penalty_share,
        ROW_NUMBER() OVER(PARTITION BY league_shortcut,season_start_year ORDER BY goals DESC,scorer_name) scorer_rank
 FROM scorer
)
SELECT * FROM ranked WHERE scorer_rank<=10
ORDER BY league_shortcut,season_start_year,scorer_rank;

-- 09a. Average attendance by stadium.
SELECT v.city,v.stadium,COUNT(*) matches,AVG(m.attendance)::numeric(12,1) avg_attendance
FROM fact_match m JOIN dim_venue v USING(venue_id)
WHERE m.is_finished AND m.attendance IS NOT NULL
GROUP BY v.city,v.stadium ORDER BY avg_attendance DESC;

-- 09b. Correlation between attendance and home points (NULL attendance omitted explicitly).
SELECT corr(attendance,CASE WHEN home_goals_ft>away_goals_ft THEN 3
                            WHEN home_goals_ft=away_goals_ft THEN 1 ELSE 0 END) attendance_home_points_corr
FROM fact_match WHERE is_finished AND attendance IS NOT NULL
  AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL;

-- 10. Matchday with the most goals in the historical dataset.
SELECT league_shortcut,season_start_year,matchday,
       SUM(home_goals_ft+away_goals_ft) goals,COUNT(*) matches
FROM fact_match WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL
GROUP BY 1,2,3 ORDER BY goals DESC LIMIT 1;

-- 11. Official versus computed table exceptions. Only VALID source snapshots
-- are comparable. SOURCE_UNUSABLE_ALL_ZERO rows are not points deductions.
SELECT * FROM table_validation
WHERE official_data_status='VALID' AND points_diff<>0
ORDER BY league_shortcut,season_start_year,ABS(points_diff) DESC;

-- 11b. Official table snapshots that cannot be used as ground truth.
SELECT league_shortcut,season_start_year,official_data_status,
       COUNT(*) AS team_rows, MAX(exception_reason) AS explanation
FROM table_validation
WHERE official_data_status<>'VALID'
GROUP BY league_shortcut,season_start_year,official_data_status
ORDER BY league_shortcut,season_start_year;

-- 12. Goal-event reconciliation percentage and mismatching matches.
-- This compares volunteer-maintained event rows to authoritative full-time score totals;
-- do not manufacture missing event rows to force the percentage to zero.
WITH counts AS (
 SELECT m.match_id,m.home_goals_ft+m.away_goals_ft expected_goals,COUNT(g.goal_id) event_goals
 FROM fact_match m LEFT JOIN fact_goal g USING(match_id)
 WHERE m.is_finished AND m.home_goals_ft IS NOT NULL AND m.away_goals_ft IS NOT NULL
 GROUP BY m.match_id,m.home_goals_ft,m.away_goals_ft
)
SELECT COUNT(*) total_matches,
       COUNT(*) FILTER(WHERE expected_goals=event_goals) reconciled_matches,
       COUNT(*) FILTER(WHERE expected_goals<>event_goals) mismatches,
       COUNT(*) FILTER(WHERE event_goals<expected_goals) too_few_goal_events,
       COUNT(*) FILTER(WHERE event_goals>expected_goals) too_many_goal_events,
       100.0*COUNT(*) FILTER(WHERE expected_goals<>event_goals)/NULLIF(COUNT(*),0) mismatch_pct,
       100.0*COUNT(*) FILTER(WHERE expected_goals=event_goals)/NULLIF(COUNT(*),0) reconciliation_pct
FROM counts;

-- 13. Longest unbeaten streak per team across seasons (gaps-and-islands).
WITH all_matches AS (
 SELECT *,ROW_NUMBER() OVER(PARTITION BY team_id ORDER BY kickoff_utc,match_id) all_rn
 FROM fact_team_match
), unbeaten AS (
 SELECT *,ROW_NUMBER() OVER(PARTITION BY team_id ORDER BY kickoff_utc,match_id) unbeaten_rn
 FROM all_matches WHERE result IN ('W','D')
), islands AS (
 SELECT *,all_rn-unbeaten_rn streak_group FROM unbeaten
), streaks AS (
 SELECT team_id,MIN(kickoff_utc) streak_start,MAX(kickoff_utc) streak_end,COUNT(*) unbeaten_matches
 FROM islands GROUP BY team_id,streak_group
), ranked_streaks AS (
 SELECT *,ROW_NUMBER() OVER(PARTITION BY team_id ORDER BY unbeaten_matches DESC,streak_start) team_streak_rank
 FROM streaks
)
SELECT s.team_id,t.team_name,s.streak_start,s.streak_end,s.unbeaten_matches
FROM ranked_streaks s JOIN dim_team t USING(team_id)
WHERE team_streak_rank=1
ORDER BY unbeaten_matches DESC,t.team_name;

-- 14. Rolling last-five-match points for every team.
SELECT team_id,league_shortcut,season_start_year,kickoff_utc,match_id,result,points,
       SUM(points) OVER(PARTITION BY team_id ORDER BY kickoff_utc,match_id
                        ROWS BETWEEN 4 PRECEDING AND CURRENT ROW) points_last_5
FROM fact_team_match ORDER BY team_id,kickoff_utc,match_id;

-- 15. Promoted teams: compare first-season Bundesliga points with their final 2. Bundesliga Elo before promotion.
WITH promotions AS (
 SELECT DISTINCT b1.team_id,b1.season_start_year promotion_season
 FROM fact_team_match b1
 WHERE b1.league_shortcut='bl1'
   AND EXISTS (SELECT 1 FROM fact_team_match b2 WHERE b2.team_id=b1.team_id
               AND b2.league_shortcut='bl2' AND b2.season_start_year=b1.season_start_year-1)
), first_bl1_points AS (
 SELECT p.team_id,p.promotion_season,SUM(tm.points) first_season_points
 FROM promotions p JOIN fact_team_match tm ON tm.team_id=p.team_id AND tm.league_shortcut='bl1'
   AND tm.season_start_year=p.promotion_season GROUP BY p.team_id,p.promotion_season
), pre_promotion_elo AS (
 SELECT p.team_id,p.promotion_season,e.rating_after,
        ROW_NUMBER() OVER(PARTITION BY p.team_id,p.promotion_season ORDER BY m.kickoff_utc DESC,m.match_id DESC) rn
 FROM promotions p JOIN fact_match m ON (m.home_team_id=p.team_id OR m.away_team_id=p.team_id)
 JOIN elo_rating e ON e.match_id=m.match_id AND e.team_id=p.team_id
 WHERE m.league_shortcut='bl2' AND m.season_start_year=p.promotion_season-1
)
SELECT p.team_id,t.team_name,p.promotion_season,p.first_season_points,e.rating_after pre_promotion_elo
FROM first_bl1_points p JOIN dim_team t USING(team_id)
LEFT JOIN pre_promotion_elo e ON e.team_id=p.team_id AND e.promotion_season=p.promotion_season AND e.rn=1
ORDER BY p.promotion_season,p.first_season_points DESC;

-- 16. Ten highest Elo ratings ever reached, with match date.
SELECT e.team_id,t.team_name,e.rating_after,m.kickoff_utc,m.league_shortcut,m.season_start_year
FROM elo_rating e JOIN fact_match m USING(match_id) JOIN dim_team t USING(team_id)
ORDER BY e.rating_after DESC LIMIT 10;

-- 17. Share of test-season matches in which the Elo favourite won (draw outcomes are not a win).
WITH favourite AS (
 SELECT p.*,CASE WHEN p.p_home>=p.p_away THEN 'H' ELSE 'A' END favourite_side
 FROM model_prediction p JOIN fact_match m USING(match_id)
 WHERE p.is_test AND p.actual_outcome IS NOT NULL
)
SELECT COUNT(*) FILTER(WHERE actual_outcome=favourite_side)::numeric/NULLIF(COUNT(*),0) favourite_win_share,
       COUNT(*) matches_evaluated,
       COUNT(*) FILTER(WHERE actual_outcome='D') draws
FROM favourite;

-- 18. Query 14 performance comparison.
-- Run: python scripts/performance_benchmark.py
-- It removes only the two dedicated form indexes for the baseline, captures
-- EXPLAIN (ANALYZE, BUFFERS), creates the covering partial indexes, captures
-- the second plan, restores the indexes in a finally block, and writes measured
-- times/plans to reports/performance_benchmark.md. Do not invent timings.

```
