from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional


class TransactionType(str, Enum):
    DEPOSIT = "DEPOSIT"
    WITHDRAWAL = "WITHDRAWAL"
    BALANCE_INQUIRY = "INQUIRY"


class TransactionStatus(str, Enum):
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


@dataclass(frozen=True)
class ATMPolicy:
    """Operational guardrails, withdrawal limits, and cash dispenser rules."""
    min_account_balance: float = 500.0
    max_single_withdrawal: float = 20_000.0
    max_daily_withdrawal_limit: float = 40_000.0
    max_single_deposit: float = 100_000.0
    max_daily_transactions: int = 10
    dispense_denomination_unit: int = 100  # Withdrawals must be multiples of 100


@dataclass
class TransactionRequest:
    """Represents a single ATM transaction request in a sequence."""
    txn_id: str
    txn_type: TransactionType
    amount: float = 0.0
    timestamp: str = ""  # e.g., "2026-11-26 10:15:00"
    day_key: str = "Day-1"  # Tracks daily cumulative withdrawal/count limits


@dataclass
class TransactionRecord:
    """Audit record for an executed or rejected ATM transaction."""
    txn_id: str
    timestamp: str
    day_key: str
    txn_type: TransactionType
    requested_amount: float
    status: TransactionStatus
    balance_before: float
    balance_after: float
    rejection_reason: Optional[str] = None


@dataclass
class SimulationSummary:
    """Aggregate summary and audit trail for the simulated ATM session."""
    account_number: str
    account_holder: str
    opening_balance: float
    closing_balance: float
    remaining_atm_cash: float
    total_requests: int
    approved_count: int
    rejected_count: int
    total_deposited: float
    total_withdrawn: float
    ledger: List[TransactionRecord] = field(default_factory=list)


