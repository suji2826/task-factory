# Support mutually exclusive options

Many CLIs have options that make no sense together (`--json` vs `--yaml`,
`--stdout` vs `--out FILE`). Click users currently have to write a
callback for every command to enforce this. Add first-class support for
declaring that options are mutually exclusive.

## Requirements

1. `click.Option` (and therefore `@click.option`) accepts a new keyword
   argument `exclusive_with`, a sequence of **parameter names** (the Python
   identifiers, e.g. `"yaml"` or `"out"`, not option strings). It is stored
   on the option as a tuple in the attribute `exclusive_with`. The default
   is an empty tuple.
2. The relation is symmetric: declaring `exclusive_with=["yaml"]` on
   `--json` is enough to forbid `--json` and `--yaml` together, whichever
   side declares it.
3. A value only counts as "provided" when its parameter source is the
   command line or an environment variable. Defaults, `default_map` values
   and prompts never cause a conflict.
4. When two exclusive options are both provided, the command fails with a
   `click.UsageError` (exit code 2) whose message is:

   `Option '<first>' cannot be used together with '<second>'.`

   - `<first>` is the parameter that comes first in the command's
     parameter list (declaration order), regardless of the order the user
     typed them in.
   - Each option is displayed by its longest option string (for
     `-j/--json` that is `--json`). A positional argument listed in
     `exclusive_with` is displayed by its human readable name (e.g. `SRC`),
     so `Option '--stdin' cannot be used together with 'SRC'.`
5. The check runs after all parameters have been parsed and is skipped
   during resilient parsing (e.g. shell completion). `--help` keeps
   working.
6. If `exclusive_with` names a parameter that does not exist on the
   command, invoking the command raises a `TypeError` that mentions the
   unknown name.
7. It must work for commands attached to groups.

Existing behaviour and the existing test suite must remain unchanged.
