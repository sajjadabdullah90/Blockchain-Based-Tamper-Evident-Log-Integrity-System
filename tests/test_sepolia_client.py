from unittest.mock import Mock

import pytest
from eth_account import Account
from web3 import Web3

from contract_client import LogRegistryClient, hex_to_bytes32, bytes32_to_hex


TEST_PRIVATE_KEY = "0x" + "01".zfill(64)
TEST_ADDRESS = Account.from_key(TEST_PRIVATE_KEY).address


def test_hex_to_bytes32_accepts_sha256_hex():
    value = "ab" * 32
    assert hex_to_bytes32(value) == bytes.fromhex(value)
    assert hex_to_bytes32("0x" + value) == bytes.fromhex(value)


def test_hex_to_bytes32_rejects_wrong_length():
    with pytest.raises(ValueError):
        hex_to_bytes32("abcd")


def test_bytes32_to_hex_normalizes_bytes():
    assert bytes32_to_hex(bytes.fromhex("cd" * 32)) == "cd" * 32


def test_sepolia_requires_expected_chain_id():
    with pytest.raises(ValueError, match="CHAIN_ID"):
        LogRegistryClient(
            rpc_url="https://example.invalid",
            network_mode="sepolia",
            chain_id=1,
            private_key=TEST_PRIVATE_KEY,
            contract_address="0x" + "11" * 20,
            contract_abi=[],
        )


def test_sepolia_derives_signer_address_without_exposing_key():
    client = LogRegistryClient(
        rpc_url="https://example.invalid",
        network_mode="sepolia",
        chain_id=11155111,
        private_key=TEST_PRIVATE_KEY,
        contract_address="0x" + "11" * 20,
        contract_abi=[],
    )
    assert client._account.address == TEST_ADDRESS
    assert client.get_saved_contract_info()["address"] == Web3.to_checksum_address("0x" + "11" * 20)


def test_sepolia_never_allows_remote_redeployment():
    client = LogRegistryClient(
        rpc_url="https://example.invalid",
        network_mode="sepolia",
        chain_id=11155111,
        private_key=TEST_PRIVATE_KEY,
        contract_address="0x" + "11" * 20,
        contract_abi=[],
    )
    with pytest.raises(RuntimeError, match="redeployment is disabled"):
        client.deploy_contract()


def test_owner_mismatch_blocks_contract_readiness():
    client = LogRegistryClient(
        rpc_url="https://example.invalid",
        network_mode="sepolia",
        chain_id=11155111,
        private_key=TEST_PRIVATE_KEY,
        contract_address="0x" + "11" * 20,
        contract_abi=[],
    )
    client.is_connected = Mock(return_value=True)
    fake_contract = Mock()
    fake_contract.functions.owner.return_value.call.return_value = "0x" + "22" * 20
    client.get_contract = Mock(return_value=(fake_contract, client.contract_address))
    ready, message = client.is_contract_ready()
    assert not ready
    assert "Wallet/owner mismatch" in message
