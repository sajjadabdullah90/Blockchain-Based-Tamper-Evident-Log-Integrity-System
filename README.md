# Blockchain-Based-Tamper-Evident-Log-Integrity-System

A dual-layer audit log integrity platform combining a **local SHA-256 Proof-of-Work hash-chain** (persisted in SQLite) with an **append-only Ethereum smart contract (`LogRegistry.sol`)** running on Ganache.


## Project Links

| Resource | Link |
|---|---|
| **Live Streamlit App** | [Open the live application](https://tamper-evident-log-system.streamlit.app/) |
| **Project Report** | [Read the complete project report](docs/Tamper_Evident_Log_Integrity_System_Report.pdf) |
| **Demonstration Video** | [Watch the project walkthrough](https://drive.google.com/file/d/1-X9Iav4OaSrBKpYOdFBuM46eXWQhwsKz/view?usp=sharing) |
| **GitHub Repository** | [Source code](https://github.com/sajjadabdullah90/Blockchain-Based-Tamper-Evident-Log-Integrity-System) |

> **For evaluation:** Start with the live application, review the project report for architecture and setup details, and watch the demonstration video for the end-to-end walkthrough.


## Architecture Overview

- **Local Hash Chain (`blockchain.py`)**: Every log entry (`source`, `level`, `user`, `message`) is canonically serialized (`sort_keys=True`, fixed separators), linked to the prior block's `hash`, and mined with adjustable Proof-of-Work difficulty (1–5 leading zeros).
- **SQLite Storage (`storage.py`)**: Persists blocks, automatic pre-tamper backup snapshots (`blocks_backup`), verification audit history (`verification_history`), and app configuration (`meta`) in `chain.db`.
- **Ethereum Smart Contract (`contracts/LogRegistry.sol` & `contract_client.py`)**: Owner-only, append-only Solidity `0.8.19` contract (compiled with EVM target `paris`) that permanently stores each block's `dataHash` and `blockHash` in sequential order, plus full-chain fingerprint checkpoints.
- **Streamlit Dashboard (`app.py`, `ui_theme.py`)**: Dark crypto-themed GUI with 7 pages: Dashboard, Add Log (single + CSV/TXT bulk import), Blockchain Explorer, Verify Integrity, Tamper Simulator, Smart Contract, and Export.

## Project Structure

```text
tamper-evident-log-system/
├── .streamlit/
│   └── config.toml
├── contracts/
│   └── LogRegistry.sol
├── app.py
├── blockchain.py
├── contract_client.py
├── deploy.py
├── requirements.txt
├── storage.py
├── test_blockchain.py
├── ui_theme.py
└── README.md
```

## Quick Start

### 1. Create Virtual Environment & Install Dependencies

**Windows (PowerShell):**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**Linux / macOS:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Start Ganache

- **Ganache GUI**: Open Ganache and click **Quickstart Ethereum** (listens on `http://127.0.0.1:7545`).
- **Ganache CLI**:
  ```bash
  npx ganache --port 7545
  ```
  *(Default RPC URL in the app is `http://127.0.0.1:7545`, editable on the **Smart Contract** page.)*

### 3. Deploy the Smart Contract (Optional CLI or via GUI)

You can deploy from the **Smart Contract** page inside the GUI, or via CLI:
```bash
python deploy.py
```

### 4. Run the Streamlit GUI

```bash
streamlit run app.py
```

### 5. Run the Automated Tests

```bash
pytest -v
```
*(Core hash-chain & SQLite tests always run; smart contract tests run automatically when Ganache is reachable on `http://127.0.0.1:7545` and skip cleanly otherwise.)*
