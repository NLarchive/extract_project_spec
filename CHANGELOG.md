# Changelog

All notable changes to this project are recorded here. This file follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and is seeded from
the approved project change log in `node.tasks.json`.

## [Unreleased]

### Added

- Added the semantic graph model, typed symbols and relations, endpoint and schema extraction, graph JSON and OpenAPI exports.
- Added parser trust and diagnostics, benchmark feedback, API and Docker entry points, and task-graph validation.
- Added CI and release workflows, installed-wheel checks, and expanded parser and API tests.

### Changed

- Split scanning, analysis, and reporting out of the original application module.
- Bundled the Babel helper for wheel installations and pinned a compatible tree-sitter runtime.
- Hardened HTTP defaults and documented packaging and OpenAPI regeneration.

### Fixed

- Preserved GitHub Actions `on` keys, handled files disappearing during scans, and avoided mutation during confidence filtering.
- Corrected packaged docstring standards lookup and release/test configuration.
