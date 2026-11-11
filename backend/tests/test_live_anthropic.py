"""Optional real-receipt run. Skipped unless RUN_LIVE_ANTHROPIC=1."""

import importlib.util
import os
from pathlib import Path

import anthropic._base_client as base_client
import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "live_anthropic_receipts.py"
SPEC = importlib.util.spec_from_file_location("live_anthropic_receipts", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
live = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(live)


def test_format_pln_uses_integer_grosze() -> None:
    assert live.format_pln(1250) == "12,50 PLN (1250 grosze)"
    assert live.format_pln(1) == "0,01 PLN (1 grosze)"
    assert live.format_pln(0) == "0,00 PLN (0 grosze)"


def test_help_does_not_require_a_key() -> None:
    with pytest.raises(SystemExit) as exc:
        live.main(["--help"])
    assert exc.value.code == 0


def test_disabled_provider_does_not_create_a_client(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("POSTGRES_PASSWORD", "test-only")
    monkeypatch.setenv("RECEIPT_AI_PROVIDER", "disabled")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    def refuse(self: object, **kwargs: object) -> None:
        del self, kwargs
        raise AssertionError("Anthropic client was created")

    monkeypatch.setattr(base_client.AsyncHttpxClientWrapper, "__init__", refuse)
    code = live.main([str(tmp_path)])
    captured = capsys.readouterr()
    assert code == 2
    assert "nothing was sent" in captured.err.lower()
    assert "test-only" not in captured.err


def test_missing_folder_sends_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("POSTGRES_PASSWORD", "test-only")
    monkeypatch.setenv("RECEIPT_AI_PROVIDER", "disabled")
    missing = tmp_path / "absent"
    code = live.main([str(missing)])
    captured = capsys.readouterr()
    assert code == 2
    assert "Nothing was sent." in captured.err


@pytest.mark.live_anthropic
@pytest.mark.skipif(
    os.environ.get("RUN_LIVE_ANTHROPIC") != "1",
    reason=(
        "Skipped by default so the suite never spends API credit. "
        "Set RUN_LIVE_ANTHROPIC=1, ANTHROPIC_API_KEY, RECEIPT_AI_PROVIDER=anthropic, "
        "and LIVE_RECEIPTS_DIR to a local photo folder."
    ),
)
def test_live_receipt_folder_prints_drafts(capsys: pytest.CaptureFixture[str]) -> None:
    folder = os.environ.get("LIVE_RECEIPTS_DIR")
    code = live.main([folder] if folder else None)
    captured = capsys.readouterr()
    secret = os.environ.get("ANTHROPIC_API_KEY", "")
    if secret:
        assert secret not in captured.out
        assert secret not in captured.err
    assert code in (0, 1)
    assert "total_minor:" in captured.out or "error:" in captured.out
