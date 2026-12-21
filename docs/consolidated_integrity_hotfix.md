# Consolidated Integrity Hotfix

This update consolidates the previously identified ETL, data-quality, modelling and simulation guardrails.

- Keeps the repaired result parser, historical all-zero official table status, missing-score handling and 90+x minute normalization.
- Preserves missing provider goal minutes as NULL and reports their count/percentage as a WARN.
- Keeps provider goal-event count mismatches visible as a WARN; it does not invent goal events.
- Runs source DQ checks before modelling and model/simulation checks only after those artifacts are actually produced. Empty Elo/simulation tables can no longer be marked as passing.
- Adds checks for Elo and prediction coverage, train/test time split, Brier metric availability, 18 clubs per simulation snapshot, probability mass and matchday coverage.
- Batches equal-kickoff matches so predictions at the same kickoff share the same pre-kickoff ratings.
- The normal full pipeline now produces a full matchday probability curve for the latest season in each league.
- Adds `--models-only` so an already-loaded database can run modelling, simulations and marts without re-reading the 32 raw season files or making API requests.

The provider-sourced limitations (missing goal minutes, goal event count mismatches, and the unusable BL2 2010 official table snapshot) remain explicit warnings rather than fabricated corrections.