class ATMTransactionSimulator:
    """Simulates a sequence of ATM transactions while enforcing account and machine limits."""

    def __init__(
        self,
        account_number: str,
        account_holder: str,
        initial_balance: float,
        atm_cash_inventory: float = 500_000.0,
        policy: Optional[ATMPolicy] = None,
    ):
        if initial_balance < 0 or atm_cash_inventory < 0:
            raise ValueError("Initial account balance and ATM cash inventory cannot be negative.")

        self.account_number = account_number
        self.account_holder = account_holder
        self.opening_balance = round(initial_balance, 2)
        self.current_balance = round(initial_balance, 2)
        self.atm_cash_inventory = round(atm_cash_inventory, 2)
        self.policy = policy or ATMPolicy()

        self._daily_withdrawn: Dict[str, float] = {}
        self._daily_txn_count: Dict[str, int] = {}
        self._ledger: List[TransactionRecord] = []

    def _validate_and_execute(self, req: TransactionRequest) -> TransactionRecord:
        bal_before = self.current_balance
        day = req.day_key or "Day-1"
        day_count = self._daily_txn_count.get(day, 0)
        day_withdrawn = self._daily_withdrawn.get(day, 0.0)

        # Global daily transaction count guardrail
        if day_count >= self.policy.max_daily_transactions:
            return TransactionRecord(
                txn_id=req.txn_id,
                timestamp=req.timestamp,
                day_key=day,
                txn_type=req.txn_type,
                requested_amount=req.amount,
                status=TransactionStatus.REJECTED,
                balance_before=bal_before,
                balance_after=bal_before,
                rejection_reason=f"Daily transaction limit ({self.policy.max_daily_transactions}) reached for {day}.",
            )

        # 1. Balance Inquiry
        if req.txn_type == TransactionType.BALANCE_INQUIRY:
            if req.amount != 0:
                return TransactionRecord(
                    txn_id=req.txn_id,
                    timestamp=req.timestamp,
                    day_key=day,
                    txn_type=req.txn_type,
                    requested_amount=req.amount,
                    status=TransactionStatus.REJECTED,
                    balance_before=bal_before,
                    balance_after=bal_before,
                    rejection_reason="Balance inquiry must have amount = 0.",
                )
            self._daily_txn_count[day] = day_count + 1
            return TransactionRecord(
                txn_id=req.txn_id,
                timestamp=req.timestamp,
                day_key=day,
                txn_type=req.txn_type,
                requested_amount=0.0,
                status=TransactionStatus.APPROVED,
                balance_before=bal_before,
                balance_after=bal_before,
            )

        # 2. Deposit
        if req.txn_type == TransactionType.DEPOSIT:
            if req.amount <= 0:
                reason = "Deposit amount must be greater than zero."
            elif req.amount % self.policy.dispense_denomination_unit != 0:
                reason = f"Deposit must be a multiple of {self.policy.dispense_denomination_unit}."
            elif req.amount > self.policy.max_single_deposit:
                reason = f"Deposit ({req.amount:,.2f}) exceeds single-deposit limit ({self.policy.max_single_deposit:,.2f})."
            else:
                self.current_balance = round(self.current_balance + req.amount, 2)
                self.atm_cash_inventory = round(self.atm_cash_inventory + req.amount, 2)
                self._daily_txn_count[day] = day_count + 1
                return TransactionRecord(
                    txn_id=req.txn_id,
                    timestamp=req.timestamp,
                    day_key=day,
                    txn_type=req.txn_type,
                    requested_amount=req.amount,
                    status=TransactionStatus.APPROVED,
                    balance_before=bal_before,
                    balance_after=self.current_balance,
                )

            return TransactionRecord(
                txn_id=req.txn_id,
                timestamp=req.timestamp,
                day_key=day,
                txn_type=req.txn_type,
                requested_amount=req.amount,
                status=TransactionStatus.REJECTED,
                balance_before=bal_before,
                balance_after=bal_before,
                rejection_reason=reason,
            )

        # 3. Withdrawal
        if req.txn_type == TransactionType.WITHDRAWAL:
            if req.amount <= 0:
                reason = "Withdrawal amount must be greater than zero."
            elif req.amount % self.policy.dispense_denomination_unit != 0:
                reason = f"Amount must be a multiple of {self.policy.dispense_denomination_unit}."
            elif req.amount > self.policy.max_single_withdrawal:
                reason = (
                    f"Amount ({req.amount:,.2f}) exceeds per-transaction withdrawal limit "
                    f"({self.policy.max_single_withdrawal:,.2f})."
                )
            elif (day_withdrawn + req.amount) > self.policy.max_daily_withdrawal_limit:
                remaining_limit = max(0.0, self.policy.max_daily_withdrawal_limit - day_withdrawn)
                reason = (
                    f"Exceeds daily withdrawal cap ({self.policy.max_daily_withdrawal_limit:,.2f}); "
                    f"remaining limit for {day}: {remaining_limit:,.2f}."
                )
            elif req.amount > self.current_balance:
                reason = f"Insufficient account funds (Available: {self.current_balance:,.2f})."
            elif (self.current_balance - req.amount) < self.policy.min_account_balance:
                reason = (
                    f"Withdrawal breaches minimum balance requirement "
                    f"({self.policy.min_account_balance:,.2f})."
                )
            elif req.amount > self.atm_cash_inventory:
                reason = f"ATM cash dispenser low (Machine cash available: {self.atm_cash_inventory:,.2f})."
            else:
                self.current_balance = round(self.current_balance - req.amount, 2)
                self.atm_cash_inventory = round(self.atm_cash_inventory - req.amount, 2)
                self._daily_withdrawn[day] = round(day_withdrawn + req.amount, 2)
                self._daily_txn_count[day] = day_count + 1
                return TransactionRecord(
                    txn_id=req.txn_id,
                    timestamp=req.timestamp,
                    day_key=day,
                    txn_type=req.txn_type,
                    requested_amount=req.amount,
                    status=TransactionStatus.APPROVED,
                    balance_before=bal_before,
                    balance_after=self.current_balance,
                )

            return TransactionRecord(
                txn_id=req.txn_id,
                timestamp=req.timestamp,
                day_key=day,
                txn_type=req.txn_type,
                requested_amount=req.amount,
                status=TransactionStatus.REJECTED,
                balance_before=bal_before,
                balance_after=bal_before,
                rejection_reason=reason,
            )

        return TransactionRecord(
            txn_id=req.txn_id,
            timestamp=req.timestamp,
            day_key=day,
            txn_type=req.txn_type,
            requested_amount=req.amount,
            status=TransactionStatus.REJECTED,
            balance_before=bal_before,
            balance_after=bal_before,
            rejection_reason=f"Unsupported transaction type: {req.txn_type}",
        )

    def process_sequence(self, requests: List[TransactionRequest]) -> SimulationSummary:
        """Executes an ordered list of transaction requests and builds a summary report."""
        for req in requests:
            record = self._validate_and_execute(req)
            self._ledger.append(record)

        approved = [r for r in self._ledger if r.status == TransactionStatus.APPROVED]
        rejected = [r for r in self._ledger if r.status == TransactionStatus.REJECTED]

        total_dep = sum(
            r.requested_amount for r in approved if r.txn_type == TransactionType.DEPOSIT
        )
        total_wd = sum(
            r.requested_amount for r in approved if r.txn_type == TransactionType.WITHDRAWAL
        )

        return SimulationSummary(
            account_number=self.account_number,
            account_holder=self.account_holder,
            opening_balance=self.opening_balance,
            closing_balance=self.current_balance,
            remaining_atm_cash=self.atm_cash_inventory,
            total_requests=len(self._ledger),
            approved_count=len(approved),
            rejected_count=len(rejected),
            total_deposited=round(total_dep, 2),
            total_withdrawn=round(total_wd, 2),
            ledger=list(self._ledger),
        )

    @staticmethod
    def format_summary(summary: SimulationSummary, currency: str = "INR") -> str:
        """Formats the transaction audit ledger and aggregate session summary."""
        width = 114
        border = "=" * width
        divider = "-" * width

        lines = [
            border,
            f"{'ATM TRANSACTION SEQUENCE AUDIT & SUMMARY':^{width}}",
            border,
            f"Account Holder : {summary.account_holder:<30} Account No      : {summary.account_number}",
            f"Opening Balance: {currency} {summary.opening_balance:>12,.2f}             Closing Balance : {currency} {summary.closing_balance:>12,.2f}",
            divider,
            f"{'TXN ID':<9} {'DAY':<7} {'TYPE':<11} {'AMOUNT':>11} {'BAL BEFORE':>12} {'BAL AFTER':>12} {'STATUS':<10} {'NOTES'}",
            divider,
        ]

        for rec in summary.ledger:
            note = rec.rejection_reason if rec.status == TransactionStatus.REJECTED else "Completed"
            lines.append(
                f"{rec.txn_id:<9} {rec.day_key:<7} {rec.txn_type.value:<11} "
                f"{rec.requested_amount:>11,.2f} {rec.balance_before:>12,.2f} "
                f"{rec.balance_after:>12,.2f} {rec.status.value:<10} {note}"
            )

        lines.extend(
            [
                divider,
                f"Total Requests : {summary.total_requests:<10} | Approved : {summary.approved_count:<8} | Rejected : {summary.rejected_count}",
                f"Total Deposited: {currency} {summary.total_deposited:>10,.2f} | Total Withdrawn: {currency} {summary.total_withdrawn:>10,.2f}",
                f"Net Balance Change: {currency} {(summary.closing_balance - summary.opening_balance):+,.2f} | Remaining ATM Cash: {currency} {summary.remaining_atm_cash:,.2f}",
                border,
            ]
        )
        return "\n".join(lines)


