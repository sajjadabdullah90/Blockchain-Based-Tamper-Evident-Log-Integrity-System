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



def test_sepolia_signed_transaction_uses_local_signing_and_raw_broadcast():
    client = LogRegistryClient(
        rpc_url="https://example.invalid",
        network_mode="sepolia",
        chain_id=11155111,
        private_key=TEST_PRIVATE_KEY,
        contract_address="0x" + "11" * 20,
        contract_abi=[],
    )
    client.get_accounts = Mock(return_value=[TEST_ADDRESS])
    client.w3.eth.get_transaction_count = Mock(return_value=7)
    client.w3.eth.get_block = Mock(return_value={"baseFeePerGas": 100})
    client.w3.eth.max_priority_fee = 3
    client.w3.eth.account.sign_transaction = Mock(return_value=Mock(rawTransaction=b"signed"))
    client.w3.eth.send_raw_transaction = Mock(return_value=bytes.fromhex("aa" * 32))
    client.w3.eth.wait_for_transaction_receipt = Mock(
        return_value={"status": 1, "blockNumber": 123, "gasUsed": 45000}
    )
    fn = Mock()
    fn.estimate_gas.return_value = 30000
    fn.build_transaction.return_value = {"to": "0x" + "11" * 20, "gas": 46000}

    tx_hash, receipt = client._send_signed(fn, TEST_ADDRESS)

    assert tx_hash == bytes.fromhex("aa" * 32)
    assert receipt["status"] == 1
    client.w3.eth.account.sign_transaction.assert_called_once()
    client.w3.eth.send_raw_transaction.assert_called_once_with(b"signed")


def test_sepolia_insufficient_funds_error_is_sanitized():
    client = LogRegistryClient(
        rpc_url="https://example.invalid",
        network_mode="sepolia",
        chain_id=11155111,
        private_key=TEST_PRIVATE_KEY,
        contract_address="0x" + "11" * 20,
        contract_abi=[],
    )
    client.get_accounts = Mock(return_value=[TEST_ADDRESS])
    client.w3.eth.get_transaction_count = Mock(return_value=0)
    client.w3.eth.get_block = Mock(return_value={"baseFeePerGas": 100})
    client.w3.eth.max_priority_fee = 3
    client.w3.eth.account.sign_transaction = Mock(return_value=Mock(rawTransaction=b"signed"))
    client.w3.eth.send_raw_transaction = Mock(
        side_effect=ValueError("insufficient funds for gas * price + value")
    )
    fn = Mock()
    fn.estimate_gas.return_value = 30000
    fn.build_transaction.return_value = {"to": "0x" + "11" * 20, "gas": 46000}

    with pytest.raises(RuntimeError, match="Insufficient Sepolia test ETH"):
        client._send_signed(fn, TEST_ADDRESS)
