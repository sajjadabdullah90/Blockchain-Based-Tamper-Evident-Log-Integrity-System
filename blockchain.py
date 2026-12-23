"""
Core pure-Python hash-chain blockchain logic for the Tamper-Evident Log Integrity System.

This module intentionally contains NO UI (Streamlit) and NO Web3/Ethereum code so that
the cryptographic hash-chain and proof-of-work mechanics remain self-contained, testable,
and easy to explain independently of the storage and smart-contract layers.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

VALID_LOG_LEVELS: tuple[str, ...] = ("INFO", "WARNING", "ERROR", "CRITICAL")
GENESIS_PREVIOUS_HASH: str = "0" * 64
DEFAULT_DIFFICULTY: int = 3


def canonical_json(data: Any) -> str:
    """Serialize data deterministically with sorted keys and fixed separators.

    Canonical serialization guarantees that identical fields always produce the
    exact same byte sequence and therefore the exact same SHA-256 digest across
    runs and platforms.
    """
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def compute_data_hash(log_data: dict[str, str]) -> str:
    """Compute the SHA-256 hex digest of a log entry's canonical JSON payload."""
    normalized = {
        "source": str(log_data.get("source", "")),
        "level": str(log_data.get("level", "")),
        "user": str(log_data.get("user", "")),
        "message": str(log_data.get("message", "")),
    }
    return hashlib.sha256(canonical_json(normalized).encode("utf-8")).hexdigest()


@dataclass
class Block:
    """Represents a single mined block in the local tamper-evident log chain.

    Note: Off-chain/on-chain synchronization metadata (such as `tx_hash` and
    `anchored` status) is stored separately in SQLite and is NOT included in
    the hashed fields, so anchoring a block after mining never alters its hash.
    """

    index: int
    timestamp: str
    log_data: dict[str, str]
    previous_hash: str
    nonce: int = 0
    hash: str = ""

    def hashed_payload(self) -> dict[str, Any]:
        """Return the exact dictionary of fields included in the block hash."""
        return {
            "index": self.index,
            "timestamp": self.timestamp,
            "log_data": {
                "source": str(self.log_data.get("source", "")),
                "level": str(self.log_data.get("level", "")),
                "user": str(self.log_data.get("user", "")),
                "message": str(self.log_data.get("message", "")),
            },
            "previous_hash": self.previous_hash,
            "nonce": self.nonce,
        }

    def compute_hash(self) -> str:
        """Compute the SHA-256 hex digest of this block's canonical payload."""
        encoded = canonical_json(self.hashed_payload()).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def data_hash(self) -> str:
        """Return the SHA-256 hex digest of just the log_data dictionary."""
        return compute_data_hash(self.log_data)

    def mine(self, difficulty: int = DEFAULT_DIFFICULTY) -> str:
        """Find a nonce such that `compute_hash()` starts with `difficulty` zeros."""
        if difficulty < 1:
            raise ValueError("Difficulty must be at least 1.")
        target = "0" * difficulty
        self.nonce = 0
        computed = self.compute_hash()
        while not computed.startswith(target):
            self.nonce += 1
            computed = self.compute_hash()
        self.hash = computed
        return self.hash

    def to_dict(self) -> dict[str, Any]:
        """Convert the block into a plain JSON-serializable dictionary."""
        return {
            "index": self.index,
            "timestamp": self.timestamp,
            "log_data": dict(self.log_data),
            "previous_hash": self.previous_hash,
            "nonce": self.nonce,
            "hash": self.hash,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Block":
        """Reconstruct a Block instance from a dictionary."""
        return cls(
            index=int(data["index"]),
            timestamp=str(data["timestamp"]),
            log_data=dict(data["log_data"]),
            previous_hash=str(data["previous_hash"]),
            nonce=int(data["nonce"]),
            hash=str(data["hash"]),
        )


@dataclass
class VerificationIssue:
    """Describes a single integrity check failure discovered during verification."""

    block_index: int
    check_failed: str
    reason: str
    expected: str
    found: str
    row_position: Optional[int] = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class VerificationResult:
    """Structured report returned by `Blockchain.verify_chain()`."""

    status: str  # "INTACT" or "TAMPERED"
    first_broken_block: Optional[int]
    issues: list[VerificationIssue] = field(default_factory=list)
    valid_blocks: int = 0
    invalid_blocks: int = 0
    missing_blocks: int = 0
    total_local_blocks: int = 0
    on_chain_total: Optional[int] = None
    on_chain_checked: bool = False
    on_chain_notice: str = ""
    broken_positions: set[int] = field(default_factory=set)
    fingerprint: str = ""
    verified_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "first_broken_block": self.first_broken_block,
            "issues": [issue.to_dict() for issue in self.issues],
            "valid_blocks": self.valid_blocks,
            "invalid_blocks": self.invalid_blocks,
            "missing_blocks": self.missing_blocks,
            "total_local_blocks": self.total_local_blocks,
            "on_chain_total": self.on_chain_total,
            "on_chain_checked": self.on_chain_checked,
            "on_chain_notice": self.on_chain_notice,
            "broken_positions": sorted(self.broken_positions),
            "fingerprint": self.fingerprint,
            "verified_at": self.verified_at,
        }


