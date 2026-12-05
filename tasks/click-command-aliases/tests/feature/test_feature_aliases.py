import click
from click.testing import CliRunner


def make_cli(chain=False):
    @click.group(chain=chain)
    def cli():
        pass

    @cli.command(aliases=["ls", "l"])
    @click.pass_context
    def list(ctx):
        """List things."""
        click.echo(f"list parent={ctx.parent.invoked_subcommand} info={ctx.info_name}")

    @cli.command("remove", aliases=["rm"])
    def remove():
        """Remove things."""
        click.echo("removed")

    @cli.command()
    def status():
        """Show status."""
        click.echo("status")

    return cli


def invoke(cli, args):
    return CliRunner().invoke(cli, args)


def test_invoke_by_alias():
    result = invoke(make_cli(), ["ls"])
    assert result.exit_code == 0, result.output
    assert result.output.strip() == "list parent=list info=list"


def test_invoke_by_second_alias_and_explicit_name():
    assert invoke(make_cli(), ["rm"]).output.strip() == "removed"
    assert invoke(make_cli(), ["remove"]).output.strip() == "removed"
    assert invoke(make_cli(), ["l"]).exit_code == 0


def test_aliases_attribute():
    cmd = click.Command("x", aliases=["y", "z"])
    assert cmd.aliases == ("y", "z")
    assert click.Command("x").aliases == ()


def test_get_command_resolves_alias():
    cli = make_cli()
    ctx = click.Context(cli)
    assert cli.get_command(ctx, "rm") is cli.commands["remove"]
    assert cli.get_command(ctx, "nope") is None


def test_list_commands_excludes_aliases():
    cli = make_cli()
    assert cli.list_commands(click.Context(cli)) == ["list", "remove", "status"]


def test_help_shows_aliases():
    out = invoke(make_cli(), ["--help"]).output
    assert "  list (ls, l)  List things.\n" in out
    assert "  remove (rm)   Remove things.\n" in out
    assert "  status        Show status.\n" in out


def test_unknown_command_error_unchanged():
    result = invoke(make_cli(), ["lx"])
    assert result.exit_code == 2
    assert "No such command 'lx'." in result.output


def test_subcommand_help_uses_registered_name():
    out = invoke(make_cli(), ["rm", "--help"]).output
    assert out.startswith("Usage: cli remove [OPTIONS]")


def test_real_command_name_wins_over_alias():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["st"])
    def stop():
        click.echo("stop")

    @cli.command()
    def st():
        click.echo("st")

    assert invoke(cli, ["st"]).output.strip() == "st"


def test_aliases_in_chained_group():
    result = invoke(make_cli(chain=True), ["rm", "ls"])
    assert result.exit_code == 0, result.output
    assert result.output.splitlines() == ["removed", "list parent=* info=list"]


def test_alias_via_add_command():
    @click.group()
    def cli():
        pass

    cmd = click.Command("deploy", aliases=["d"], callback=lambda: click.echo("ok"))
    cli.add_command(cmd)
    assert invoke(cli, ["d"]).output.strip() == "ok"


def test_command_registered_twice_reports_first_registered_name():
    @click.group()
    def cli():
        pass

    @click.command(aliases=["ls"])
    @click.pass_context
    def listing(ctx):
        click.echo(ctx.info_name)

    cli.add_command(listing, "list")
    cli.add_command(listing, "show")
    assert invoke(cli, ["ls"]).output.strip() == "list"
