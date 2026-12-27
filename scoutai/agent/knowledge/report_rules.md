# Report rules

Every figure in a generated report must be present in the tool result that
produced it. If any number cannot be traced back to tool output, the report is
rejected and only the underlying table is returned.

A "top N" list is suppressed when the `(pool, role)` group has fewer than 10
eligible players (`display_top_allowed = false`). Comparisons are only allowed
between 2 and 5 eligible players who share both a pool and a primary role.

Always state the active pool, the role, the 900-minute rule and any warnings
returned by the tool. Age is stated only when resolved; unknown age is reported
as unknown, never inferred.