def validate_log_data(log_data: dict[str, Any]) -> dict[str, str]:
    """Validate and normalize log entry fields before creating a block."""
    source = str(log_data.get("source", "")).strip()
    level = str(log_data.get("level", "")).strip().upper()
    user = str(log_data.get("user", "")).strip()
    message = str(log_data.get("message", "")).strip()

    if not source:
        raise ValueError("Log 'source' cannot be empty.")
    if level not in VALID_LOG_LEVELS:
        raise ValueError(
            f"Invalid log level '{level}'. Must be one of: {', '.join(VALID_LOG_LEVELS)}."
        )
    if not user:
        raise ValueError("Log 'user' cannot be empty.")
    if not message:
        raise ValueError("Log 'message' cannot be empty.")

    return {
        "source": source,
        "level": level,
        "user": user,
        "message": message,
    }


class Blockchain:
    """In-memory representation of the local SHA-256 hash-chain."""

    def __init__(
        self,
        blocks: Optional[list[Block]] = None,
        difficulty: int = DEFAULT_DIFFICULTY,
        auto_create_genesis: bool = True,
    ) -> None:
        if not 1 <= difficulty <= 5:
            raise ValueError("Difficulty must be between 1 and 5.")
        self.difficulty: int = difficulty
        self.chain: list[Block] = list(blocks) if blocks is not None else []
        if not self.chain and auto_create_genesis:
            self.create_genesis_block()

    def create_genesis_block(self) -> Block:
        """Create, mine, and append block #0 (the genesis block)."""
        if self.chain:
            return self.chain[0]
        genesis = Block(
            index=0,
            timestamp=datetime.now(timezone.utc).isoformat(),
            log_data={
                "source": "SYSTEM",
                "level": "INFO",
                "user": "system",
                "message": "Genesis Block - Tamper-Evident Log Chain Initialized",
            },
            previous_hash=GENESIS_PREVIOUS_HASH,
        )
        genesis.mine(self.difficulty)
        self.chain.append(genesis)
        return genesis

    @property
    def last_block(self) -> Optional[Block]:
        """Return the latest block in the chain, or None if empty."""
        return self.chain[-1] if self.chain else None

    def add_block(self, log_data: dict[str, Any]) -> Block:
        """Validate log data, link to the previous hash, mine PoW, and append."""
        if not self.chain:
            self.create_genesis_block()

        cleaned = validate_log_data(log_data)
        prev = self.chain[-1]
        new_block = Block(
            index=len(self.chain),
            timestamp=datetime.now(timezone.utc).isoformat(),
            log_data=cleaned,
            previous_hash=prev.hash,
        )
        new_block.mine(self.difficulty)
        self.chain.append(new_block)
        return new_block

    def compute_fingerprint(self) -> str:
        """Return the SHA-256 hash of all block hashes concatenated in order."""
        concatenated = "".join(block.hash for block in self.chain)
        return hashlib.sha256(concatenated.encode("utf-8")).hexdigest()

    def verify_chain(
        self,
        on_chain_hashes: Optional[dict[int, str]] = None,
        on_chain_total: Optional[int] = None,
        contract_reachable: bool = False,
    ) -> VerificationResult:
        """Run all five per-block integrity checks plus tail-deletion count check.

        Checks performed for each block at position `pos`:
          1. Recomputed SHA-256 hash equals stored `block.hash`.
          2. `block.previous_hash` equals prior block's stored hash (or 64 zeros for genesis).
          3. Proof-of-work condition (`block.hash` starts with `difficulty` zeros).
          4. Index sequence (`block.index == pos`).
          5. On-chain `blockHash` at `pos` matches `block.hash` (if contract is reachable).

        Also checks whether `on_chain_total > len(self.chain)` to catch tail deletion
        (deleting the final block(s) locally). Any block after the first broken link is
        also flagged invalid due to broken chain link.
        """
        verified_at = datetime.now(timezone.utc).isoformat()
        fingerprint = self.compute_fingerprint()
        issues: list[VerificationIssue] = []
        broken_positions: set[int] = set()
        first_broken_block: Optional[int] = None
        first_broken_pos: Optional[int] = None
        target_prefix = "0" * self.difficulty

        if not self.chain:
            if contract_reachable and on_chain_total and on_chain_total > 0:
                issues.append(
                    VerificationIssue(
                        block_index=0,
                        check_failed="On-Chain Count Mismatch",
                        reason=f"{on_chain_total} blocks missing locally (deleted)",
                        expected=f"{on_chain_total} blocks",
                        found="0 blocks",
                        row_position=None,
                    )
                )
                return VerificationResult(
                    status="TAMPERED",
                    first_broken_block=0,
                    issues=issues,
                    valid_blocks=0,
                    invalid_blocks=0,
                    missing_blocks=on_chain_total,
                    total_local_blocks=0,
                    on_chain_total=on_chain_total,
                    on_chain_checked=True,
                    on_chain_notice="On-chain check active: all local blocks are missing.",
                    broken_positions=set(),
                    fingerprint=fingerprint,
                    verified_at=verified_at,
                )

            issues.append(
                VerificationIssue(
                    block_index=0,
                    check_failed="Genesis Presence",
                    reason="Local blockchain is empty (genesis block missing)",
                    expected="At least 1 block (Genesis)",
                    found="0 blocks",
                    row_position=None,
                )
            )
            return VerificationResult(
                status="TAMPERED",
                first_broken_block=0,
                issues=issues,
                valid_blocks=0,
                invalid_blocks=0,
                missing_blocks=0,
                total_local_blocks=0,
                on_chain_total=on_chain_total,
                on_chain_checked=contract_reachable,
                on_chain_notice=(
                    "On-chain verification skipped: smart contract unreachable."
                    if not contract_reachable
                    else "On-chain check active."
                ),
                broken_positions=set(),
                fingerprint=fingerprint,
                verified_at=verified_at,
            )

        pending_anchor_indices: list[int] = []

        for pos, block in enumerate(self.chain):
            block_failed = False

            # Check 4: Index sequence
            if block.index != pos:
                block_failed = True
                issues.append(
                    VerificationIssue(
                        block_index=pos,
                        check_failed="Index Sequence",
                        reason=f"Expected sequential index {pos}, found {block.index}",
                        expected=str(pos),
                        found=str(block.index),
                        row_position=pos,
                    )
                )

            # Check 1: Recomputed hash equals stored hash
            recomputed = block.compute_hash()
            if recomputed != block.hash:
                block_failed = True
                issues.append(
                    VerificationIssue(
                        block_index=block.index,
                        check_failed="Hash Integrity",
                        reason="Recomputed SHA-256 hash does not match stored hash (data altered)",
                        expected=recomputed,
                        found=block.hash,
                        row_position=pos,
                    )
                )

            # Check 2: previous_hash equals prior block's stored hash
            expected_prev = (
                GENESIS_PREVIOUS_HASH if pos == 0 else self.chain[pos - 1].hash
            )
            if block.previous_hash != expected_prev:
                block_failed = True
                issues.append(
                    VerificationIssue(
                        block_index=block.index,
                        check_failed="Chain Link (previous_hash)",
                        reason=(
                            "previous_hash does not match genesis zero-hash"
                            if pos == 0
                            else f"previous_hash does not match block #{self.chain[pos - 1].index}'s stored hash"
                        ),
                        expected=expected_prev,
                        found=block.previous_hash,
                        row_position=pos,
                    )
                )

            # Check 3: Proof-of-Work condition
            if not block.hash.startswith(target_prefix):
                block_failed = True
                issues.append(
                    VerificationIssue(
                        block_index=block.index,
                        check_failed="Proof of Work",
                        reason=(
                            f"Stored hash does not satisfy difficulty {self.difficulty} "
                            f"(required prefix '{target_prefix}')"
                        ),
                        expected=f"{target_prefix}...",
                        found=block.hash,
                        row_position=pos,
                    )
                )

            # Check 5: On-chain blockHash comparison
            if contract_reachable and on_chain_hashes is not None:
                if pos in on_chain_hashes:
                    expected_on_chain = on_chain_hashes[pos].lower().removeprefix("0x")
                    local_hash = block.hash.lower().removeprefix("0x")
                    if expected_on_chain != local_hash:
                        block_failed = True
                        issues.append(
                            VerificationIssue(
                                block_index=block.index,
                                check_failed="On-Chain Anchor Match",
                                reason=(
                                    "Local block hash mismatches immutable smart contract record "
                                    "(possible re-mined or forged local chain)"
                                ),
                                expected=expected_on_chain,
                                found=local_hash,
                                row_position=pos,
                            )
                        )
                else:
                    pending_anchor_indices.append(block.index)

            if block_failed:
                broken_positions.add(pos)
                if first_broken_pos is None:
                    first_broken_pos = pos
                    first_broken_block = pos if block.index != pos else block.index
            elif first_broken_pos is not None:
                # Propagate broken-link invalidation to all downstream blocks.
                broken_positions.add(pos)
                issues.append(
                    VerificationIssue(
                        block_index=block.index,
                        check_failed="Chain Continuity",
                        reason=f"invalid due to broken chain link at block #{first_broken_block}",
                        expected=f"Unbroken chain from block #0 to #{block.index}",
                        found=f"Chain broken at block #{first_broken_block}",
                        row_position=pos,
                    )
                )

        # Check for tail deletion (on-chain has more blocks than local DB).
        missing_blocks = 0
        if contract_reachable and on_chain_total is not None:
            if on_chain_total > len(self.chain):
                missing_blocks = on_chain_total - len(self.chain)
                missing_start = len(self.chain)
                if first_broken_block is None:
                    first_broken_block = missing_start
                issues.append(
                    VerificationIssue(
                        block_index=missing_start,
                        check_failed="On-Chain Count Mismatch",
                        reason=f"{missing_blocks} blocks missing locally (deleted)",
                        expected=f"{on_chain_total} blocks",
                        found=f"{len(self.chain)} blocks",
                        row_position=None,
                    )
                )

        # Build clear notice regarding on-chain check status.
        if not contract_reachable:
            on_chain_notice = (
                "Check 5 (On-Chain Anchor Match) skipped: Ganache node or smart contract is unreachable."
            )
        elif pending_anchor_indices:
            on_chain_notice = (
                f"On-chain verification checked {len(self.chain) - len(pending_anchor_indices)} anchored "
                f"block(s); {len(pending_anchor_indices)} local block(s) are pending anchor."
            )
        else:
            on_chain_notice = (
                f"All {len(self.chain)} local block(s) verified against on-chain LogRegistry records."
            )

        status = "TAMPERED" if issues else "INTACT"
        invalid_blocks = len(broken_positions)
        valid_blocks = len(self.chain) - invalid_blocks

        return VerificationResult(
            status=status,
            first_broken_block=first_broken_block,
            issues=issues,
            valid_blocks=valid_blocks,
            invalid_blocks=invalid_blocks,
            missing_blocks=missing_blocks,
            total_local_blocks=len(self.chain),
            on_chain_total=on_chain_total,
            on_chain_checked=contract_reachable,
            on_chain_notice=on_chain_notice,
            broken_positions=broken_positions,
            fingerprint=fingerprint,
            verified_at=verified_at,
        )
