import click
from click.testing import CliRunner


def make_cli():
    @click.group()
    @click.option("--host", help_group="Network options", help="Host.")
    @click.option("-v", "--verbose", is_flag=True)
    @click.option("--port", type=int, help_group="Network options", help="Port.")
    @click.option("--user", help_group="Auth options")
    @click.option("--secret", hidden=True, help_group="Secret options")
    def cli(**kwargs):
        pass

    @cli.command()
    def sub():
        """Sub."""

    return cli


def help_of(cli, args=("--help",)):
    result = CliRunner().invoke(cli, list(args))
    assert result.exit_code == 0, result.output
    return result.output


def test_exact_group_help_output():
    assert help_of(make_cli()) == (
        "Usage: cli [OPTIONS] COMMAND [ARGS]...\n"
        "\n"
        "Options:\n"
        "  -v, --verbose\n"
        "  --help         Show this message and exit.\n"
        "\n"
        "Network options:\n"
        "  --host TEXT     Host.\n"
        "  --port INTEGER  Port.\n"
        "\n"
        "Auth options:\n"
        "  --user TEXT\n"
        "\n"
        "Commands:\n"
        "  sub  Sub.\n"
    )


def test_section_order_is_first_declaration_order():
    out = help_of(make_cli())
    assert out.index("Options:") < out.index("Network options:")
    assert out.index("Network options:") < out.index("Auth options:")
    assert out.index("Auth options:") < out.index("Commands:")


def test_hidden_only_group_not_rendered():
    assert "Secret options" not in help_of(make_cli())


def test_attribute_default_none():
    assert click.Option(["--a"]).help_group is None
    assert click.Option(["--a"], help_group="X").help_group == "X"


def test_no_default_section_when_everything_grouped():
    @click.command(add_help_option=False)
    @click.option("--a", help_group="Alpha")
    @click.option("--b", help_group="Beta")
    def cli(a, b):
        pass

    ctx = click.Context(cli)
    out = cli.get_help(ctx)
    assert "\nOptions:" not in out
    assert "Alpha:\n  --a TEXT" in out
    assert "Beta:\n  --b TEXT" in out


def test_plain_command_without_groups_unchanged():
    @click.command()
    @click.option("--name", help="Name.")
    def cli(name):
        pass

    assert help_of(cli) == (
        "Usage: cli [OPTIONS]\n"
        "\n"
        "Options:\n"
        "  --name TEXT  Name.\n"
        "  --help       Show this message and exit.\n"
    )


def test_grouped_options_still_parse():
    @click.command()
    @click.option("--port", type=int, help_group="Network")
    def cli(port):
        click.echo(port * 2)

    result = CliRunner().invoke(cli, ["--port", "21"])
    assert result.output.strip() == "42"


def test_group_title_used_verbatim():
    @click.command()
    @click.option("--x", help_group="Advanced settings (expert)")
    def cli(x):
        pass

    assert "\nAdvanced settings (expert):\n" in help_of(cli)
