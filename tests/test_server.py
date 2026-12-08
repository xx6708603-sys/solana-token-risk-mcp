"""End-to-end JSON-RPC tests driving server.py as a subprocess. Offline."""
import json
import os
import subprocess
import sys
import unittest

REPO_ROOT = os.path.join(os.path.dirname(__file__), "..")


def _rpc_session(messages: list[dict]) -> list[dict]:
    proc = subprocess.run(
        [sys.executable, "server.py"],
        input="\n".join(json.dumps(m) for m in messages) + "\n",
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        timeout=30,
    )
    if proc.returncode != 0:
        raise AssertionError(f"server exited {proc.returncode}: {proc.stderr}")
    return [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]


class TestMcpServer(unittest.TestCase):
    def test_initialize_tools_list_and_call(self):
        responses = _rpc_session(
            [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "token_risk", "arguments": {"token": "SOL"}},
                },
            ]
        )
        self.assertEqual(len(responses), 3)  # notification gets no reply

        init = responses[0]["result"]
        self.assertEqual(init["protocolVersion"], "2024-11-05")
        self.assertIn("tools", init["capabilities"])

        tools = responses[1]["result"]["tools"]
        self.assertEqual([t["name"] for t in tools], ["token_risk"])
        self.assertIn("inputSchema", tools[0])

        call = responses[2]["result"]
        self.assertFalse(call["isError"])
        report = json.loads(call["content"][0]["text"])
        self.assertEqual(report["data_source"], "synthetic fixture")
        self.assertEqual(report["token"], "SOL")
        self.assertIn(report["grade"], "ABCDF")
        self.assertGreaterEqual(report["score"], 0)
        self.assertLessEqual(report["score"], 100)
        for factor in ("volatility", "liquidity", "market_cap", "drawdown",
                       "holder_concentration"):
            self.assertIn(factor, report["factors"])
        self.assertTrue(report["warnings"])

    def test_unknown_token_is_tool_error(self):
        responses = _rpc_session(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "token_risk", "arguments": {"token": "NOPE"}},
                }
            ]
        )
        self.assertTrue(responses[0]["result"]["isError"])

    def test_unknown_method_is_jsonrpc_error(self):
        responses = _rpc_session([{"jsonrpc": "2.0", "id": 9, "method": "bogus/method"}])
        self.assertEqual(responses[0]["error"]["code"], -32601)

    def test_bad_json_line_does_not_crash_server(self):
        proc = subprocess.run(
            [sys.executable, "server.py"],
            input=(
                "this is not json\n"
                + json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"})
                + "\n{broken\n"
                + json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "tools/call",
                        "params": {"name": "token_risk", "arguments": {"token": "JUP"}},
                    }
                )
                + "\n"
            ),
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        responses = [json.loads(l) for l in proc.stdout.splitlines() if l.strip()]
        self.assertEqual(len(responses), 4)
        self.assertEqual(responses[0]["error"]["code"], -32700)  # parse error
        self.assertEqual(responses[1]["id"], 1)  # ping still answered
        self.assertEqual(responses[2]["error"]["code"], -32700)
        self.assertFalse(responses[3]["result"]["isError"])  # tool still works

    def test_missing_arguments_is_tool_error_not_crash(self):
        responses = _rpc_session(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "token_risk", "arguments": {}},
                },
                {"jsonrpc": "2.0", "id": 2, "method": "ping"},
            ]
        )
        self.assertTrue(responses[0]["result"]["isError"])
        self.assertEqual(responses[1]["id"], 2)


if __name__ == "__main__":
    unittest.main()
