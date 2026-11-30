"""Regression tests for the odds refresh used by the nightly pipeline."""

import io
import json
import os
import runpy
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import requests

SCRIPT = Path(__file__).resolve().parents[1] / "fetch_odds.py"
ODDS_PATH = Path("data_files/raw/odds.csv")
TEST_KEY = "test-odds-key"


def response(status, body):
    result = requests.Response()
    result.status_code = status
    result._content = json.dumps(body).encode()
    result.url = f"https://api.example/odds?apiKey={TEST_KEY}"
    return result


class FetchOddsTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        cwd = Path.cwd()
        os.chdir(workspace.name)
        self.addCleanup(os.chdir, cwd)
        ODDS_PATH.parent.mkdir(parents=True)
        ODDS_PATH.write_text("previous,prices\n", encoding="utf-8")
        self.stderr = io.StringIO()

    def run_refresh(self, result, *args, api_key=TEST_KEY):
        options = {"side_effect": result} if isinstance(result, Exception) else {
            "return_value": result
        }
        with (
            patch.dict(os.environ, {"ODDS_API_KEY": api_key, "GITHUB_ACTIONS": "true"}),
            patch.object(sys, "argv", [str(SCRIPT), "--force", *args]),
            patch("requests.get", **options) as get,
            redirect_stderr(self.stderr),
            redirect_stdout(io.StringIO()),
        ):
            runpy.run_path(str(SCRIPT), run_name="__main__")
        return get

    def assert_empty_odds(self):
        odds = pd.read_csv(ODDS_PATH)
        self.assertTrue(odds.empty)
        self.assertIn("ImpliedProb_HomeWin", odds.columns)
        self.assertIn("BookmakerMargin", odds.columns)

    def test_nightly_continues_on_provider_errors(self):
        for status in (401, 403, 429, 503):
            with self.subTest(status=status):
                ODDS_PATH.write_text("previous,prices\n", encoding="utf-8")
                self.stderr.seek(0)
                self.stderr.truncate()
                self.run_refresh(response(status, {"detail": TEST_KEY}), "--allow-unavailable")
                self.assert_empty_odds()
                self.assertIn(f"HTTP {status}", self.stderr.getvalue())
                self.assertIn("::warning::", self.stderr.getvalue())
                self.assertNotIn(TEST_KEY, self.stderr.getvalue())

    def test_nightly_continues_without_a_key(self):
        get = self.run_refresh(None, "--allow-unavailable", api_key="")
        get.assert_not_called()
        self.assert_empty_odds()

    def test_nightly_continues_after_a_timeout(self):
        self.run_refresh(requests.Timeout(TEST_KEY), "--allow-unavailable")
        self.assert_empty_odds()
        self.assertIn("Timeout", self.stderr.getvalue())
        self.assertNotIn(TEST_KEY, self.stderr.getvalue())

    def test_direct_refresh_reports_failure_and_preserves_file(self):
        with self.assertRaises(SystemExit) as error:
            self.run_refresh(response(401, {}))
        self.assertEqual(error.exception.code, 1)
        self.assertEqual(ODDS_PATH.read_text(encoding="utf-8"), "previous,prices\n")
        self.assertIn("HTTP 401", self.stderr.getvalue())
        self.assertNotIn(TEST_KEY, self.stderr.getvalue())

    def test_bad_request_still_fails_in_nightly(self):
        with self.assertRaisesRegex(RuntimeError, "unexpected HTTP 400"):
            self.run_refresh(response(400, {}), "--allow-unavailable")
        self.assertEqual(ODDS_PATH.read_text(encoding="utf-8"), "previous,prices\n")

    def test_success_without_markets_clears_old_prices(self):
        self.run_refresh(response(200, []), "--allow-unavailable")
        self.assert_empty_odds()

    def test_success_writes_fresh_odds(self):
        games = [{
            "home_team": "Home",
            "away_team": "Away",
            "commence_time": "2026-12-01T20:00:00Z",
            "bookmakers": [{
                "key": "bet365",
                "markets": [{
                    "key": "h2h",
                    "outcomes": [
                        {"name": "Home", "price": 2.0},
                        {"name": "Draw", "price": 3.0},
                        {"name": "Away", "price": 6.0},
                    ],
                }],
            }],
        }]
        self.run_refresh(response(200, games), "--allow-unavailable")
        odds = pd.read_csv(ODDS_PATH)
        self.assertEqual(odds.loc[0, "Bookmaker"], "bet365")
        self.assertAlmostEqual(odds.loc[0, "ImpliedProb_HomeWin"], 0.5)


if __name__ == "__main__":
    unittest.main()
