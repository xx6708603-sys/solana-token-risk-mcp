# solana-token-risk-mcp

An MCP server that scores Solana-ecosystem tokens for risk on a 0-100
scale, with every subscore explained.

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen)
![Tests](https://img.shields.io/badge/tests-25%20passing-brightgreen)

> ⚠️ **Paper / educational use only — not investment advice.** The score
> is a heuristic summary of a recent price window, not a prediction. A
> low score does not mean a token is safe.

## Highlights

- **One MCP tool, `token_risk`** — five-factor risk score (volatility,
  liquidity, market cap, drawdown, holder concentration) with letter
  grades A-F and plain-language warnings.
- **Honest data labeling** — offline mode uses clearly marked
  **synthetic fixtures**; live mode reads the CoinGecko public API and
  flags every substitution (volume-as-liquidity proxy, unavailable
  holder data) instead of inventing numbers.
- **Zero dependencies** — Python 3.10+ standard library only; the MCP
  framing, JSON-RPC handling and HTTP client are all stdlib.
- **Importable scoring core** — `risk.py` works standalone without the
  server, for scripts and notebooks.
- **25 offline tests** covering scoring monotonicity, grade boundaries,
  fixture determinism, mocked API error paths, and server resilience to
  malformed input.

## Install

Requires Python 3.10+. There is nothing to install:

```bash
git clone https://github.com/<your-username>/solana-token-risk-mcp.git
cd solana-token-risk-mcp
python3 -m unittest discover -s tests -v   # optional sanity check
```

## Usage

Register the server with any MCP client as a stdio server:

```json
{
  "mcpServers": {
    "solana-token-risk": {
      "command": "python3",
      "args": ["/path/to/solana-token-risk-mcp/server.py"]
    }
  }
}
```

Then call `token_risk` with `{"token": "BONK"}` (offline synthetic
fixture) or `{"coingecko_id": "solana", "use_live": true}` (live
CoinGecko data).

Quick check without an MCP client — demo mode prints one report. Actual
output (synthetic fixture, so the figures are illustrative):

```bash
$ python3 server.py --demo BONK
{
  "score": 35.5,
  "grade": "B",
  "factors": {
    "volatility": {
      "annualized": 1.4278,
      "weight": 30,
      "subscore": 0.571
    },
    "liquidity": {
      "usd": 9500000.0,
      "is_proxy": false,
      "weight": 25,
      "subscore": 0.128
    },
    "market_cap": {
      "usd": 2100000000.0,
      "weight": 15,
      "subscore": 0.153
    },
    "drawdown": {
      "max_drawdown": -0.2733,
      "weight": 15,
      "subscore": 0.342
    },
    "holder_concentration": {
      "top10_share": 0.41,
      "weight": 15,
      "subscore": 0.517
    }
  },
  "warnings": [
    "Top 10 holders control a large share of supply: one wallet selling can gap the price through any grid."
  ],
  "token": "BONK",
  "coingecko_id": "bonk",
  "data_source": "synthetic fixture",
  "price_points": 720
}
```

The scoring core can also be used directly:

```python
import risk

report = risk.score_token(
    prices=[100.0, 101.0, 99.5],        # hourly closes, oldest first
    market_cap_usd=2.1e9,
    liquidity_usd=9.5e6,
    top10_holder_share=0.41,            # or None when unknown
)
print(report["score"], report["grade"])  # 27.5 B
```

## Tool / API reference

### MCP tool: `token_risk`

| Argument | Type | Required | Description |
| --- | --- | --- | --- |
| `coingecko_id` | string | one of the two | CoinGecko coin id, e.g. `solana`, `bonk` |
| `token` | string | one of the two | Symbol such as `SOL`, `JUP`, `BONK` |
| `use_live` | boolean | no (default `false`) | Fetch live CoinGecko data instead of the synthetic fixture |

Returns a JSON report (as text content plus `structuredContent`) with
`score`, `grade`, per-factor `subscore`/`weight`/raw values, a
`warnings` list, and `data_source`. Failures return `isError: true`
with a human-readable message; the server keeps running.

### Scoring model

| Factor | Weight | Anchor for subscore 1.0 |
| --- | --- | --- |
| Volatility | 30 | 250% annualized (hourly log returns) |
| Liquidity | 25 | log-scaled; $100M → 0 |
| Market cap | 15 | log-scaled; $100B → 0 |
| Drawdown | 15 | -80% peak-to-trough in window |
| Holder concentration | 15 | top-10 share of 70% |

Grades: **A** < 25, **B** < 45, **C** < 65, **D** < 85, **F** ≥ 85.

### Python modules

| Module | Contents |
| --- | --- |
| `server.py` | MCP stdio server (`initialize`, `tools/list`, `tools/call`, `ping`) + `--demo` mode |
| `risk.py` | `score_token`, `grade_for_score`, `annualized_volatility`, `max_drawdown` |
| `fixtures.py` | Deterministic **synthetic** fixtures for SOL/JUP/BONK |
| `coingecko.py` | Keyless CoinGecko public-API client (urllib) with explicit errors |

## Limitations

- **Not investment advice.** Educational / paper use only.
- **Synthetic offline data.** Default fixtures are seeded random walks
  with invented market figures, labeled `"data_source": "synthetic
  fixture"` in every response. Only `use_live: true` touches real data.
- **Live-mode gaps.** CoinGecko's public API exposes no DEX pool
  liquidity or holder concentration. Live mode uses 24h volume as a
  labeled liquidity proxy and scores concentration neutrally (0.5);
  both substitutions appear in `warnings`.
- **Rate limits.** The keyless public API allows roughly 5-15 calls per
  minute; each live call makes two requests. HTTP 429 surfaces as a
  tool error — cache results if you call frequently.
- **Calibration is a choice.** Anchors and weights live in `risk.py`
  and are documented there; adjust them to your own risk appetite.
- Implements the basic MCP surface over newline-delimited stdio
  (protocol 2024-11-05); no resources, prompts, or sampling.

## Roadmap

- Optional CoinGecko API-key support via environment variable for
  higher rate limits.
- Real holder-concentration data from Solana RPC
  (`getTokenLargestAccounts`) for live mode.
- Configurable factor weights through tool arguments.
- A `compare_tokens` tool that ranks several tokens in one call.
- Streamable-HTTP transport in addition to stdio.

## License

MIT — see [LICENSE](LICENSE).
