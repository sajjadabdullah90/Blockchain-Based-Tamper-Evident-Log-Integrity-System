"""
Pytest test suite for the Blockchain-Based Tamper-Evident Log Integrity System.

Core tests run purely in-memory / temporary SQLite without requiring Ganache.
Smart contract tests automatically skip with a clear message if no Ganache node
is reachable at the configured RPC URL (default http://127.0.0.1:7545).
"""

from __future__ import annotations

import os
from pathlib import Path

from typing import TYPE_CHECKING

import pytest

import storage
from blockchain import (
    GENESIS_PREVIOUS_HASH,
    Block,
    Blockchain,
)

if TYPE_CHECKING:
    from contract_client import LogRegistryClient

GANACHE_RPC = os.environ.get("GANACHE_RPC_URL", "http://127.0.0.1:7545")


def _sample_log(idx: int) -> dict[str, str]:
    return {
        "source": f"service-{idx}",
        "level": "INFO" if idx % 2 == 0 else "WARNING",
        "user": f"user{idx}",
        "message": f"Audit log event #{idx}",
    }


# ---------------------------------------------------------------------------
# Core Hash-Chain & SQLite Tests
# ---------------------------------------------------------------------------


def test_genesis_creation() -> None:
    """Genesis block is created at index 0 with 64-zero previous_hash and valid PoW."""
    bc = Blockchain(difficulty=2, auto_create_genesis=True)
    assert len(bc.chain) == 1
    genesis = bc.chain[0]
    assert genesis.index == 0
    assert genesis.previous_hash == GENESIS_PREVIOUS_HASH
    assert genesis.hash.startswith("00")
    assert genesis.hash == genesis.compute_hash()


def test_adding_blocks() -> None:
    """Adding blocks increments index, links previous_hash, and mines valid hashes."""
    bc = Blockchain(difficulty=2)
    b1 = bc.add_block(_sample_log(1))
    b2 = bc.add_block(_sample_log(2))

    assert len(bc.chain) == 3
    assert b1.index == 1
    assert b1.previous_hash == bc.chain[0].hash
    assert b2.index == 2
    assert b2.previous_hash == b1.hash
    assert b1.hash.startswith("00")
    assert b2.hash.startswith("00")


def test_valid_chain_verifies() -> None:
    """An untampered chain passes verification with status INTACT and zero issues."""
    bc = Blockchain(difficulty=2)
    for i in range(1, 5):
        bc.add_block(_sample_log(i))

    result = bc.verify_chain(contract_reachable=False)
    assert result.status == "INTACT"
    assert result.first_broken_block is None
    assert result.issues == []
    assert result.valid_blocks == 5
    assert result.invalid_blocks == 0
    assert "skipped" in result.on_chain_notice.lower()


def test_modified_data_detected() -> None:
    """Modifying a past block's message breaks Hash Integrity and flags downstream blocks."""
    bc = Blockchain(difficulty=2)
    for i in range(1, 5):
        bc.add_block(_sample_log(i))

    # Simulate direct DB tamper on block 2 without updating its hash
    bc.chain[2].log_data["message"] = "TAMPERED MESSAGE"

    result = bc.verify_chain(contract_reachable=False)
    assert result.status == "TAMPERED"
    assert result.first_broken_block == 2
    assert result.valid_blocks == 2
    assert result.invalid_blocks == 3  # blocks 2, 3, 4
    failed_checks = {iss.check_failed for iss in result.issues}
    assert "Hash Integrity" in failed_checks
    assert any(
        "invalid due to broken chain link" in iss.reason.lower()
        for iss in result.issues
    )


def test_modified_previous_hash_detected() -> None:
    """Altering previous_hash breaks both Chain Link and Hash Integrity checks."""
    bc = Blockchain(difficulty=2)
    for i in range(1, 4):
        bc.add_block(_sample_log(i))

    bc.chain[2].previous_hash = "f" * 64

    result = bc.verify_chain(contract_reachable=False)
    assert result.status == "TAMPERED"
    assert result.first_broken_block == 2
    failed_checks = {iss.check_failed for iss in result.issues}
    assert "Chain Link (previous_hash)" in failed_checks


