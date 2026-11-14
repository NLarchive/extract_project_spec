"""Example plugin registration for a TOML parser."""

from __future__ import annotations

from map_project import register_parser


register_parser(
    [".toml"],
    "examples.toml_parser",
    {
        "source": "examples/toml_parser.py",
        "family": "data",
        "format_class": "config",
        "format_detail": "toml",
        "parser_mode": "tomllib",
        "trust_level": "high",
        "confidence": 0.91,
        "summary": "Example TOML parser plugin built on Python's standard tomllib module.",
    },
)
