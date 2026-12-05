# Add command aliases to groups

Users of tools like `git` and `docker` expect short aliases (`ls` for
`list`, `rm` for `remove`). Add support for declaring aliases on a
command so that a `click.Group` can dispatch to it by any of its aliases.

## Requirements

1. `click.Command` accepts a new keyword argument
   `aliases: Sequence[str] | None = None`, stored as a tuple in the
   attribute `aliases` (empty tuple by default). Because the decorators
   pass keyword arguments through, `@group.command(aliases=["ls"])` and
   `click.Command("deploy", aliases=["d"])` + `group.add_command(...)`
   must both work.
2. `Group.get_command(ctx, name)` returns the command registered under
   `name`; if there is none, it returns the registered command that has
   `name` among its aliases; otherwise `None`. A registered command name
   always wins over another command's alias.
3. When a subcommand is resolved through an alias, the group behaves as if
   the registered name had been typed: `ctx.invoked_subcommand`, the
   sub-context's `info_name`, and the usage line of the subcommand's help
   (`Usage: cli remove [OPTIONS]`) all use the registered name. Aliases
   also work in chained groups (where the sub-context's `info_name` is
   again the registered name; `invoked_subcommand` stays `"*"` as today).
   If the same command object is registered under several names, an alias
   resolves to the name it was registered under first.
4. `Group.list_commands` keeps returning only registered names (no
   aliases).
5. In the group's help page, a command with aliases is listed as
   `name (alias1, alias2)` in the `Commands:` section, with the help
   column aligned as usual, for example:

   ```
   Commands:
     list (ls, l)  List things.
     remove (rm)   Remove things.
     status        Show status.
   ```
6. Unknown names still fail with `No such command '<name>'.`

Existing behaviour and the existing test suite must remain unchanged.
