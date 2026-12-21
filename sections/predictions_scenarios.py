"""Match forecasts, season outlook and home-advantage research."""
from sections.common import render_section

render_section(
    "Predictions & Scenarios",
    "Compare match forecasts, expected goals, team form and full-season simulations, then test alternative outcomes.",
    "PREDICTIVE INTELLIGENCE",
    [
        ("Match Predictor", "analysis_pages/4_Match_Predictor.py"),
        ("Season Outlook", "analysis_pages/5_Title_Race.py"),
        ("Home Advantage", "analysis_pages/6_Home_Advantage_Lab.py"),
    ],
)
