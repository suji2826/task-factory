import pytest

import click
from click.testing import CliRunner


def age_cli(**opt_kwargs):
    @click.command()
    @click.option("--age", type=int, prompt=True, **opt_kwargs)
    def cli(age):
        click.echo(f"age={age}")

    return cli


def test_option_gives_up_after_limit():
    result = CliRunner().invoke(age_cli(prompt_max_attempts=2), input="x\ny\nz\n")
    assert result.exit_code == 1
    assert result.output == (
        "Age: x\n"
        "Error: 'x' is not a valid integer.\n"
        "Age: y\n"
        "Error: 'y' is not a valid integer.\n"
        "Error: Giving up after 2 invalid attempts.\n"
        "Aborted!\n"
    )


def test_singular_message():
    result = CliRunner().invoke(age_cli(prompt_max_attempts=1), input="x\n")
    assert result.exit_code == 1
    assert "Error: Giving up after 1 invalid attempt.\n" in result.output
    assert "attempts" not in result.output


def test_valid_answer_before_limit():
    result = CliRunner().invoke(age_cli(prompt_max_attempts=2), input="x\n7\n")
    assert result.exit_code == 0
    assert result.output.endswith("age=7\n")
    assert "Giving up" not in result.output


def test_default_is_unlimited():
    result = CliRunner().invoke(age_cli(), input="a\nb\nc\nd\n9\n")
    assert result.exit_code == 0
    assert result.output.endswith("age=9\n")


def test_option_attribute():
    assert click.Option(["--a"], prompt=True).prompt_max_attempts is None
    assert click.Option(["--a"], prompt=True, prompt_max_attempts=3).prompt_max_attempts == 3


@pytest.mark.parametrize("bad", [0, -1])
def test_option_rejects_non_positive(bad):
    with pytest.raises(ValueError, match="prompt_max_attempts"):
        click.Option(["--a"], prompt=True, prompt_max_attempts=bad)


@pytest.mark.parametrize("bad", [0, -3])
def test_prompt_function_rejects_non_positive(bad):
    with pytest.raises(ValueError, match="max_attempts must be at least 1"):
        click.prompt("Value", max_attempts=bad)


def test_prompt_function_raises_abort():
    @click.command()
    def cli():
        click.prompt("Port", type=click.IntRange(1, 10), max_attempts=3)

    result = CliRunner().invoke(cli, input="0\n11\nabc\n")
    assert result.exit_code == 1
    assert result.output.count("Error: ") == 4
    assert "Error: Giving up after 3 invalid attempts." in result.output


def test_confirmation_mismatch_counts_as_attempt():
    @click.command()
    def cli():
        click.prompt("Password", confirmation_prompt=True, max_attempts=2)

    result = CliRunner().invoke(cli, input="a\nb\nc\nd\n")
    assert result.exit_code == 1
    assert result.output.count("Error: The two entered values do not match.") == 2
    assert "Error: Giving up after 2 invalid attempts." in result.output


def test_hidden_input_counts():
    @click.command()
    def cli():
        click.prompt("Pin", type=int, hide_input=True, max_attempts=1)

    result = CliRunner().invoke(cli, input="x\n")
    assert result.exit_code == 1
    assert "Error: The value you entered was invalid." in result.output
    assert "Error: Giving up after 1 invalid attempt." in result.output


def test_empty_input_without_default_is_not_an_attempt():
    result = CliRunner().invoke(age_cli(prompt_max_attempts=1), input="\n\n4\n")
    assert result.exit_code == 0
    assert result.output.endswith("age=4\n")


def test_message_goes_to_stderr_when_err():
    @click.command()
    def cli():
        click.prompt("N", type=int, err=True, max_attempts=1)

    result = CliRunner().invoke(cli, input="x\n")
    assert "Giving up after 1 invalid attempt." in result.stderr
