import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, patch

from app.agent.reliability import invoke_with_retry, llm_error_message

spec = importlib.util.spec_from_file_location(
    "run_evals", Path(__file__).resolve().parents[2] / "evals" / "run_evals.py"
)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


class ProviderError(Exception):
    status_code = 429


class ReleaseTests(TestCase):
    def test_busy_is_not_a_successful_refusal(self):
        case = {"id": 1, "text": "I want prawn curry",
                "profile": {"diet": "veg"}, "expect": {"refuse_or_alternative": True}}
        replies = [{"token": "fake"}, {"reply": "Genie is temporarily busy."},
                   {"items": [], "total_amount": 0}, []]
        with patch.object(runner, "request", side_effect=replies):
            result = runner.evaluate("http://example.invalid", case)
        self.assertFalse(result["heuristic_pass"])
        self.assertTrue(result["manual_review"])

    def test_provider_error_messages(self):
        self.assertIn("Daily usage limit", llm_error_message(ProviderError("requests per day")))
        self.assertIn("Temporary rate limit", llm_error_message(ProviderError("tokens per minute")))
        self.assertIn("too long", llm_error_message(TimeoutError()))


class RetryTests(IsolatedAsyncioTestCase):
    async def test_daily_limit_is_not_retried(self):
        model = SimpleNamespace(ainvoke=AsyncMock(side_effect=ProviderError("requests per day (RPD)")))
        with self.assertRaises(ProviderError):
            await invoke_with_retry(model, [])
        model.ainvoke.assert_awaited_once()