def test_deleted_middle_block_detected() -> None:
    """Deleting a middle block breaks Index Sequence and Chain Link checks."""
    bc = Blockchain(difficulty=2)
    for i in range(1, 5):
        bc.add_block(_sample_log(i))

    del bc.chain[2]  # Remove block #2, leaving [0, 1, 3, 4]

    result = bc.verify_chain(contract_reachable=False)
    assert result.status == "TAMPERED"
    assert result.first_broken_block == 2
    failed_checks = {iss.check_failed for iss in result.issues}
    assert "Index Sequence" in failed_checks
    assert "Chain Link (previous_hash)" in failed_checks


def test_proof_of_work_check() -> None:
    """A block whose hash lacks required leading zeros fails the Proof of Work check."""
    bc = Blockchain(difficulty=3)
    bc.add_block(_sample_log(1))

    # Forge block 1 with a matching recomputed hash that does NOT satisfy 3 leading zeros
    forged = bc.chain[1]
    forged.nonce = 0
    while forged.compute_hash().startswith("000"):
        forged.nonce += 1
    forged.hash = forged.compute_hash()

    result = bc.verify_chain(contract_reachable=False)
    assert result.status == "TAMPERED"
    assert result.first_broken_block == 1
    assert any(iss.check_failed == "Proof of Work" for iss in result.issues)


def test_remined_chain_passes_local_checks_but_fails_onchain() -> None:
    """Sophisticated attack: re-mining passes local checks, proving why on-chain anchoring is needed."""
    bc = Blockchain(difficulty=2)
    for i in range(1, 5):
        bc.add_block(_sample_log(i))

    # Capture original immutable on-chain hashes before the attack
    original_on_chain_hashes = {blk.index: blk.hash for blk in bc.chain}
    original_total = len(bc.chain)

    # Attacker alters block #2 and re-mines blocks #2, #3, #4
    bc.chain[2].log_data["message"] = "REWRITTEN HISTORY"
    for idx in range(2, len(bc.chain)):
        bc.chain[idx].previous_hash = bc.chain[idx - 1].hash
        bc.chain[idx].mine(bc.difficulty)

    # Local-only verification is fooled!
    local_only = bc.verify_chain(contract_reachable=False)
    assert local_only.status == "INTACT"
    assert local_only.issues == []

    # On-chain verification immediately catches the mismatch at block #2
    with_contract = bc.verify_chain(
        on_chain_hashes=original_on_chain_hashes,
        on_chain_total=original_total,
        contract_reachable=True,
    )
    assert with_contract.status == "TAMPERED"
    assert with_contract.first_broken_block == 2
    assert any(
        iss.check_failed == "On-Chain Anchor Match" for iss in with_contract.issues
    )


def test_tail_deletion_detected_by_onchain_count() -> None:
    """Deleting the last local block(s) is caught by the on-chain count mismatch check."""
    bc = Blockchain(difficulty=2)
    for i in range(1, 5):
        bc.add_block(_sample_log(i))

    original_on_chain_hashes = {blk.index: blk.hash for blk in bc.chain}
    original_total = len(bc.chain)

    # Delete the final block locally
    bc.chain.pop()

    result = bc.verify_chain(
        on_chain_hashes=original_on_chain_hashes,
        on_chain_total=original_total,
        contract_reachable=True,
    )
    assert result.status == "TAMPERED"
    assert result.missing_blocks == 1
    assert any(
        "1 blocks missing locally (deleted)" in iss.reason for iss in result.issues
    )


def test_sqlite_persistence_and_backup_restore(tmp_path: Path) -> None:
    """SQLite saves/loads blocks cleanly and restores after direct DB tampering."""
    db_file = str(tmp_path / "test_chain.db")
    storage.init_db(db_file)

    bc = Blockchain(difficulty=2)
    bc.add_block(_sample_log(1))
    bc.add_block(_sample_log(2))

    for blk in bc.chain:
        storage.save_block(blk, anchored=False, db_path=db_file)
    storage.create_backup(db_path=db_file)

    assert storage.tamper_edit_message(1, "HACKED", db_path=db_file) is True
    loaded_blocks, _, warnings = storage.load_blocks(db_path=db_file)
    assert warnings == []
    assert loaded_blocks[1].log_data["message"] == "HACKED"

    restored = storage.restore_from_backup(db_path=db_file)
    assert restored == 3
    clean_blocks, _, _ = storage.load_blocks(db_path=db_file)
    assert clean_blocks[1].log_data["message"] == _sample_log(1)["message"]


