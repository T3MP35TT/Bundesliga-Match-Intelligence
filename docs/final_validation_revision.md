# Final validation revision

This revision fixes the acceptance failure found during the previous live run.

## Model Report Card

A zero modal-draw rate is a classification diagnostic, not an automatic probability-calibration failure. The model can assign a meaningful probability to draws while home or away remains the largest individual class probability. The report now compares actual draw frequency with mean predicted draw probability, shows their marginal calibration gap, and retains the class-specific reliability chart and multiclass proper scoring rules.

Accuracy and Elo-favourite win share remain independently calculated. They may coincide when a draw is never the highest-probability class.

## Quality reporting

The model evaluation contract now persists nine metrics for each split, including actual draw frequency and the draw probability gap. Goal-sequence DQ details distinguish unknown minutes/missing scores from non-monotonic running-score sequences.

## Streamlit compatibility

Deprecated `use_container_width` arguments were replaced with the supported `width="stretch"` / `width="content"` API.

## Performance benchmark

The benchmark keeps actual measured before/after timings. If the after-index plan is slower on this small dataset, the report explicitly says that a speed improvement was not demonstrated; it does not claim an optimization win.
