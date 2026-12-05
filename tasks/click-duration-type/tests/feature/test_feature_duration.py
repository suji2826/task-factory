from datetime import timedelta

import pytest

import click
from click.testing import CliRunner


def _cli(**type_kwargs):
    @click.command()
    @click.option("--timeout", type=click.Duration(**type_kwargs))
    def cli(timeout):
        click.echo(repr(timeout))

    return cli


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("90s", timedelta(seconds=90)),
        ("45", timedelta(seconds=45)),
        ("1h30m", timedelta(hours=1, minutes=30)),
        ("2d4h", timedelta(days=2, hours=4)),
        ("1m500ms", timedelta(minutes=1, milliseconds=500)),
        ("250ms", timedelta(milliseconds=250)),
        ("1d2h3m4s5ms", timedelta(days=1, hours=2, minutes=3, seconds=4, milliseconds=5)),
        ("  5m  ", timedelta(minutes=5)),
        ("0s", timedelta(0)),
    ],
)
def test_valid_durations(value, expected):
    assert click.Duration().convert(value, None, None) == expected


@pytest.mark.parametrize(
    "value", ["", "1x", "30m1h", "m", "-5s", "1.5h", "1h 30m", "5M", "1h1h", "ms"]
)
def test_invalid_durations(value):
    with pytest.raises(click.BadParameter) as exc_info:
        click.Duration().convert(value, None, None)

    assert f"{value!r} is not a valid duration." in exc_info.value.message


def test_timedelta_passthrough():
    td = timedelta(minutes=3)
    assert click.Duration().convert(td, None, None) is td


def test_option_integration():
    result = CliRunner().invoke(_cli(), ["--timeout", "1h30m"])
    assert result.exit_code == 0, result.output
    assert result.output.strip() == repr(timedelta(hours=1, minutes=30))


def test_option_invalid_reports_usage_error():
    result = CliRunner().invoke(_cli(), ["--timeout", "soon"])
    assert result.exit_code == 2
    assert "'soon' is not a valid duration." in result.output


def test_minimum_bound():
    cli = _cli(min=timedelta(seconds=10))
    result = CliRunner().invoke(cli, ["--timeout", "5s"])
    assert result.exit_code == 2
    assert "Duration 0:00:05 is shorter than the minimum 0:00:10." in result.output

    ok = CliRunner().invoke(cli, ["--timeout", "10s"])
    assert ok.exit_code == 0, ok.output


def test_maximum_bound():
    cli = _cli(max=timedelta(hours=1))
    result = CliRunner().invoke(cli, ["--timeout", "1h1s"])
    assert result.exit_code == 2
    assert "Duration 1:00:01 is longer than the maximum 1:00:00." in result.output

    ok = CliRunner().invoke(cli, ["--timeout", "1h"])
    assert ok.exit_code == 0, ok.output


def test_bounds_apply_to_timedelta_values():
    with pytest.raises(click.BadParameter):
        click.Duration(max=timedelta(seconds=1)).convert(
            timedelta(seconds=2), None, None
        )


def test_default_and_envvar():
    @click.command()
    @click.option("--wait", type=click.Duration(), default="2m", envvar="WAIT")
    def cli(wait):
        click.echo(wait.total_seconds())

    assert CliRunner().invoke(cli, []).output.strip() == "120.0"
    result = CliRunner().invoke(cli, [], env={"WAIT": "3s"})
    assert result.output.strip() == "3.0"


def test_help_metavar_and_name():
    result = CliRunner().invoke(_cli(), ["--help"])
    assert "--timeout DURATION" in result.output
    assert click.Duration.name == "duration"


def test_info_dict():
    info = click.Duration(min=timedelta(seconds=1)).to_info_dict()
    assert info == {
        "param_type": "Duration",
        "name": "duration",
        "min": timedelta(seconds=1),
        "max": None,
    }


def test_repr():
    assert repr(click.Duration()) == "Duration"
