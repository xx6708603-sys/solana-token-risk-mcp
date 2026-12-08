"""MCP server exposing a `token_risk` tool over stdio (JSON-RPC 2.0).

Implements the basic MCP shape (protocolVersion 2024-11-05):
`initialize`, `tools/list`, `tools/call`, plus `ping`. Messages are
newline-delimited JSON on stdin/stdout, one response per request.

Run as an MCP server:
    python3 server.py

Quick offline demo (prints one risk report as JSON, no MCP framing):
    python3 server.py --demo SOL

Educational / paper use only. Not investment advice.
"""
from __future__ import annotations

import json
import sys

import coingecko
import fixtures
import risk

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "solana-token-risk-mcp", "version": "0.1.0"}

TOOL_DEFINITION = {
    "name": "token_risk",
    "description": (
        "Score a Solana-ecosystem token's risk from 0 (calm) to 100 (extreme) "
        "using five factors: volatility, liquidity, market cap, drawdown, "
        "and holder concentration. Offline mode uses clearly labeled "
        "synthetic fixture data for SOL/JUP/BONK; live mode reads the "
        "CoinGecko public API. Educational only, not investment advice."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "coingecko_id": {
                "type": "string",
                "description": "CoinGecko coin id, e.g. 'solana', 'bonk'.",
            },
            "token": {
                "type": "string",
                "description": "Symbol such as SOL/JUP/BONK (alternative to coingecko_id).",
            },
            "use_live": {
                "type": "boolean",
                "description": "Fetch live CoinGecko data instead of the synthetic fixture. Default false.",
                "default": False,
            },
        },
    },
}


def run_token_risk(args: dict) -> dict:
    """Execute the token_risk tool and return the report dict.

    Args: coingecko_id or token (required), use_live (default False).
    Raises ValueError for missing/invalid arguments, KeyError when no
    offline fixture exists for the token, and CoinGeckoError when a live
    fetch fails.
    """
    token = args.get("coingecko_id") or args.get("token")
    if not token or not isinstance(token, str):
        raise ValueError("provide 'coingecko_id' or 'token'")
    use_live = bool(args.get("use_live", False))

    if use_live:
        coingecko_id = token.strip().lower()
        prices = coingecko.fetch_hourly_prices(coingecko_id)
        market = coingecko.fetch_market_data(coingecko_id)
        result = risk.score_token(
            prices,
            market_cap_usd=market["market_cap_usd"],
            liquidity_usd=market["volume_24h_usd"],
            top10_holder_share=None,  # not available from the public API
            liquidity_is_proxy=True,
        )
        result.update(
            {
                "token": market["symbol"] or coingecko_id,
                "coingecko_id": coingecko_id,
                "data_source": "CoinGecko public API (live)",
                "price_points": len(prices),
            }
        )
        return result

    fixture = fixtures.get_fixture(token)
    result = risk.score_token(
        list(fixture.prices),
        market_cap_usd=fixture.market_cap_usd,
        liquidity_usd=fixture.liquidity_usd,
        top10_holder_share=fixture.top10_holder_share,
    )
    result.update(
        {
            "token": fixture.symbol,
            "coingecko_id": fixture.coingecko_id,
            "data_source": fixture.data_source,
            "price_points": len(fixture.prices),
        }
    )
    return result


def _result(req_id, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _error(req_id, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def handle_message(msg: dict) -> dict | None:
    """Handle one JSON-RPC message; returns None for notifications."""
    method = msg.get("method", "")
    req_id = msg.get("id")
    is_notification = "id" not in msg

    if method == "initialize":
        return _result(
            req_id,
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        )
    if method in ("notifications/initialized", "notifications/cancelled"):
        return None
    if method == "ping":
        return _result(req_id, {})
    if method == "tools/list":
        return _result(req_id, {"tools": [TOOL_DEFINITION]})
    if method == "tools/call":
        params = msg.get("params") or {}
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if name != "token_risk":
            return _result(
                req_id,
                {
                    "content": [{"type": "text", "text": f"unknown tool: {name!r}"}],
                    "isError": True,
                },
            )
        try:
            report = run_token_risk(arguments)
        except (ValueError, KeyError, coingecko.CoinGeckoError) as e:
            return _result(
                req_id,
                {
                    "content": [{"type": "text", "text": f"token_risk failed: {e}"}],
                    "isError": True,
                },
            )
        return _result(
            req_id,
            {
                "content": [{"type": "text", "text": json.dumps(report, indent=2)}],
                "structuredContent": report,
                "isError": False,
            },
        )
    if is_notification:
        return None
    return _error(req_id, -32601, f"method not found: {method}")


def serve() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            sys.stdout.write(json.dumps(_error(None, -32700, "parse error")) + "\n")
            sys.stdout.flush()
            continue
        response = handle_message(msg)
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[1] == "--demo":
        token = argv[2] if len(argv) >= 3 else "SOL"
        try:
            print(json.dumps(run_token_risk({"token": token}), indent=2))
        except (ValueError, KeyError) as e:
            print(f"error: {e}", file=sys.stderr)
            return 1
        return 0
    serve()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
