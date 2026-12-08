# Changelog

All notable changes to this project are documented here. The format is
based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and
this project adheres to [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-08

### Added

- MCP stdio server (`server.py`) implementing `initialize`,
  `tools/list`, `tools/call`, and `ping` (protocol version 2024-11-05),
  with graceful handling of malformed JSON lines and bad tool arguments.
- `token_risk` tool: five-factor risk score (volatility 30, liquidity
  25, market cap 15, drawdown 15, holder concentration 15) with A-F
  grades, per-factor subscores, plain-language warnings, and an explicit
  `data_source` field.
- Offline mode backed by deterministic, clearly labeled synthetic
  fixtures for SOL, JUP, and BONK (`fixtures.py`).
- Live mode via the keyless CoinGecko public API (`coingecko.py`), with
  labeled liquidity proxying, neutral handling of unavailable holder
  data, and explicit errors on HTTP/network/JSON failures.
- `--demo` CLI mode printing a single risk report as JSON.
- 25 offline unit tests: scoring monotonicity, grade boundaries,
  fixture determinism, mocked live-client error paths, and JSON-RPC
  end-to-end behavior.
