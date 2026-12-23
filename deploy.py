"""
Command-line deployment script for `contracts/LogRegistry.sol`.

Compiles the smart contract with py-solc-x (Solidity 0.8.19, EVM target "paris")
or loads `build/LogRegistry.json` if present, deploys it to Ganache using an
unlocked account, and saves the contract address + ABI to `contract_info.json`.
"""

from __future__ import annotations

import argparse
import sys

from contract_client import DEFAULT_RPC_URL, LogRegistryClient


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compile and deploy LogRegistry.sol to a local Ganache node."
    )
    parser.add_argument(
        "--rpc",
        default=DEFAULT_RPC_URL,
        help=f"Ganache JSON-RPC URL (default: {DEFAULT_RPC_URL})",
    )
    parser.add_argument(
        "--account-index",
        type=int,
        default=0,
        help="Index of the Ganache unlocked account to deploy from (default: 0)",
    )
    args = parser.parse_args()

    client = LogRegistryClient(rpc_url=args.rpc)
    if not client.is_connected():
        print(
            f"[ERROR] Could not connect to Ganache at {args.rpc}. "
            "Make sure Ganache is running and try again.",
            file=sys.stderr,
        )
        return 1

    accounts = client.get_accounts()
    if not accounts:
        print("[ERROR] No unlocked accounts available on Ganache.", file=sys.stderr)
        return 1

    if args.account_index < 0 or args.account_index >= len(accounts):
        print(
            f"[ERROR] account-index {args.account_index} out of range (0..{len(accounts) - 1}).",
            file=sys.stderr,
        )
        return 1

    selected_account = accounts[args.account_index]
    print(f"Connected to Ganache at {args.rpc}")
    print(f"Deploying LogRegistry from account: {selected_account}")

    try:
        result = client.deploy_contract(from_account=selected_account)
    except Exception as exc:
        print(f"[ERROR] Deployment failed: {exc}", file=sys.stderr)
        return 1

    print("Deployment successful!")
    print(f"  Contract Address : {result['address']}")
    print(f"  Transaction Hash : {result['tx_hash']}")
    print(f"  Block Number     : {result['block_number']}")
    print(f"  Gas Used         : {result['gas_used']}")
    print(f"  Compile Source   : {result['compile_source']}")
    print(f"  Saved Info File  : {client.contract_info_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
