"""Offline unit tests for AI result normalization; no Groq API call required."""

import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import ai_agent  # noqa: E402


class BusinessRulesTests(unittest.TestCase):
    def normalize(self, intent):
        return ai_agent.apply_business_rules({"intent": intent, "reply": "Test reply"})

    def test_medicine_taken(self):
        result = self.normalize("medicine_taken")
        self.assertEqual(result["medicine_status"], "taken")
        self.assertFalse(result["needs_followup"])
        self.assertFalse(result["alert_family"])

    def test_medicine_not_taken(self):
        result = self.normalize("medicine_not_taken")
        self.assertEqual(result["medicine_status"], "not_taken")
        self.assertFalse(result["needs_followup"])

    def test_medicine_later(self):
        result = self.normalize("medicine_later")
        self.assertEqual(result["medicine_status"], "pending")
        self.assertEqual(result["checkin_status"], "needs_followup")
        self.assertTrue(result["needs_followup"])
        self.assertFalse(result["alert_family"])

    def test_medicine_skipped(self):
        result = self.normalize("medicine_skipped")
        self.assertEqual(result["medicine_status"], "skipped")
        self.assertFalse(result["needs_followup"])

    def test_feeling_unwell_creates_nonurgent_alert(self):
        result = self.normalize("feeling_unwell")
        self.assertTrue(result["needs_followup"])
        self.assertTrue(result["alert_family"])
        self.assertFalse(result.get("urgent", False))

    def test_help_requested_creates_alert(self):
        result = self.normalize("help_requested")
        self.assertTrue(result["needs_followup"])
        self.assertTrue(result["alert_family"])

    def test_wellbeing_ok(self):
        result = self.normalize("wellbeing_ok")
        self.assertIsNone(result["medicine_status"])
        self.assertFalse(result["needs_followup"])
        self.assertFalse(result["alert_family"])

    def test_meal_confirmed(self):
        result = self.normalize("meal_confirmed")
        self.assertFalse(result["needs_followup"])
        self.assertFalse(result["alert_family"])

    def test_unknown_intent_becomes_unclear(self):
        result = self.normalize("not_a_real_intent")
        self.assertEqual(result["intent"], "unclear")
        self.assertTrue(result["needs_followup"])

    def test_extract_json_plain(self):
        parsed = ai_agent._extract_json('{"intent": "wellbeing_ok"}')
        self.assertEqual(parsed["intent"], "wellbeing_ok")

    def test_extract_json_markdown_fence(self):
        parsed = ai_agent._extract_json('```json\n{"intent": "wellbeing_ok"}\n```')
        self.assertEqual(parsed["intent"], "wellbeing_ok")

    def test_empty_message_uses_safe_fallback(self):
        result = ai_agent.understand_message("")
        self.assertEqual(result["intent"], "unclear")
        self.assertTrue(result["needs_followup"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
