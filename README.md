# ATM-Transaction-Sequence-Simulation
# ATM Transaction Sequence Simulation

A stateful ATM transaction processing and validation engine written in Python. It executes an ordered sequence of **deposits**, **withdrawals**, and **balance inquiries**, tracks real-time account and cash-dispenser balances, enforces multi-layer withdrawal limits, rejects invalid operations with explicit audit reasons, and generates a formatted **Transaction Summary**.

---

## Enforced Validation & Limit Rules

Every transaction in the sequence passes through deterministic policy guardrails (`ATMPolicy`):

1. **Amount & Denomination Checks:**
   - Rejects zero or negative deposit/withdrawal amounts (`amount <= 0`).
   - Enforces dispenser note-unit multiples (`amount % dispense_denomination_unit == 0`, default `100`).
2. **Per-Transaction & Daily Cumulative Caps:**
   - **Single Withdrawal Cap:** Rejects withdrawals exceeding `max_single_withdrawal`.
   - **Daily Cumulative Withdrawal Cap:** Tracks total withdrawn per `day_key` and rejects requests pushing the daily sum past `max_daily_withdrawal_limit`.
   - **Single Deposit Cap & Daily Velocity:** Rejects deposits exceeding `max_single_deposit` or transactions exceeding `max_daily_transactions` per day.
3. **Balance & Cash Cassette Guardrails:**
   - **Minimum Balance Protection:** Rejects withdrawals that would leave `current_balance < min_account_balance`.
   - **ATM Cash Inventory Check:** Rejects withdrawals exceeding cash physically available in the ATM dispenser.

---

## Project Structure

```text
├── atm_simulator.py   # Policy config, stateful ATM simulator, validation engine & summary formatter
└── README.md          # System documentation
