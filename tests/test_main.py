"""Unit tests for CLI argument parsing and structured JSON log formatting."""

from __future__ import annotations

import json
import logging

from ingest.main import JsonLogFormatter, build_arg_parser, main


def test_json_log_formatter_emits_valid_json_with_extra_fields() -> None:
    """Verify structured JSON formatter captures standard and custom extra fields."""
    formatter = JsonLogFormatter()
    record = logging.LogRecord(
        name="ingest.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg="Fetched daily batch",
        args=(),
        exc_info=None,
    )
    record.records_kept = 1152

    formatted = formatter.format(record)
    parsed = json.loads(formatted)

    assert parsed["level"] == "INFO"
    assert parsed["logger"] == "ingest.test"
    assert parsed["message"] == "Fetched daily batch"
    assert parsed["records_kept"] == 1152
    assert "timestamp" in parsed


def test_build_arg_parser_respects_defaults_and_flags() -> None:
    """Verify CLI parser defaults and overrides."""
    parser = build_arg_parser(default_days=7)

    default_args = parser.parse_args([])
    assert default_args.days == 7
    assert default_args.skip_regions is False
    assert default_args.only_regions is False

    custom_args = parser.parse_args(["--days", "3", "--skip-regions"])
    assert custom_args.days == 3
    assert custom_args.skip_regions is True


def test_main_rejects_mutually_exclusive_region_flags() -> None:
    """Combining --skip-regions and --only-regions returns exit code 2."""
    exit_code = main(["--skip-regions", "--only-regions"])
    assert exit_code == 2
