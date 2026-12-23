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
    """Network-aware LogRegistry client supporting local Ganache and signed Sepolia transactions."""

    def __init__(
        self,
        rpc_url: str = DEFAULT_RPC_URL,
        contract_info_path: Path | str = DEFAULT_CONTRACT_INFO_PATH,
        timeout_seconds: int = 15,
        network_mode: str = "ganache",
        chain_id: Optional[int] = None,
        private_key: Optional[str] = None,
        contract_address: Optional[str] = None,
        contract_abi: Optional[list[dict[str, Any]]] = None,
    ) -> None:
        self.network_mode = (network_mode or "ganache").strip().lower()
        if self.network_mode not in {"ganache", "sepolia"}:
            raise ValueError("Unsupported network mode. Use 'ganache' or 'sepolia'.")
        self.rpc_url = rpc_url.strip() or DEFAULT_RPC_URL
        self.contract_info_path = Path(contract_info_path)
        self.chain_id = int(chain_id) if chain_id is not None else None
        self.contract_address = None
        self.contract_abi = contract_abi
        self._account = None

        if self.network_mode == "sepolia":
            if not self.rpc_url or not private_key or not contract_address or contract_abi is None:
                raise ValueError(
                    "Sepolia configuration is incomplete. Check SEPOLIA_RPC_URL, "
                    "WALLET_PRIVATE_KEY, CONTRACT_ADDRESS and the bundled contract ABI."
                )
            if self.chain_id != 11155111:
                raise ValueError("Sepolia requires CHAIN_ID = 11155111.")
            try:
                self._account = Web3().eth.account.from_key(private_key.strip())
                self.contract_address = Web3.to_checksum_address(contract_address.strip())
            except Exception:
                raise ValueError("Invalid Sepolia wallet key or contract address.") from None

        self.w3 = Web3(
            Web3.HTTPProvider(self.rpc_url, request_kwargs={"timeout": timeout_seconds})
        )

    def is_connected(self) -> bool:
        """Return whether the configured JSON-RPC endpoint is reachable on the expected chain."""
        try:
            if not self.w3.is_connected():
                return False
            if self.network_mode == "sepolia":
                return int(self.w3.eth.chain_id) == 11155111
            return True
        except Exception:
            return False

    def get_accounts(self) -> list[str]:
        """Return the configured signer in Sepolia mode or unlocked Ganache accounts."""
        if not self.is_connected():
            return []
        if self.network_mode == "sepolia":
            return [Web3.to_checksum_address(self._account.address)]
        try:
            return [Web3.to_checksum_address(acct) for acct in self.w3.eth.accounts]
        except Exception:
            return []

    def _resolve_account(self, from_account: Optional[str] = None) -> str:
        """Resolve and validate the transaction sender."""
        accounts = self.get_accounts()
        if not accounts:
            expected = "Sepolia RPC/signer" if self.network_mode == "sepolia" else "Ganache"
            raise RuntimeError(f"No usable account is available from {expected}.")
        if from_account:
            try:
                requested = Web3.to_checksum_address(from_account)
            except Exception:
                raise ValueError("The selected sender address is invalid.") from None
            if requested not in accounts:
                raise ValueError("Selected sender does not match the configured transaction account.")
            return requested
        return accounts[0]

    def has_saved_contract_info(self) -> bool:
        return self.get_saved_contract_info() is not None

    def get_saved_contract_info(self) -> Optional[dict[str, Any]]:
        """Return configured Sepolia contract metadata or local contract_info.json."""
        if self.network_mode == "sepolia":
            return {
                "address": self.contract_address,
                "abi": self.contract_abi,
                "deployer": self._account.address,
                "rpc_url": self.rpc_url,
                "network": "Sepolia",
            }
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
        """Deploy only in local Ganache mode; remote Sepolia contract is pre-deployed."""
        if self.network_mode == "sepolia":
            raise RuntimeError("The configured Sepolia contract is already deployed; redeployment is disabled.")
        if not self.is_connected():
            raise ConnectionError(f"Cannot connect to Ganache RPC at {self.rpc_url}.")
        deployer = self._resolve_account(from_account)
        abi, bytecode, compile_source = load_or_compile_contract(
            sol_path=sol_path, build_json_path=build_json_path
        )
        factory = self.w3.eth.contract(abi=abi, bytecode=bytecode)
        tx_hash = factory.constructor().transact({"from": deployer})
        receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash)
        contract_address = Web3.to_checksum_address(receipt["contractAddress"])
        info_payload = {
            "address": contract_address, "abi": abi, "deployer": deployer,
            "rpc_url": self.rpc_url, "compile_source": compile_source,
        }
        self.contract_info_path.write_text(json.dumps(info_payload, indent=2), encoding="utf-8")
        return {
            "address": contract_address, "tx_hash": tx_hash.hex(),
            "block_number": int(receipt["blockNumber"]), "gas_used": int(receipt["gasUsed"]),
            "deployer": deployer, "compile_source": compile_source,
        }

    def get_contract(self) -> tuple[Contract, str]:
        """Load the configured contract and ensure deployed bytecode exists."""
        if not self.is_connected():
            label = "Sepolia" if self.network_mode == "sepolia" else "Ganache"
            raise ConnectionError(f"{label} RPC is unreachable or connected to the wrong chain.")
        info = self.get_saved_contract_info()
        if not info:
            raise FileNotFoundError("No deployed LogRegistry contract is configured.")
        address = Web3.to_checksum_address(info["address"])
        code = self.w3.eth.get_code(address)
        if not code or len(code) == 0:
            raise RuntimeError(f"No contract bytecode found at {address}.")
        return self.w3.eth.contract(address=address, abi=info["abi"]), address

    def is_contract_ready(self) -> tuple[bool, str]:
        """Check RPC, deployed bytecode and (on Sepolia) signer ownership."""
        if not self.is_connected():
            if self.network_mode == "sepolia":
                return False, "Sepolia RPC unavailable or chain ID is not 11155111."
            return False, f"Ganache unreachable at {self.rpc_url}"
        try:
            contract, address = self.get_contract()
            if self.network_mode == "sepolia":
                owner = Web3.to_checksum_address(contract.functions.owner().call())
                signer = Web3.to_checksum_address(self._account.address)
                if owner != signer:
                    return False, (
                        f"Wallet/owner mismatch. Contract owner is {owner}, "
                        f"configured signer is {signer}. No transactions will be sent."
                    )
            return True, f"Connected to LogRegistry at {address}"
        except Exception as exc:
            return False, str(exc)

    def get_owner(self) -> str:
        contract, _ = self.get_contract()
        return Web3.to_checksum_address(contract.functions.owner().call())

    def get_total_logs(self) -> int:
        contract, _ = self.get_contract()
        return int(contract.functions.totalLogs().call())

    def get_total_checkpoints(self) -> int:
        contract, _ = self.get_contract()
        return int(contract.functions.totalCheckpoints().call())

    def get_log(self, index: int) -> dict[str, Any]:
        contract, _ = self.get_contract()
        idx, data_hash, block_hash, ts, submitter = contract.functions.getLog(int(index)).call()
        return {
            "index": int(idx), "data_hash": bytes32_to_hex(data_hash),
            "block_hash": bytes32_to_hex(block_hash), "timestamp": int(ts),
            "submitter": Web3.to_checksum_address(submitter),
        }

    def get_all_on_chain_hashes(self) -> tuple[dict[int, str], int]:
        contract, _ = self.get_contract()
        total = int(contract.functions.totalLogs().call())
        hashes: dict[int, str] = {}
        for i in range(total):
            idx, _, block_hash, _, _ = contract.functions.getLog(i).call()
            hashes[int(idx)] = bytes32_to_hex(block_hash)
        return hashes, total

    def _send_signed(self, function_call: Any, sender: str) -> tuple[Any, Any]:
        """Build, locally sign and broadcast a Sepolia contract transaction."""
        if self.network_mode != "sepolia":
            raise RuntimeError("Signed transaction path is only available in Sepolia mode.")
        resolved = self._resolve_account(sender)
        if Web3.to_checksum_address(resolved) != Web3.to_checksum_address(self._account.address):
            raise ValueError("Transaction sender does not match the configured signer.")
        tx_params: dict[str, Any] = {
            "from": resolved,
            "nonce": self.w3.eth.get_transaction_count(resolved, "pending"),
            "chainId": 11155111,
        }
        try:
            latest_block = self.w3.eth.get_block("latest")
            base_fee = latest_block.get("baseFeePerGas")
            if base_fee is not None:
                try:
                    priority = int(self.w3.eth.max_priority_fee)
                    tx_params["maxPriorityFeePerGas"] = priority
                    tx_params["maxFeePerGas"] = int(base_fee) * 2 + priority
                except Exception:
                    tx_params["gasPrice"] = int(self.w3.eth.gas_price)
            else:
                tx_params["gasPrice"] = int(self.w3.eth.gas_price)
            estimate = function_call.estimate_gas({"from": resolved})
            tx_params["gas"] = max(int(estimate * 1.2), int(estimate) + 10000)
            tx = function_call.build_transaction(tx_params)
            signed = self.w3.eth.account.sign_transaction(tx, self._account.key)
            raw_tx = getattr(signed, "rawTransaction", None)
            if raw_tx is None:
                raw_tx = signed.raw_transaction
            tx_hash = self.w3.eth.send_raw_transaction(raw_tx)
            receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=180)
            if int(receipt.get("status", 1)) != 1:
                raise RuntimeError("The blockchain rejected the transaction (execution reverted).")
            return tx_hash, receipt
        except Exception as exc:
            message = str(exc).lower()
            if "insufficient funds" in message:
                raise RuntimeError("Insufficient Sepolia test ETH for gas. Get free Sepolia test ETH and retry.") from None
            if "nonce" in message:
                raise RuntimeError("Sepolia transaction nonce conflict. Wait briefly and retry.") from None
            if "timeout" in message or "timed out" in message:
                raise RuntimeError("Sepolia transaction confirmation timed out. Check the transaction on Etherscan before retrying.") from None
            if isinstance(exc, RuntimeError) and "rejected" in str(exc):
                raise
            raise RuntimeError(f"Sepolia transaction failed: {type(exc).__name__}. Check RPC, wallet balance and contract permissions.") from None

    def _send_function(self, function_call: Any, sender: str) -> tuple[Any, Any]:
        if self.network_mode == "sepolia":
            return self._send_signed(function_call, sender)
        tx_hash = function_call.transact({"from": sender})
        return tx_hash, self.w3.eth.wait_for_transaction_receipt(tx_hash)

    def anchor_block(
        self, index: int, data_hash_hex: str, block_hash_hex: str,
        from_account: Optional[str] = None,
    ) -> dict[str, Any]:
        contract, _ = self.get_contract()
        sender = self._resolve_account(from_account)
        data_b32, block_b32 = hex_to_bytes32(data_hash_hex), hex_to_bytes32(block_hash_hex)
        tx_hash, receipt = self._send_function(
            contract.functions.addLog(int(index), data_b32, block_b32), sender
        )
        return {
            "tx_hash": tx_hash.hex(), "eth_block_number": int(receipt["blockNumber"]),
            "gas_used": int(receipt["gasUsed"]), "submitter": sender,
        }

    def anchor_checkpoint(
        self, fingerprint_hex: str, from_account: Optional[str] = None,
    ) -> dict[str, Any]:
        contract, _ = self.get_contract()
        sender = self._resolve_account(from_account)
        tx_hash, receipt = self._send_function(
            contract.functions.anchorCheckpoint(hex_to_bytes32(fingerprint_hex)), sender
        )
        return {
            "tx_hash": tx_hash.hex(), "eth_block_number": int(receipt["blockNumber"]),
            "gas_used": int(receipt["gasUsed"]), "submitter": sender,
        }

    def get_latest_checkpoint(self) -> Optional[dict[str, Any]]:
        contract, _ = self.get_contract()
        fp, block_count, ts, submitter = contract.functions.getLatestCheckpoint().call()
        if int(ts) == 0:
            return None
        return {
            "chain_fingerprint": bytes32_to_hex(fp), "block_count": int(block_count),
            "timestamp": int(ts), "submitter": Web3.to_checksum_address(submitter),
        }

    def get_recent_events(self, limit: int = 50) -> list[dict[str, Any]]:
        contract, _ = self.get_contract()
        events = contract.events.LogAnchored.get_logs(fromBlock=0)
        parsed: list[dict[str, Any]] = []
        for ev in reversed(events[-limit:]):
            args = ev["args"]
            parsed.append({
                "index": int(args["index"]), "block_hash": bytes32_to_hex(args["blockHash"]),
                "submitter": Web3.to_checksum_address(args["submitter"]),
                "tx_hash": ev["transactionHash"].hex(),
                "eth_block_number": int(ev["blockNumber"]),
            })
        return parsed

