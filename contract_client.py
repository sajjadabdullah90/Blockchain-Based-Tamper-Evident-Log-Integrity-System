"""
Web3.py client for compiling, deploying, and interacting with `LogRegistry.sol` on Ganache.

Design constraints respected throughout:
  - Uses web3.py 6.x (`Web3.HTTPProvider` + Ganache unlocked accounts via `.transact()`).
  - Never uses raw private-key signing or hardcoded chain IDs.
  - Compiles Solidity 0.8.19 with `evmVersion: "paris"` (avoids PUSH0 on older Ganache).
  - Falls back to `build/LogRegistry.json` if present (for Remix-compiled artifacts).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

import solcx
from web3 import Web3
from web3.contract import Contract

PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_RPC_URL = "http://127.0.0.1:7545"
DEFAULT_CONTRACT_SOL_PATH = PROJECT_ROOT / "contracts" / "LogRegistry.sol"
DEFAULT_BUILD_JSON_PATH = PROJECT_ROOT / "build" / "LogRegistry.json"
DEFAULT_CONTRACT_INFO_PATH = PROJECT_ROOT / "contract_info.json"
SOLC_VERSION = "0.8.19"


def hex_to_bytes32(hex_str: str) -> bytes:
    """Convert a 64-character SHA-256 hex string (with or without 0x) into 32 bytes."""
    cleaned = hex_str.strip().lower().removeprefix("0x")
    if len(cleaned) != 64:
        raise ValueError(
            f"Expected 64 hex characters for bytes32 hash, got {len(cleaned)} chars."
        )
    return bytes.fromhex(cleaned)


def bytes32_to_hex(raw: bytes) -> str:
    """Normalize a 32-byte Web3/HexBytes value into a lowercase 64-char hex string."""
    return bytes(raw).hex()


def load_or_compile_contract(
    sol_path: Path | str = DEFAULT_CONTRACT_SOL_PATH,
    build_json_path: Path | str = DEFAULT_BUILD_JSON_PATH,
) -> tuple[list[dict[str, Any]], str, str]:
    """Load ABI & bytecode from `build/LogRegistry.json` if present, else compile via py-solc-x.

    Returns:
        (abi, bytecode_hex, source_label)
    """
    build_file = Path(build_json_path)
    if build_file.exists():
        data = json.loads(build_file.read_text(encoding="utf-8"))
        abi = data.get("abi")
        bytecode = data.get("bytecode")
        if not bytecode and isinstance(data.get("data"), dict):
            bytecode = (
                data["data"].get("bytecode", {}).get("object")
            )
        if isinstance(abi, list) and isinstance(bytecode, str) and bytecode.strip():
            return abi, bytecode, f"build artifact ({build_file.name})"

    sol_file = Path(sol_path)
    if not sol_file.exists():
        raise FileNotFoundError(f"Solidity source file not found: {sol_file}")

    installed = [str(v) for v in solcx.get_installed_solc_versions()]
    if SOLC_VERSION not in installed:
        solcx.install_solc(SOLC_VERSION)

    source_code = sol_file.read_text(encoding="utf-8")
    compiled = solcx.compile_standard(
        {
            "language": "Solidity",
            "sources": {"LogRegistry.sol": {"content": source_code}},
            "settings": {
                "evmVersion": "paris",
                "optimizer": {"enabled": True, "runs": 200},
                "outputSelection": {
                    "*": {
                        "*": ["abi", "metadata", "evm.bytecode", "evm.sourceMap"]
                    }
                },
            },
        },
        solc_version=SOLC_VERSION,
    )

    contract_data = compiled["contracts"]["LogRegistry.sol"]["LogRegistry"]
    abi = contract_data["abi"]
    bytecode = contract_data["evm"]["bytecode"]["object"]
    if not bytecode:
        raise RuntimeError("Compiled LogRegistry bytecode is empty.")

    return abi, bytecode, f"py-solc-x {SOLC_VERSION} (evm=paris)"


class LogRegistryClient:
    """High-level wrapper around Web3.py for the `LogRegistry` smart contract."""

    def __init__(
        self,
        rpc_url: str = DEFAULT_RPC_URL,
        contract_info_path: Path | str = DEFAULT_CONTRACT_INFO_PATH,
        timeout_seconds: int = 4,
    ) -> None:
        self.rpc_url = rpc_url.strip() or DEFAULT_RPC_URL
        self.contract_info_path = Path(contract_info_path)
        self.w3 = Web3(
            Web3.HTTPProvider(
                self.rpc_url, request_kwargs={"timeout": timeout_seconds}
            )
        )

    def is_connected(self) -> bool:
        """Return True if the Ganache JSON-RPC endpoint responds cleanly."""
        try:
            return bool(self.w3.is_connected())
        except Exception:
            return False

    def get_accounts(self) -> list[str]:
        """Return unlocked Ganache accounts as checksummed Ethereum addresses."""
        if not self.is_connected():
            return []
        try:
            return [Web3.to_checksum_address(acct) for acct in self.w3.eth.accounts]
        except Exception:
            return []

    def _resolve_account(self, from_account: Optional[str] = None) -> str:
        """Select a valid unlocked account from Ganache."""
        accounts = self.get_accounts()
        if not accounts:
            raise RuntimeError(
                f"No unlocked accounts found on Ganache at {self.rpc_url}."
            )
        if from_account:
            checksummed = Web3.to_checksum_address(from_account)
            if checksummed in accounts:
                return checksummed
        return accounts[0]

    def has_saved_contract_info(self) -> bool:
        """Return True if `contract_info.json` exists on disk."""
        return self.contract_info_path.exists()

    def get_saved_contract_info(self) -> Optional[dict[str, Any]]:
        """Read `contract_info.json` if it exists and is valid JSON."""
        if not self.contract_info_path.exists():
            return None
        try:
            data = json.loads(self.contract_info_path.read_text(encoding="utf-8"))
            if "address" in data and "abi" in data:
                return data
            return None
        except Exception:
            return None

    def deploy_contract(
        self,
        from_account: Optional[str] = None,
        sol_path: Path | str = DEFAULT_CONTRACT_SOL_PATH,
        build_json_path: Path | str = DEFAULT_BUILD_JSON_PATH,
    ) -> dict[str, Any]:
        """Compile (or load build JSON) and deploy `LogRegistry` to Ganache."""
        if not self.is_connected():
            raise ConnectionError(
                f"Cannot connect to Ganache RPC at {self.rpc_url}."
            )

        deployer = self._resolve_account(from_account)
        abi, bytecode, compile_source = load_or_compile_contract(
            sol_path=sol_path, build_json_path=build_json_path
        )

        factory = self.w3.eth.contract(abi=abi, bytecode=bytecode)
        tx_hash = factory.constructor().transact({"from": deployer})
        receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash)

        contract_address = Web3.to_checksum_address(receipt["contractAddress"])
        info_payload = {
            "address": contract_address,
            "abi": abi,
            "deployer": deployer,
            "rpc_url": self.rpc_url,
            "compile_source": compile_source,
        }
        self.contract_info_path.write_text(
            json.dumps(info_payload, indent=2), encoding="utf-8"
        )

        return {
            "address": contract_address,
            "tx_hash": tx_hash.hex(),
            "block_number": int(receipt["blockNumber"]),
            "gas_used": int(receipt["gasUsed"]),
            "deployer": deployer,
            "compile_source": compile_source,
        }

    def get_contract(self) -> tuple[Contract, str]:
        """Load the deployed `LogRegistry` contract instance and verify bytecode exists."""
        if not self.is_connected():
            raise ConnectionError(
                f"Ganache node is unreachable at {self.rpc_url}."
            )

        info = self.get_saved_contract_info()
        if not info:
            raise FileNotFoundError(
                "No deployed contract found (contract_info.json missing). Please deploy the contract first."
            )

        address = Web3.to_checksum_address(info["address"])
        code = self.w3.eth.get_code(address)
        if not code or len(code) == 0:
            raise RuntimeError(
                f"No contract bytecode found at {address}. Ganache may have been restarted; please redeploy."
            )

        contract = self.w3.eth.contract(address=address, abi=info["abi"])
        return contract, address

    def is_contract_ready(self) -> tuple[bool, str]:
        """Return (ready, human_readable_status_message) without throwing."""
        if not self.is_connected():
            return False, f"Ganache unreachable at {self.rpc_url}"
        try:
            _, address = self.get_contract()
            return True, f"Connected to LogRegistry at {address}"
        except Exception as exc:
            return False, str(exc)

    def get_owner(self) -> str:
        """Return the contract owner address."""
        contract, _ = self.get_contract()
        return Web3.to_checksum_address(contract.functions.owner().call())

    def get_total_logs(self) -> int:
        """Return the number of log records stored on-chain."""
        contract, _ = self.get_contract()
        return int(contract.functions.totalLogs().call())

    def get_log(self, index: int) -> dict[str, Any]:
        """Fetch a single anchored log record from the smart contract."""
        contract, _ = self.get_contract()
        idx, data_hash, block_hash, ts, submitter = contract.functions.getLog(
            int(index)
        ).call()
        return {
            "index": int(idx),
            "data_hash": bytes32_to_hex(data_hash),
            "block_hash": bytes32_to_hex(block_hash),
            "timestamp": int(ts),
            "submitter": Web3.to_checksum_address(submitter),
        }

    def get_all_on_chain_hashes(self) -> tuple[dict[int, str], int]:
        """Return ({index: block_hash_hex}, total_logs) for every on-chain record."""
        contract, _ = self.get_contract()
        total = int(contract.functions.totalLogs().call())
        hashes: dict[int, str] = {}
        for i in range(total):
            idx, _, block_hash, _, _ = contract.functions.getLog(i).call()
            hashes[int(idx)] = bytes32_to_hex(block_hash)
        return hashes, total

    def anchor_block(
        self,
        index: int,
        data_hash_hex: str,
        block_hash_hex: str,
        from_account: Optional[str] = None,
    ) -> dict[str, Any]:
        """Anchor a single local block hash onto `LogRegistry` via `.transact()`."""
        contract, _ = self.get_contract()
        sender = self._resolve_account(from_account)
        data_b32 = hex_to_bytes32(data_hash_hex)
        block_b32 = hex_to_bytes32(block_hash_hex)

        tx_hash = contract.functions.addLog(
            int(index), data_b32, block_b32
        ).transact({"from": sender})
        receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash)

        return {
            "tx_hash": tx_hash.hex(),
            "eth_block_number": int(receipt["blockNumber"]),
            "gas_used": int(receipt["gasUsed"]),
            "submitter": sender,
        }

    def anchor_checkpoint(
        self,
        fingerprint_hex: str,
        from_account: Optional[str] = None,
    ) -> dict[str, Any]:
        """Anchor a chain-wide SHA-256 fingerprint checkpoint on-chain."""
        contract, _ = self.get_contract()
        sender = self._resolve_account(from_account)
        fp_b32 = hex_to_bytes32(fingerprint_hex)

        tx_hash = contract.functions.anchorCheckpoint(fp_b32).transact(
            {"from": sender}
        )
        receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash)
        return {
            "tx_hash": tx_hash.hex(),
            "eth_block_number": int(receipt["blockNumber"]),
            "gas_used": int(receipt["gasUsed"]),
            "submitter": sender,
        }

    def get_latest_checkpoint(self) -> Optional[dict[str, Any]]:
        """Read the latest on-chain checkpoint, or None if no checkpoint has been anchored."""
        contract, _ = self.get_contract()
        fp, block_count, ts, submitter = contract.functions.getLatestCheckpoint().call()
        if int(ts) == 0:
            return None
        return {
            "chain_fingerprint": bytes32_to_hex(fp),
            "block_count": int(block_count),
            "timestamp": int(ts),
            "submitter": Web3.to_checksum_address(submitter),
        }

    def get_recent_events(self, limit: int = 50) -> list[dict[str, Any]]:
        """Read `LogAnchored` events from block 0 up to latest, newest first."""
        contract, _ = self.get_contract()
        events = contract.events.LogAnchored.get_logs(fromBlock=0)
        parsed: list[dict[str, Any]] = []
        for ev in reversed(events[-limit:]):
            args = ev["args"]
            parsed.append(
                {
                    "index": int(args["index"]),
                    "block_hash": bytes32_to_hex(args["blockHash"]),
                    "submitter": Web3.to_checksum_address(args["submitter"]),
                    "tx_hash": ev["transactionHash"].hex(),
                    "eth_block_number": int(ev["blockNumber"]),
                }
            )
        return parsed
