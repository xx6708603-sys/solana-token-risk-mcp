"""Unit tests for the risk scorer. No network access."""
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import fixtures
import risk


def _wiggly_prices(amplitude: float, n: int = 720) -> list[float]:
    """Deterministic zig-zag series; larger amplitude = more volatile."""
    return [100.0 * (1 + amplitude * math.sin(i / 3.0)) for i in range(n)]


BASE = dict(market_cap_usd=1e9, liquidity_usd=1e7, top10_holder_share=0.3)


class TestMonotonicity(unittest.TestCase):
    def test_higher_volatility_scores_higher(self):
        calm = risk.score_token(_wiggly_prices(0.001), **BASE)
        wild = risk.score_token(_wiggly_prices(0.05), **BASE)
        self.assertGreater(wild["score"], calm["score"])
        self.assertGreater(
            wild["factors"]["volatility"]["subscore"],
            calm["factors"]["volatility"]["subscore"],
        )

    def test_lower_liquidity_scores_higher(self):
        prices = _wiggly_prices(0.01)
        deep = risk.score_token(prices, **{**BASE, "liquidity_usd": 1e8})
        thin = risk.score_token(prices, **{**BASE, "liquidity_usd": 1e4})
        self.assertGreater(thin["score"], deep["score"])

    def test_smaller_market_cap_scores_higher(self):
        prices = _wiggly_prices(0.01)
        big = risk.score_token(prices, **{**BASE, "market_cap_usd": 1e11})
        small = risk.score_token(prices, **{**BASE, "market_cap_usd": 1e6})
        self.assertGreater(small["score"], big["score"])

    def test_higher_concentration_scores_higher(self):
        prices = _wiggly_prices(0.01)
        spread = risk.score_token(prices, **{**BASE, "top10_holder_share": 0.05})
        concentrated = risk.score_token(prices, **{**BASE, "top10_holder_share": 0.8})
        self.assertGreater(concentrated["score"], spread["score"])


class TestGradesAndBounds(unittest.TestCase):
    def test_grade_boundaries(self):
        self.assertEqual(risk.grade_for_score(0), "A")
        self.assertEqual(risk.grade_for_score(24.9), "A")
        self.assertEqual(risk.grade_for_score(25), "B")
        self.assertEqual(risk.grade_for_score(44.9), "B")
        self.assertEqual(risk.grade_for_score(45), "C")
        self.assertEqual(risk.grade_for_score(65), "D")
        self.assertEqual(risk.grade_for_score(84.9), "D")
        self.assertEqual(risk.grade_for_score(85), "F")
        self.assertEqual(risk.grade_for_score(100), "F")

    def test_score_within_0_100(self):
        result = risk.score_token(_wiggly_prices(0.2), market_cap_usd=1e3,
                                  liquidity_usd=1e2, top10_holder_share=1.0)
        self.assertGreaterEqual(result["score"], 0)
        self.assertLessEqual(result["score"], 100)


class TestConcentrationUnavailable(unittest.TestCase):
    def test_none_concentration_is_neutral_and_warned(self):
        result = risk.score_token(_wiggly_prices(0.01),
                                  **{**BASE, "top10_holder_share": None})
        factor = result["factors"]["holder_concentration"]
        self.assertIsNone(factor["top10_share"])
        self.assertEqual(factor["subscore"], 0.5)
        self.assertTrue(any("unavailable" in w for w in result["warnings"]))


class TestValidation(unittest.TestCase):
    def test_rejects_bad_inputs(self):
        with self.assertRaises(ValueError):
            risk.score_token([100.0], **BASE)
        with self.assertRaises(ValueError):
            risk.score_token([100.0, -1.0], **BASE)
        with self.assertRaises(ValueError):
            risk.score_token(_wiggly_prices(0.01), **{**BASE, "market_cap_usd": 0})
        with self.assertRaises(ValueError):
            risk.score_token(_wiggly_prices(0.01), **{**BASE, "top10_holder_share": 1.5})


class TestFixtures(unittest.TestCase):
    def test_fixtures_are_labeled_synthetic_and_deterministic(self):
        for symbol in ("SOL", "JUP", "BONK"):
            fixture = fixtures.get_fixture(symbol)
            self.assertEqual(fixture.data_source, "synthetic fixture")
            self.assertEqual(len(fixture.prices), fixtures.HOURS)
        # lookup by coingecko id works too
        self.assertEqual(fixtures.get_fixture("solana").symbol, "SOL")

    def test_unknown_fixture_raises(self):
        with self.assertRaises(KeyError):
            fixtures.get_fixture("NOPE")

    def test_fixture_generation_is_deterministic(self):
        # Same seed and parameters must reproduce the identical series.
        a = fixtures._synthetic_prices(seed=101, start=180.0, drift=0.00005, vol=0.006)
        b = fixtures._synthetic_prices(seed=101, start=180.0, drift=0.00005, vol=0.006)
        self.assertEqual(a, b)
        self.assertEqual(a, fixtures.get_fixture("SOL").prices)

    def test_fixture_scores_are_stable_across_calls(self):
        import server

        first = server.run_token_risk({"token": "BONK"})
        second = server.run_token_risk({"token": "BONK"})
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
