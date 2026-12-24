# Boiler guard

The guard samples the boiler every 10 ms and shuts the burner valve.

## Rules

- The valve must close within 200 ms after the pressure
  goes above 3.5 bar. It never reopens by itself.
- After a trip the operator presses `RESET`; the burner may start again after 5 s (`BG_HOLD_MS`).

| Limit | Value |
|---|---|
| Flame loss | longer than 40 ms closes the valve; 39 ms is tolerated |

```text
if pressure > 3.5: must_close()
```
