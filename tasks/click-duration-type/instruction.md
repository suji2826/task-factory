# Add a `click.Duration` parameter type

Command-line tools often accept timeouts, intervals and retention periods
(`--timeout 1h30m`, `--interval 90s`). Today every Click user has to write
their own parser for these. Add a built-in parameter type that converts
such strings into `datetime.timedelta` objects.

## Requirements

1. Add a new parameter type class `Duration` in `click/types.py` and export
   it from the top-level package so that `click.Duration` works.
2. `click.Duration(min=None, max=None)` accepts optional inclusive bounds,
   given as `datetime.timedelta` objects.
3. The type's `name` is `"duration"` (so its help metavar is `DURATION`).
4. Accepted input format:
   - One or more `<integer><unit>` segments with **no separators**, e.g.
     `90s`, `1h30m`, `2d4h`, `1m500ms`, `1d2h3m4s5ms`.
   - Units: `d` (days), `h` (hours), `m` (minutes), `s` (seconds),
     `ms` (milliseconds). Units are lower-case only.
   - Each unit may appear at most once, and units must appear in that
     order (largest to smallest). `30m1h` and `1h1h` are invalid.
   - A bare non-negative integer (e.g. `45`) means seconds.
   - Leading and trailing whitespace is ignored. Anything else (empty
     string, decimals, signs, internal spaces, unknown units, a unit with
     no number) is invalid.
5. If the value is already a `datetime.timedelta`, return it unchanged
   (bounds still apply).
6. Error messages (raised through the normal `ParamType.fail` mechanism so
   that command-line usage produces a usage error with exit code 2):
   - invalid format: `{value!r} is not a valid duration.` (e.g.
     `'soon' is not a valid duration.`)
   - below `min`: `Duration {value} is shorter than the minimum {min}.`
   - above `max`: `Duration {value} is longer than the maximum {max}.`

   In the bound messages, `{value}`, `{min}` and `{max}` are the `str()` of
   the corresponding `timedelta`, e.g.
   `Duration 0:00:05 is shorter than the minimum 0:00:10.`
7. The type must work with defaults and environment variables like any
   other Click type.
8. Like the other built-in types, `to_info_dict()` must include the bounds:
   `{"param_type": "Duration", "name": "duration", "min": <min>, "max": <max>}`,
   and `repr(click.Duration())` must be `"Duration"`.

Existing behaviour and the existing test suite must remain unchanged.
