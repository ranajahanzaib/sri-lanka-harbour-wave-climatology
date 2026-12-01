# High-wave thresholds

The current threshold explorer filters daily source records at a user-selected numeric threshold. It lists dates and original model/snapshot metadata. It does not infer precise subdaily event durations, bridge missing dates, or calculate return levels. Consecutive threshold days can be grouped with `detect_daily_events` in `scripts/science.py`; a missing day or missing value always ends an event. Severity for these daily records is the sum of daily exceedances above the chosen threshold and must not be treated as energy or a physical hazard index.

Use is for historical scientific exploration only, not vessel clearance or operational safety decisions.