# --- Example Execution ---
if __name__ == "__main__":
    policy = ATMPolicy(
        min_account_balance=1_000.0,
        max_single_withdrawal=15_000.0,
        max_daily_withdrawal_limit=25_000.0,
        max_single_deposit=50_000.0,
        dispense_denomination_unit=100,
    )

    atm = ATMTransactionSimulator(
        account_number="XXXX-XXXX-4821",
        account_holder="Pranav Deshmukh",
        initial_balance=20_000.0,
        atm_cash_inventory=100_000.0,
        policy=policy,
    )

    sequence = [
        TransactionRequest("TXN-001", TransactionType.BALANCE_INQUIRY, 0.0, "09:00", "Day-1"),
        TransactionRequest("TXN-002", TransactionType.WITHDRAWAL, 12_000.0, "09:02", "Day-1"),
        TransactionRequest("TXN-003", TransactionType.WITHDRAWAL, 16_000.0, "11:15", "Day-1"),  # Exceeds single limit
        TransactionRequest("TXN-004", TransactionType.WITHDRAWAL, 14_000.0, "11:17", "Day-1"),  # Exceeds daily 25k limit (12k+14k=26k)
        TransactionRequest("TXN-005", TransactionType.WITHDRAWAL, 2_550.0, "11:18", "Day-1"),   # Invalid denomination
        TransactionRequest("TXN-006", TransactionType.DEPOSIT, 15_000.0, "14:30", "Day-1"),
        TransactionRequest("TXN-007", TransactionType.WITHDRAWAL, 15_000.0, "18:10", "Day-1"),  # Daily limit hit (12k+15k=27k > 25k)
        TransactionRequest("TXN-008", TransactionType.WITHDRAWAL, 15_000.0, "10:05", "Day-2"),  # New day -> approved
        TransactionRequest("TXN-009", TransactionType.WITHDRAWAL, 7_500.0, "12:20", "Day-2"),   # Breaches min balance (8k - 7.5k = 500 < 1000)
        TransactionRequest("TXN-010", TransactionType.DEPOSIT, -500.0, "13:00", "Day-2"),       # Negative amount
    ]

    summary_report = atm.process_sequence(sequence)
    print(atm.format_summary(summary_report))