# ---------------------------------------------------------------------------
# Smart Contract Tests (auto-skipped if Ganache is not running)
# ---------------------------------------------------------------------------


@pytest.fixture
def ganache_client(tmp_path: Path) -> "LogRegistryClient":
    """Provide a connected LogRegistryClient or skip tests if Ganache is down."""
    try:
        from contract_client import LogRegistryClient
    except ImportError as exc:
        pytest.skip(f"Web3/solcx dependencies unavailable: {exc}")

    info_file = tmp_path / "contract_info.json"
    client = LogRegistryClient(rpc_url=GANACHE_RPC, contract_info_path=info_file)
    if not client.is_connected():
        pytest.skip(
            f"Ganache node not reachable at {GANACHE_RPC}; skipping smart contract tests."
        )
    return client


def test_contract_deploy(ganache_client: LogRegistryClient) -> None:
    """LogRegistry deploys cleanly and initializes owner and zero log count."""
    accounts = ganache_client.get_accounts()
    assert len(accounts) >= 1

    deployed = ganache_client.deploy_contract(from_account=accounts[0])
    assert deployed["address"].startswith("0x")
    assert ganache_client.get_owner() == accounts[0]
    assert ganache_client.get_total_logs() == 0


def test_contract_add_log_and_read(ganache_client: LogRegistryClient) -> None:
    """addLog anchors blocks sequentially and getLog reads back exact hashes."""
    accounts = ganache_client.get_accounts()
    ganache_client.deploy_contract(from_account=accounts[0])

    bc = Blockchain(difficulty=2)
    b1 = bc.add_block(_sample_log(1))

    for blk in bc.chain:
        receipt = ganache_client.anchor_block(
            index=blk.index,
            data_hash_hex=blk.data_hash(),
            block_hash_hex=blk.hash,
            from_account=accounts[0],
        )
        assert receipt["tx_hash"]

    assert ganache_client.get_total_logs() == 2
    rec1 = ganache_client.get_log(1)
    assert rec1["index"] == 1
    assert rec1["block_hash"] == b1.hash
    assert rec1["data_hash"] == b1.data_hash()


def test_contract_order_enforcement(ganache_client: LogRegistryClient) -> None:
    """Calling addLog with an out-of-order index must revert."""
    accounts = ganache_client.get_accounts()
    ganache_client.deploy_contract(from_account=accounts[0])

    bc = Blockchain(difficulty=2)
    b0 = bc.chain[0]

    with pytest.raises(Exception):
        ganache_client.anchor_block(
            index=5,  # Invalid: contract expects index 0
            data_hash_hex=b0.data_hash(),
            block_hash_hex=b0.hash,
            from_account=accounts[0],
        )


def test_contract_owner_only(ganache_client: LogRegistryClient) -> None:
    """Non-owner accounts must be rejected when calling addLog."""
    accounts = ganache_client.get_accounts()
    if len(accounts) < 2:
        pytest.skip("Need at least 2 unlocked Ganache accounts to test owner-only access.")

    ganache_client.deploy_contract(from_account=accounts[0])
    bc = Blockchain(difficulty=2)
    b0 = bc.chain[0]

    with pytest.raises(Exception):
        ganache_client.anchor_block(
            index=0,
            data_hash_hex=b0.data_hash(),
            block_hash_hex=b0.hash,
            from_account=accounts[1],
        )


def test_contract_checkpoint(ganache_client: LogRegistryClient) -> None:
    """anchorCheckpoint stores and returns the latest chain fingerprint checkpoint."""
    accounts = ganache_client.get_accounts()
    ganache_client.deploy_contract(from_account=accounts[0])

    bc = Blockchain(difficulty=2)
    fp = bc.compute_fingerprint()

    res = ganache_client.anchor_checkpoint(fp, from_account=accounts[0])
    assert res["tx_hash"]

    latest = ganache_client.get_latest_checkpoint()
    assert latest is not None
    assert latest["chain_fingerprint"] == fp
    assert latest["submitter"] == accounts[0]
