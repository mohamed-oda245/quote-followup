# Quote follow-up engine

[![tests](https://github.com/mohamed-oda245/quote-followup/actions/workflows/tests.yml/badge.svg)](https://github.com/mohamed-oda245/quote-followup/actions/workflows/tests.yml)

Chase a quote until the customer answers, then stop. Rules and timers only: no model, no key, no network, nothing to buy.

**Demo:** https://mohamed-oda245.github.io/quote-followup/ press the buttons and watch the rules fire. The page runs the same rules as the Python engine, on invented numbers.

![The demo page with four quotes and the chase buttons](quote-followup-demo.png)

**The engine:** `engine.py`, standard library only. It decides what to send and when; it does not send anything itself, because the sending side is where the failures below actually happen.

## Rules

- A quote at or above the threshold is chased. Below it, nothing is sent, ever.
- Three steps in order from the quote's creation: a text after one day, an email after three, a call task after seven.
- One step at a time. The next is not considered until the previous one has gone.
- Approval, decline or expiry stops the chase immediately, including a step that was already due.
- Every send carries an idempotency key, `quote:step`, so a retry, a restart or a double tick cannot repeat it.

## The two failures it is built against

1. **The double send.** A retry or a restart repeats yesterday's message. Prevented by recording the step before returning it and checking the log as well as the quote's own state.
2. **The chase that continues after yes.** The customer approves and the next reminder still goes out. Prevented by re-checking status inside the tick, not only when the step comes due.

Both are tests, not claims.

## Evidence

```
python3 -m unittest test_engine -v     # 11 tests, all passing
```

Step order, the threshold boundary at exactly 1500, below-threshold never chased, same-day double tick, restart persistence, approval mid-flight, decline, two quotes chased independently, the readback, and nothing sent before its time.

`.github/workflows/tests.yml` runs them on every push. The suite was shown to fail before the badge went up: removing the below-threshold guard from `engine.py` made a quote at 1499.99 get a nudge, and `test_engine` failed on exactly that case.

## What it does not do

- It does not send. No SMS gateway, no SMTP, no CRM. Those are the client's own accounts.
- It does not handle timezones per customer; the caller passes the time.
- It does not track opens, only sends.
- It does not write the wording. That belongs to whoever writes the copy, and the copy is what the customer judges.
- The numbers in the demo are invented and labelled as invented on the page.

Built for the clinic lane first, where a treatment plan above a threshold is exactly the quote nobody chases.

## Licence

MIT, Copyright (c) 2026 Mohamed Ouda. See `LICENSE`.
