# Blockchain-Based Tamper-Evident Log Integrity System

**Course:** Blockchain Technologies  
**Program:** BS (IT), 7th Semester — Fall 2026  
**Institution:** Bahria University, Karachi Campus  
**Submitted to:** Sir Muhammad Ahsan  
**Submitted on:** 23 December 2026  
**Project team:** Syed Abdullah, Noor ul Hassan, Syeda Ummelaila Raza

## 1. Executive Summary

System and security audit logs support digital forensics, compliance auditing, and incident response. Conventional log files and ordinary databases can be altered, deleted, or backdated by privileged insiders or attackers with write access.

This project addresses that risk with a dual-layer cryptographic design. Each audit log entry is canonically serialized, hashed with SHA-256, and mined into a Proof-of-Work hash chain persisted in SQLite. A second trust layer anchors block hashes and full-chain fingerprint checkpoints to an append-only Ethereum smart contract named `LogRegistry.sol`.

The Streamlit dashboard provides log ingestion, blockchain exploration, integrity verification, controlled tamper simulation, smart-contract interaction, and export facilities.

## 2. Core Technology Stack

- Python
- Streamlit
- SQLite
- Solidity 0.8.19 (EVM target: paris)
- Web3.py
- Ganache for local Ethereum development
- Ethereum Sepolia testnet support for remote deployment
- Pytest

## 3. System Architecture

The system is organized into four cooperating layers.

### 3.1 Local SHA-256 Proof-of-Work Chain

Implemented in `blockchain.py`. Log fields (`source`, `level`, `user`, and `message`) are serialized canonically using sorted keys and fixed separators. Each block includes the previous block hash. A nonce is searched until the SHA-256 block hash satisfies the configured difficulty target (1–5 leading zeros).

### 3.2 SQLite Persistence

Implemented in `storage.py`. The database stores mined blocks, pre-tamper backup snapshots in `blocks_backup`, verification history in `verification_history`, and configuration metadata in `meta`.

### 3.3 Ethereum Smart Contract

The Solidity contract is `contracts/LogRegistry.sol`. It is owner-controlled and append-only. It stores log data hashes and block hashes in sequence and supports full-chain fingerprint checkpoints. `contract_client.py` provides the Web3 interface.

The project supports Ganache for local development and a remotely signed Sepolia mode when the corresponding Streamlit secrets are configured. Sepolia mode uses a configured RPC endpoint, contract address, chain ID, and signer key. Private keys and RPC credentials must remain in Streamlit Secrets or another secure environment-variable store; they must never be committed to this repository.

### 3.4 Streamlit Dashboard

Implemented primarily in `app.py` and `ui_theme.py`. The dark-themed interface contains seven operational pages:

1. **Dashboard** — chain status, mined-block totals, Proof-of-Work difficulty, and integrity metrics.
2. **Add Log** — single-entry logging and bulk CSV/TXT imports.
3. **Blockchain Explorer** — block indices, timestamps, payloads, nonces, previous hashes, and block hashes.
4. **Verify Integrity** — recomputes hashes and checks chain-link continuity; records verification results.
5. **Tamper Simulator** — safely demonstrates record modification and detection, with pre-tamper backup snapshots.
6. **Smart Contract** — connects to the configured Ethereum network, manages contract interaction, and anchors block hashes/checkpoints.
7. **Export** — exports audit logs, blockchain records, and verification artifacts.

## 4. Data Flow and Tamper Detection

1. An audit record is accepted by the application.
2. Its fields are canonically serialized to ensure deterministic hashing.
3. SHA-256 Proof-of-Work mining produces a block hash that includes the previous block hash.
4. The block is stored in SQLite.
5. The application can anchor the block's data hash and block hash, and can submit a full-chain checkpoint, to the configured smart contract.
6. Integrity verification recomputes hashes and checks link continuity. Changes to stored records are detected when the recomputed values no longer match the recorded chain.

Before the tamper simulator changes stored records, the application creates a backup snapshot so the demonstration can be recovered.

## 5. Repository Structure

```text
.streamlit/
  config.toml
contracts/
  LogRegistry.sol
app.py
blockchain.py
contract_client.py
deploy.py
requirements.txt
storage.py
test_blockchain.py
ui_theme.py
README.md
docs/
  PROJECT_REPORT.md
```

## 6. Local Setup and Execution

### 6.1 Install dependencies

**Windows PowerShell**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**Linux / macOS**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 6.2 Start Ganache

Run Ganache GUI (Quickstart Ethereum) or:

```bash
npx ganache --port 7545
```

The default local RPC endpoint is `http://127.0.0.1:7545`.

### 6.3 Deploy the contract and launch the dashboard

```bash
python deploy.py
streamlit run app.py
```

The contract can also be deployed through the dashboard's Smart Contract page in local Ganache mode.

### 6.4 Run tests

```bash
pytest -v
```

The local test suite validates canonical serialization, SHA-256 Proof-of-Work, block linking, tamper detection, and SQLite persistence. Contract integration tests run when the configured local Ganache node is reachable and otherwise skip as designed.

## 7. Hosted Sepolia Configuration

For hosted Sepolia operation, configure these values in Streamlit Cloud **App settings → Secrets**:

```toml
SEPOLIA_RPC_URL = "YOUR_SEPOLIA_HTTPS_RPC_URL"
CONTRACT_ADDRESS = "YOUR_DEPLOYED_CONTRACT_ADDRESS"
CHAIN_ID = 11155111
WALLET_PRIVATE_KEY = "YOUR_DEDICATED_TEST_WALLET_PRIVATE_KEY"
```

Use a dedicated test wallet only. Never place real wallet private keys, RPC credentials, or other secrets in source code, README files, screenshots, or Git history. Sepolia is a test network; test ETH is not real money.

## 8. Project Resources

- **Live Streamlit application:** https://tamper-evident-log-system.streamlit.app/
- **Demonstration video:** https://drive.google.com/file/d/1-X9Iav4OaSrBKpYOdFBuM46eXWQhwsKz/view?usp=sharing
- **GitHub repository:** https://github.com/sajjadabdullah90/Blockchain-Based-Tamper-Evident-Log-Integrity-System

## 9. Demonstration Checklist

During the demonstration, show:

- The dashboard and current chain status.
- Adding a single audit log and importing a CSV/TXT batch.
- Inspecting blocks in the Blockchain Explorer.
- Running Verify Integrity on an untampered chain.
- Using the Tamper Simulator and showing that verification detects the change.
- Connecting to the configured smart contract and reviewing anchored logs/checkpoints.
- Exporting the available records and verification artifacts.

---
*Prepared from the submitted six-page project report and updated to document the repository's current local Ganache and hosted Sepolia configuration.*
