#!/usr/bin/env python3
"""Tests for the quote follow-up engine, including the two known failures."""
import os, tempfile, unittest
from datetime import datetime, timedelta, timezone
from engine import Engine, STEPS

T0 = datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc)


def eng(**kw):
    e = Engine(**kw)
    return e


class Schedule(unittest.TestCase):
    def test_nothing_due_before_first_step(self):
        e = eng(); e.add("Q1", 5000, T0)
        self.assertEqual(e.tick(T0 + timedelta(hours=5)), [])

    def test_three_steps_in_order(self):
        e = eng(); e.add("Q1", 5000, T0)
        a1 = e.tick(T0 + timedelta(days=1))
        a2 = e.tick(T0 + timedelta(days=3))
        a3 = e.tick(T0 + timedelta(days=7))
        self.assertEqual([a["step"] for a in a1], ["nudge_sms"])
        self.assertEqual([a["step"] for a in a2], ["followup_email"])
        self.assertEqual([a["step"] for a in a3], ["call_task"])
        self.assertEqual(len(e.log), 3)

    def test_below_threshold_never_chased(self):
        e = eng(threshold=1500); e.add("Q1", 1499.99, T0)
        self.assertEqual(e.tick(T0 + timedelta(days=30)), [])

    def test_threshold_is_inclusive(self):
        e = eng(threshold=1500); e.add("Q1", 1500, T0)
        self.assertEqual(len(e.tick(T0 + timedelta(days=1))), 1)


class TheTwoKnownFailures(unittest.TestCase):
    def test_double_send_same_day_is_impossible(self):
        e = eng(); e.add("Q1", 5000, T0)
        first = e.tick(T0 + timedelta(days=1))
        again = e.tick(T0 + timedelta(days=1, hours=2))
        third = e.tick(T0 + timedelta(days=1, hours=9))
        self.assertEqual(len(first), 1)
        self.assertEqual(again, [])
        self.assertEqual(third, [])

    def test_restart_does_not_repeat_a_send(self):
        e = eng(); e.add("Q1", 5000, T0)
        e.tick(T0 + timedelta(days=1))
        path = os.path.join(tempfile.mkdtemp(), "state.json")
        e.save(path)
        reloaded = Engine.load(path)
        self.assertEqual(reloaded.tick(T0 + timedelta(days=1, hours=3)), [])
        self.assertEqual(len(reloaded.log), 1)

    def test_chase_stops_the_moment_customer_approves(self):
        e = eng(); e.add("Q1", 5000, T0)
        e.tick(T0 + timedelta(days=1))
        e.set_status("Q1", "approved")
        self.assertEqual(e.tick(T0 + timedelta(days=3)), [])
        self.assertEqual(e.tick(T0 + timedelta(days=30)), [])
        self.assertEqual(len(e.log), 1)

    def test_decline_stops_too(self):
        e = eng(); e.add("Q1", 5000, T0)
        e.set_status("Q1", "declined")
        self.assertEqual(e.tick(T0 + timedelta(days=30)), [])

    def test_approval_between_decision_and_send_is_honoured(self):
        # due() says send, then the quote is approved before tick records it
        e = eng(); e.add("Q1", 5000, T0)
        now = T0 + timedelta(days=1)
        self.assertEqual(len(e.due(now)), 1)
        e.set_status("Q1", "approved")
        self.assertEqual(e.tick(now), [])


class StateReadback(unittest.TestCase):
    def test_state_reports_next_step_and_nothing_sent_twice(self):
        e = eng(); e.add("Q1", 5000, T0); e.add("Q2", 900, T0)
        e.tick(T0 + timedelta(days=1))
        st = {r["quote_id"]: r for r in e.state()}
        self.assertEqual(st["Q1"]["sent"], ["nudge_sms"])
        self.assertEqual(st["Q1"]["next"]["step"], "followup_email")
        self.assertIsNone(st["Q2"]["next"])          # below threshold, no chase

    def test_two_quotes_chased_independently(self):
        e = eng(); e.add("Q1", 5000, T0); e.add("Q2", 8000, T0)
        acts = e.tick(T0 + timedelta(days=1))
        self.assertEqual(sorted(a["quote_id"] for a in acts), ["Q1", "Q2"])
        self.assertEqual(len({a["key"] for a in acts}), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
