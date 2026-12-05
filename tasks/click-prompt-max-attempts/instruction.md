# Limit the number of invalid answers at a prompt

`click.prompt` (and options declared with `prompt=True`) currently
re-ask forever when the user keeps typing invalid values. In scripts and
CI this can hang a job, and for secrets it allows unlimited guessing. Add
an optional limit on the number of invalid answers.

## Requirements

### `click.prompt`

1. Add a keyword argument `max_attempts: int | None = None`.
   - `None` keeps today's behaviour (ask until a valid value is given).
   - A value smaller than 1 raises `ValueError("max_attempts must be at
     least 1.")` immediately, before anything is prompted.
2. Each of the following counts as one **invalid attempt**:
   - an answer whose conversion fails (the existing
     `Error: ...` / `Error: The value you entered was invalid.` message is
     still printed first);
   - a confirmation (`confirmation_prompt`) that does not match (the
     existing `Error: The two entered values do not match.` message is
     still printed first).

   Pressing Enter on an empty answer when there is no default is **not**
   an attempt (the prompt simply repeats, as today).
3. When the number of invalid attempts reaches `max_attempts`, print
   `Error: Giving up after {count} invalid attempts.` (singular
   `Error: Giving up after 1 invalid attempt.` when the count is 1) to the
   same stream as the other prompt errors (respecting `err=`), then raise
   `click.Abort`. Run under a command, this results in Click's usual
   `Aborted!` and exit code 1.

### `click.Option`

4. `click.Option` / `@click.option` accept `prompt_max_attempts: int |
   None = None`, stored in the attribute `prompt_max_attempts`. A value
   smaller than 1 raises a `ValueError` whose message mentions
   `prompt_max_attempts` when the option is created.
5. When the option prompts for its value, the limit is passed on to the
   prompt so that the behaviour above applies.

Example (`--age`, `type=int`, `prompt=True`, `prompt_max_attempts=2`, user
types `x` then `y`):

```
Age: x
Error: 'x' is not a valid integer.
Age: y
Error: 'y' is not a valid integer.
Error: Giving up after 2 invalid attempts.
Aborted!
```

Existing behaviour and the existing test suite must remain unchanged.
