import pathlib

import pytest

import click
from click.testing import CliRunner


def make_cli(**kwargs):
    @click.command()
    @click.argument("src", type=click.Path(**kwargs))
    def cli(src):
        click.echo(repr(src))

    return cli


def run(args, **kwargs):
    return CliRunner().invoke(make_cli(**kwargs), args)


def test_normalised_attribute():
    p = click.Path(allowed_extensions=["JSON", ".Yaml", "tar.gz"])
    assert p.allowed_extensions == (".json", ".yaml", ".tar.gz")
    assert click.Path().allowed_extensions is None


def test_empty_sequence_rejected():
    with pytest.raises(ValueError, match="allowed_extensions must not be empty."):
        click.Path(allowed_extensions=[])


@pytest.mark.parametrize("name", ["a.json", "dir/b.yaml", "DATA.JSON", "x.tar.gz"])
def test_accepted(name):
    result = run([name], allowed_extensions=["json", ".yaml", ".tar.gz"])
    assert result.exit_code == 0, result.output
    assert result.output.strip() == repr(name)


@pytest.mark.parametrize("name", ["notes.txt", "json", ".json", "a.json.bak", "x.gz"])
def test_rejected(name):
    result = run([name], allowed_extensions=["json", ".yaml", ".tar.gz"])
    assert result.exit_code == 2
    assert (
        f"Path {name!r} must have one of the extensions: .json, .yaml, .tar.gz."
        in result.output
    )


def test_file_type_name_in_message():
    result = run(["notes.txt"], allowed_extensions=["json", "yaml"], dir_okay=False)
    assert "File 'notes.txt' must have one of the extensions: .json, .yaml." in result.output


def test_extension_checked_before_existence():
    result = run(["missing.txt"], allowed_extensions=["json"], exists=True)
    assert result.exit_code == 2
    assert "must have one of the extensions: .json." in result.output
    assert "does not exist" not in result.output


def test_existing_checks_still_apply_after_extension(tmp_path):
    missing = str(tmp_path / "missing.json")
    result = run([missing], allowed_extensions=["json"], exists=True)
    assert result.exit_code == 2
    assert "does not exist" in result.output


def test_dash_is_exempt():
    result = run(["-"], allowed_extensions=["json"], allow_dash=True, dir_okay=False)
    assert result.exit_code == 0, result.output


def test_path_type_still_applied():
    result = run(["a.json"], allowed_extensions=["json"], path_type=pathlib.Path)
    assert result.exit_code == 0
    assert "Path('a.json')" in result.output


def test_no_restriction_by_default():
    assert run(["anything.weird"]).exit_code == 0


def test_info_dict_unchanged():
    info = click.Path(allowed_extensions=["json"]).to_info_dict()
    assert "allowed_extensions" not in info
