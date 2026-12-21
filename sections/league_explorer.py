"""League standings, clubs, team profiles and all competition fixtures."""
from sections.common import render_section

render_section(
    "League Explorer",
    "Explore Bundesliga standings, club form, team profiles and upcoming fixtures, then open any match for deeper analysis.",
    "COMPETITION INTELLIGENCE",
    [
        ("Standings", "analysis_pages/2_Time_Machine_Table.py"),
        ("Clubs", "analysis_pages/10_Club_Directory.py"),
        ("Team Profile", "analysis_pages/3_Team_Profile.py"),
        ("Match Explorer", "analysis_pages/9_Historical_Match_Explorer.py"),
        ("Matchday & Fixtures", "analysis_pages/13_Matchday_Fixtures.py"),
    ],
)
