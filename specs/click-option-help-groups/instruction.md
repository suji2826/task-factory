# Group options into named sections in `--help`

Commands with many options produce one long, hard-to-scan "Options:"
list. Add a way to place options under their own titled sections in the
generated help page.

## Requirements

1. `click.Option` (and therefore `@click.option`) accepts a new keyword
   argument `help_group: str | None = None`, stored on the option as the
   attribute `help_group`.
2. In help output (`Command.format_options`):
   - Options whose `help_group` is `None` (including the automatic
     `--help` option) stay in the default `Options:` section, which is
     written first, exactly as today.
   - Every distinct `help_group` value gets its own section, written after
     the default section. The section title is the `help_group` string
     used verbatim (e.g. `help_group="Network options"` produces a
     `Network options:` heading).
   - Sections appear in the order in which their first visible option
     appears in the command's parameter list. Within a section, options
     keep their declaration order.
   - Each section is formatted like the existing `Options:` section (a
     definition list, with columns aligned within that section).
   - Hidden options are never listed; a group that has only hidden
     options produces no section.
   - If no option is in the default section (e.g. every option is grouped
     and the help option is disabled), the `Options:` heading is omitted.
3. For groups, the `Commands:` section still comes after all option
   sections.
4. Commands that do not use `help_group` must produce byte-for-byte the
   same help output as before. Parsing behaviour is not affected.

Example:

```
Usage: cli [OPTIONS] COMMAND [ARGS]...

Options:
  -v, --verbose
  --help         Show this message and exit.

Network options:
  --host TEXT     Host.
  --port INTEGER  Port.

Commands:
  sub  Sub.
```

Existing behaviour and the existing test suite must remain unchanged.
