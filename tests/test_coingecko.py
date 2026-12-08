"""Live-client error-path tests. urlopen is mocked; no real network."""
import io
import json
import os
import sys
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import coingecko


class _FakeResponse:
    def __init__(self, payload: bytes):
        self._payload = payload

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _patch_urlopen(side_effect=None, payload=None):
    if payload is not None:
        side_effect = lambda req, timeout=None: _FakeResponse(payload)
    return mock.patch("urllib.request.urlopen", side_effect=side_effect)


class TestHappyPath(unittest.TestCase):
    def test_fetch_prices_parses_market_chart(self):
        payload = json.dumps({"prices": [[1, 100.0], [2, 101.5], [3, 99.0]]}).encode()
        with _patch_urlopen(payload=payload):
            self.assertEqual(coingecko.fetch_hourly_prices("solana"), [100.0, 101.5, 99.0])

    def test_fetch_market_data(self):
        payload = json.dumps(
            [{"market_cap": 8.5e10, "total_volume": 3.0e9, "symbol": "sol", "name": "Solana"}]
        ).encode()
        with _patch_urlopen(payload=payload):
            data = coingecko.fetch_market_data("solana")
        self.assertEqual(data["symbol"], "SOL")
        self.assertEqual(data["market_cap_usd"], 8.5e10)


class TestErrorPaths(unittest.TestCase):
    def test_http_429_mentions_rate_limit(self):
        err = urllib.error.HTTPError("url", 429, "Too Many Requests", {}, io.BytesIO(b""))
        with _patch_urlopen(side_effect=err):
            with self.assertRaises(coingecko.CoinGeckoError) as ctx:
                coingecko.fetch_hourly_prices("solana")
        self.assertIn("429", str(ctx.exception))
        self.assertIn("rate limited", str(ctx.exception))

    def test_http_500_raises(self):
        err = urllib.error.HTTPError("url", 500, "Server Error", {}, io.BytesIO(b""))
        with _patch_urlopen(side_effect=err):
            with self.assertRaises(coingecko.CoinGeckoError):
                coingecko.fetch_market_data("solana")

    def test_network_error_raises(self):
        with _patch_urlopen(side_effect=urllib.error.URLError("no route")):
            with self.assertRaises(coingecko.CoinGeckoError):
                coingecko.fetch_hourly_prices("solana")

    def test_invalid_json_raises(self):
        with _patch_urlopen(payload=b"<html>not json</html>"):
            with self.assertRaises(coingecko.CoinGeckoError):
                coingecko.fetch_hourly_prices("solana")

    def test_empty_market_list_raises(self):
        with _patch_urlopen(payload=b"[]"):
            with self.assertRaises(coingecko.CoinGeckoError):
                coingecko.fetch_market_data("nope")

    def test_too_few_prices_raises(self):
        payload = json.dumps({"prices": [[1, 100.0]]}).encode()
        with _patch_urlopen(payload=payload):
            with self.assertRaises(coingecko.CoinGeckoError):
                coingecko.fetch_hourly_prices("solana")


if __name__ == "__main__":
    unittest.main()
