from __future__ import annotations

import pytest

from hackavc.cli import main


def test_main_default(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    assert capsys.readouterr().out == "Hello, world!\n"


def test_main_with_name(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["Ada"]) == 0
    assert capsys.readouterr().out == "Hello, Ada!\n"


def test_main_blank_name_exits_nonzero(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([" "]) == 2
    assert "error:" in capsys.readouterr().out


def test_version_flag(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["--version"])
    assert exc_info.value.code == 0
    assert "hackavc" in capsys.readouterr().out
