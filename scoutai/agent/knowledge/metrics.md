# Metric definitions and known limitations

Per-90 values are raw counts divided by played minutes and multiplied by 90.
Ranking scores are the equal-weight mean of within-group percentiles (0-100);
lower-is-better metrics are inverted. `pct_*` is the percentile and
`contribution_*` is that metric's contribution to the final score.

Known limitations of the StatsBomb open event data used here:
- Aerial win rate is not computable; only `per90_aerial_losses` and head-action proxies exist.
- The `Cross` technique flag is empty; crosses are identified geometrically.
- No 360 / off-ball tracking data is present in these pools.
- Penalty shootouts are excluded from playing minutes.
- Market value, transfer fees, contracts, salaries and current-season (2026) data
  are not available in this source.

Numbers must always come from the deterministic tool output, never from this
knowledge base and never from the language model.
