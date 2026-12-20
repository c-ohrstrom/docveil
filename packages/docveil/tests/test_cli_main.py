from typer.testing import CliRunner

from docveil_cli.main import app

runner = CliRunner()


def test_version_lists_all_packages() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    for name in ("docveil ", "docveil-core ", "docveil-llm "):
        assert name in result.output


def test_doctor_runs() -> None:
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0
