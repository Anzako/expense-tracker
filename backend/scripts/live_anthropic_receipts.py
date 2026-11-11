"""Print unconfirmed Anthropic drafts for local receipt photos.

The script does not save expenses, write files, or print the API key.
Photos stay in the folder you pass. A normal pytest run does not call this.

Windows PowerShell, from the repository root (create .env only if it is missing):

    Copy-Item .env.example .env
    # Set POSTGRES_PASSWORD, RECEIPT_AI_PROVIDER=anthropic, and ANTHROPIC_API_KEY.
    New-Item -ItemType Directory -Force -Path local_receipts | Out-Null
    # Copy your own JPG, PNG, or WebP receipts into local_receipts. Do not commit them.
    Set-Location backend
    uv sync --locked --python 3.14
    uv run --locked --python 3.14 python scripts/live_anthropic_receipts.py ..\\local_receipts

Equivalent pytest marker, still skipped unless RUN_LIVE_ANTHROPIC is 1:

    $env:RUN_LIVE_ANTHROPIC = "1"
    $env:LIVE_RECEIPTS_DIR = "..\\local_receipts"
    uv run --locked --python 3.14 pytest -q -m live_anthropic -s
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from base64 import b64encode
from pathlib import Path

from pydantic import ValidationError

from expense_tracker.anthropic_receipts import AnthropicReceiptAnalyzer
from expense_tracker.config import Settings
from expense_tracker.errors import InvalidData
from expense_tracker.receipt_analysis import ReceiptAnalysis, ReceiptAnalysisError

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}
REPO_ROOT = Path(__file__).resolve().parents[2]


def format_pln(minor: int) -> str:
    """Format integer grosze for display. Does not use binary floating point."""
    sign = "-" if minor < 0 else ""
    value = abs(minor)
    return f"{sign}{value // 100},{value % 100:02d} PLN ({minor} grosze)"


def format_draft(analysis: ReceiptAnalysis) -> str:
    lines = [
        f"store: {analysis.store}",
        f"date: {analysis.purchase_date}",
        f"currency: {analysis.currency}",
        f"total_minor: {analysis.total_minor}",
        "total: (missing)"
        if analysis.total_minor is None
        else f"total: {format_pln(analysis.total_minor)}",
        "items:",
    ]
    if not analysis.items:
        lines.append("  (none)")
    else:
        for item in analysis.items:
            amount = (
                "(missing)"
                if item.amount_minor is None
                else format_pln(item.amount_minor)
            )
            discount = (
                "(missing)"
                if item.discount_minor is None
                else f"{item.discount_minor} grosze"
            )
            lines.append(
                f"  - {item.name} qty={item.quantity} amount={amount} "
                f"discount={discount} category={item.suggested_category}"
            )
    lines.append("warnings:")
    if not analysis.warnings:
        lines.append("  (none)")
    else:
        lines.extend(f"  - {warning}" for warning in analysis.warnings)
    return "\n".join(lines)


def redact(text: str, secret: str | None) -> str:
    if secret and secret in text:
        return text.replace(secret, "[redacted]")
    return text


def receipt_paths(folder: Path) -> list[Path]:
    return sorted(
        path
        for path in folder.iterdir()
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
    )


def resolve_folder(argument: str | None) -> Path:
    raw = (
        argument
        or os.environ.get("LIVE_RECEIPTS_DIR")
        or str(REPO_ROOT / "local_receipts")
    )
    return Path(raw).expanduser().resolve()


async def analyze_folder(folder: Path, settings: Settings) -> int:
    secret = None
    if settings.anthropic_api_key is not None:
        secret = settings.anthropic_api_key.get_secret_value()
    paths = receipt_paths(folder)
    if not paths:
        print(
            f"No JPG, PNG, or WebP files in {folder}. Nothing was sent.",
            file=sys.stderr,
        )
        return 2
    analyzer = AnthropicReceiptAnalyzer(settings)
    failures = 0
    for path in paths:
        print(f"===== {path.name} =====")
        encoded = b64encode(path.read_bytes()).decode("ascii")
        try:
            draft = await analyzer.analyze(encoded)
        except (ReceiptAnalysisError, InvalidData, json.JSONDecodeError) as exc:
            failures += 1
            print(redact(f"error: {type(exc).__name__}: {exc}", secret))
            continue
        print(redact(format_draft(draft), secret))
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "folder",
        nargs="?",
        help="Folder of receipt photos. Defaults to LIVE_RECEIPTS_DIR or local_receipts/.",
    )
    args = parser.parse_args(argv)
    folder = resolve_folder(args.folder)
    if not folder.is_dir():
        print(
            f"Folder does not exist: {folder}. Create it and add photos. Nothing was sent.",
            file=sys.stderr,
        )
        return 2
    try:
        settings = Settings()
    except ValidationError as exc:
        print(redact(str(exc), os.environ.get("ANTHROPIC_API_KEY")), file=sys.stderr)
        print("Nothing was sent.", file=sys.stderr)
        return 2
    if settings.receipt_ai_provider != "anthropic":
        print(
            "RECEIPT_AI_PROVIDER is not anthropic. No client was created and nothing was sent.",
            file=sys.stderr,
        )
        return 2
    return asyncio.run(analyze_folder(folder, settings))


if __name__ == "__main__":
    raise SystemExit(main())
