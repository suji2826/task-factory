import pytest

import click
from click.testing import CliRunner


def make_cli():
    @click.command()
    @click.option("-j", "--json", "as_json", is_flag=True, exclusive_with=["yaml"])
    @click.option("--yaml", is_flag=True)
    @click.option("--out", envvar="APP_OUT")
    @click.option("--stdout", is_flag=True, exclusive_with=("out",))
    @click.option("--level", default="info")
    def cli(as_json, yaml, out, stdout, level):
        click.echo(f"json={as_json} yaml={yaml} out={out} stdout={stdout}")

    return cli


def run(args, **kwargs):
    return CliRunner().invoke(make_cli(), args, **kwargs)


def test_single_option_ok():
    result = run(["--json"])
    assert result.exit_code == 0, result.output
    assert "json=True yaml=False" in result.output


def test_both_options_fail():
    result = run(["--json", "--yaml"])
    assert result.exit_code == 2
    assert "Option '--json' cannot be used together with '--yaml'." in result.output


def test_order_follows_declaration_not_command_line():
    result = run(["--yaml", "-j"])
    assert result.exit_code == 2
    assert "Option '--json' cannot be used together with '--yaml'." in result.output


def test_relation_is_symmetric_when_declared_on_later_option():
    result = run(["--stdout", "--out", "file.txt"])
    assert result.exit_code == 2
    assert "Option '--out' cannot be used together with '--stdout'." in result.output


def test_environment_variable_counts_as_explicit():
    result = run(["--stdout"], env={"APP_OUT": "file.txt"})
    assert result.exit_code == 2
    assert "Option '--out' cannot be used together with '--stdout'." in result.output


def test_defaults_do_not_conflict():
    @click.command()
    @click.option("--a", default="x", exclusive_with=["b"])
    @click.option("--b", default="y")
    def cli(a, b):
        click.echo(f"{a}{b}")

    assert CliRunner().invoke(cli, ["--b", "z"]).output.strip() == "xz"
    assert CliRunner().invoke(cli, ["--a", "z"]).output.strip() == "zy"


def test_default_map_does_not_conflict():
    result = CliRunner().invoke(
        make_cli(), ["--json"], default_map={"yaml": True}
    )
    assert result.exit_code == 0, result.output


def test_unrelated_options_unaffected():
    result = run(["--json", "--out", "f", "--level", "debug"])
    assert result.exit_code == 0, result.output


def test_unknown_parameter_name_raises_type_error():
    @click.command()
    @click.option("--a", is_flag=True, exclusive_with=["missing"])
    def cli(a):
        pass

    result = CliRunner().invoke(cli, [])
    assert isinstance(result.exception, TypeError)
    assert "missing" in str(result.exception)


def test_attribute_is_tuple():
    opt = click.Option(["--a"], exclusive_with=["b", "c"])
    assert opt.exclusive_with == ("b", "c")
    assert click.Option(["--x"]).exclusive_with == ()


def test_help_still_works_with_conflicting_args():
    result = run(["--help"])
    assert result.exit_code == 0
    assert "--json" in result.output


@pytest.mark.parametrize("args", [["--json", "--yaml"], ["--yaml", "--json"]])
def test_works_in_group_subcommand(args):
    @click.group()
    def grp():
        pass

    grp.add_command(make_cli(), "export")
    result = CliRunner().invoke(grp, ["export", *args])
    assert result.exit_code == 2
    assert "cannot be used together with" in result.output


def test_argument_can_be_exclusive_and_uses_human_readable_name():
    @click.command()
    @click.option("--stdin", "from_stdin", is_flag=True, exclusive_with=["src"])
    @click.argument("src", required=False)
    def cli(from_stdin, src):
        click.echo(f"{from_stdin} {src}")

    result = CliRunner().invoke(cli, ["--stdin", "data.txt"])
    assert result.exit_code == 2
    assert "Option '--stdin' cannot be used together with 'SRC'." in result.output
    assert CliRunner().invoke(cli, ["data.txt"]).exit_code == 0
