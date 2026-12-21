"""Model evaluation, data quality monitoring and SQL exploration."""
from sections.common import render_section

render_section(
    "Research Workbench",
    "Evaluate model accuracy and probability calibration, monitor data quality and explore the analytical warehouse with SQL.",
    "ANALYTICS & GOVERNANCE",
    [
        ("Model Performance", "analysis_pages/7_Model_Report_Card.py"),
        ("Data Health", "analysis_pages/8_Data_Health.py"),
        ("SQL Lab", "analysis_pages/12_SQL_Lab.py"),
    ],
)
