"""
Streamlit GUI for the Blockchain-Based Tamper-Evident Log Integrity System.

Redesigned as an Evidence Room for system logs:
  1. Opening          - Title, plain-language thesis, illustrated printer feeding
                        paper tape into a metal-linked sealed chain.
  2. Seal a Log       - Type or upload a log; watch the slip print, hash appear
                        character by character, wax seal stamp down, and join the chain.
  3. Inspect          - Horizontal scrollable tape of all sealed logs; click any seal
                        to inspect its hash, block number, transaction ID, and timestamp,
                        plus full ledger search and JSON/CSV/report export.
  4. Tamper Test      - Edit a copy of a sealed log and verify: changed characters glow,
                        the wax seal cracks, original vs new hashes appear side by side
                        with differences marked, and real chain links break downstream.
  5. Chain & Contract - Ganache RPC settings, account selector, LogRegistry.sol deploy,
                        fingerprint checkpoints, and LogAnchored events.
"""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import pandas as pd
import streamlit as st

import storage
from blockchain import (
    DEFAULT_DIFFICULTY,
    VALID_LOG_LEVELS,
    Block,
    Blockchain,
    VerificationResult,
    validate_log_data,
)
from contract_client import DEFAULT_RPC_URL, LogRegistryClient
from ui_components import (
    render_evidence_opening,
    render_evidence_tape,
    render_sealing_theater,
    render_tamper_evidence_bench,
)
from ui_theme import (
    ACCENT_GREEN,
    COLOR_CRITICAL,
    COLOR_WARNING,
    get_logo_svg,
    inject_theme,
    level_badge,
    render_banner,
    render_hero,
    render_html,
    render_panel,
    shorten_hex,
    status_badge,
)

st.set_page_config(
    page_title="Tamper-Evident Log Integrity System",
    layout="wide",
    initial_sidebar_state="expanded",
)

DEMO_SAMPLE_LOGS: list[dict[str, str]] = [
    {
        "source": "auth-service",
        "level": "INFO",
        "user": "alice",
        "message": "User authenticated via MFA token",
    },
    {
        "source": "api-gateway",
        "level": "INFO",
        "user": "service-worker",
        "message": "TLS certificate validated for upstream proxy",
    },
    {
        "source": "db-cluster",
        "level": "WARNING",
        "user": "postgres",
        "message": "Connection pool utilization reached 82% threshold",
    },
    {
        "source": "auth-service",
        "level": "WARNING",
        "user": "unknown",
        "message": "3 consecutive failed SSH login attempts from 10.0.4.29",
    },
    {
        "source": "payment-engine",
        "level": "INFO",
        "user": "bob",
        "message": "Settlement batch #4092 finalized cleanly",
    },
    {
        "source": "firewall",
        "level": "ERROR",
        "user": "net-daemon",
        "message": "Dropped malformed packet storm on eth0 port 8443",
    },
    {
        "source": "kernel-audit",
        "level": "CRITICAL",
        "user": "root",
        "message": "Unauthorized sudoers file modification attempt blocked",
    },
    {
        "source": "backup-agent",
        "level": "INFO",
        "user": "cron",
        "message": "Nightly encrypted snapshot uploaded to cold storage",
    },
    {
        "source": "api-gateway",
        "level": "ERROR",
        "user": "carol",
        "message": "Upstream timeout after 5000ms on /v2/audit/export",
    },
    {
        "source": "ids-sensor",
        "level": "CRITICAL",
        "user": "secops",
        "message": "Privilege escalation signature detected and quarantined",
    },
]


def init_session_state() -> None:
    """Populate session state from SQLite `meta` table on first load."""
    storage.init_db()
    if "rpc_url" not in st.session_state:
        st.session_state["rpc_url"] = (
            storage.get_meta("rpc_url", DEFAULT_RPC_URL) or DEFAULT_RPC_URL
        )
    if "difficulty" not in st.session_state:
        raw_diff = storage.get_meta("difficulty", str(DEFAULT_DIFFICULTY))
        try:
            diff_val = max(1, min(5, int(raw_diff or DEFAULT_DIFFICULTY)))
        except ValueError:
            diff_val = DEFAULT_DIFFICULTY
        st.session_state["difficulty"] = diff_val
    if "selected_account" not in st.session_state:
        st.session_state["selected_account"] = (
            storage.get_meta("selected_account", "") or ""
        )
    if "last_verification" not in st.session_state:
        st.session_state["last_verification"] = None
    if "flash_message" not in st.session_state:
        st.session_state["flash_message"] = None
    if "tamper_test_payload" not in st.session_state:
        st.session_state["tamper_test_payload"] = None


def set_flash(level: str, text: str) -> None:
    """Queue a one-time notification banner to survive `st.rerun()`."""
    st.session_state["flash_message"] = (level, text)


def show_flash() -> None:
    """Display and clear any queued flash notification."""
    flash = st.session_state.get("flash_message")
    if not flash:
        return
    st.session_state["flash_message"] = None
    lvl, msg = flash
    if lvl == "success":
        st.success(msg)
    elif lvl == "warning":
        st.warning(msg)
    elif lvl == "error":
        st.error(msg)
    else:
        st.info(msg)


def get_client() -> LogRegistryClient:
    """Build a client from Streamlit Secrets when Sepolia is configured; otherwise use Ganache."""
    try:
        secrets = st.secrets
        rpc = str(secrets.get("SEPOLIA_RPC_URL", "")).strip()
        address = str(secrets.get("CONTRACT_ADDRESS", "")).strip()
        private_key = str(secrets.get("WALLET_PRIVATE_KEY", "")).strip()
        chain_id = int(secrets.get("CHAIN_ID", 0) or 0)
    except Exception:
        rpc, address, private_key, chain_id = "", "", "", 0

    if rpc or address or private_key:
        if not (rpc and address and private_key):
            raise RuntimeError(
                "Sepolia Secrets incomplete. Configure SEPOLIA_RPC_URL, CONTRACT_ADDRESS, "
                "CHAIN_ID and WALLET_PRIVATE_KEY in Streamlit Secrets."
            )
        abi_path = Path(__file__).resolve().parent / "build" / "LogRegistry.json"
        abi_data = json.loads(abi_path.read_text(encoding="utf-8"))
        return LogRegistryClient(
            rpc_url=rpc,
            network_mode="sepolia",
            chain_id=chain_id,
            private_key=private_key,
            contract_address=address,
            contract_abi=abi_data["abi"],
        )
    return LogRegistryClient(rpc_url=st.session_state["rpc_url"])


def get_active_account(client: LogRegistryClient) -> Optional[str]:
    """Return the chosen Ganache account if valid, else the first available."""
    accounts = client.get_accounts()
    if not accounts:
        return None
    chosen = st.session_state.get("selected_account", "")
    if chosen in accounts:
        return chosen
    st.session_state["selected_account"] = accounts[0]
    storage.set_meta("selected_account", accounts[0])
    return accounts[0]


def try_anchor_single_block(
    block: Block, client: LogRegistryClient, account: Optional[str]
) -> tuple[bool, Optional[dict[str, Any]], str]:
    """Attempt to anchor `block` on-chain if Ganache & contract are ready and aligned."""
    ready, msg = client.is_contract_ready()
    if not ready:
        return False, None, msg
    try:
        on_chain_total = client.get_total_logs()
        if on_chain_total != block.index:
            return (
                False,
                None,
                (
                    f"Sequential order guard: contract has {on_chain_total} record(s), "
                    f"expected {block.index}. Retry anchoring pending blocks in order."
                ),
            )
        receipt = client.anchor_block(
            index=block.index,
            data_hash_hex=block.data_hash(),
            block_hash_hex=block.hash,
            from_account=account,
        )
        storage.update_block_anchor(
            index=block.index,
            anchored=True,
            tx_hash=receipt["tx_hash"],
            eth_block_number=receipt["eth_block_number"],
            gas_used=receipt["gas_used"],
        )
        return True, receipt, "Anchored on-chain"
    except Exception as exc:
        return False, None, str(exc)


def ensure_genesis_block(client: LogRegistryClient) -> None:
    """Create and persist the genesis block on first run, anchoring if possible."""
    blocks, _, warnings = storage.load_blocks()
    if blocks or warnings:
        return
    if storage.get_meta("initialized") == "1" or storage.has_backup():
        return

    difficulty = int(st.session_state["difficulty"])
    bc = Blockchain(difficulty=difficulty, auto_create_genesis=True)
    genesis = bc.chain[0]
    storage.save_block(genesis, anchored=False)

    if client.network_mode != "sepolia":
        account = get_active_account(client)
        try_anchor_single_block(genesis, client, account)
    storage.create_backup()
    storage.set_meta("initialized", "1")


def retry_pending_anchors(client: LogRegistryClient) -> tuple[int, str]:
    """Attempt to anchor all unanchored local blocks sequentially."""
    ready, msg = client.is_contract_ready()
    if not ready:
        return 0, f"Cannot anchor pending blocks: {msg}"

    unanchored = storage.get_unanchored_blocks()
    if not unanchored:
        return 0, "All local blocks are already anchored."

    account = get_active_account(client)
    anchored_count = 0

    try:
        on_chain_total = client.get_total_logs()
    except Exception as exc:
        return 0, f"Failed to read on-chain log count: {exc}"

    for blk in unanchored:
        if blk.index < on_chain_total:
            try:
                on_chain_rec = client.get_log(blk.index)
            except Exception as exc:
                return anchored_count, f"Error reading on-chain log #{blk.index}: {exc}"
            if on_chain_rec["block_hash"] == blk.hash.lower():
                storage.update_block_anchor(blk.index, True, None, None, None)
                anchored_count += 1
                continue
            return (
                anchored_count,
                (
                    f"Stopped at block #{blk.index}: local hash mismatches existing "
                    "on-chain record. Run verification to inspect."
                ),
            )
        if blk.index > on_chain_total:
            return (
                anchored_count,
                (
                    f"Sequential gap at block #{blk.index}: contract expects index "
                    f"{on_chain_total} next."
                ),
            )

        try:
            receipt = client.anchor_block(
                index=blk.index,
                data_hash_hex=blk.data_hash(),
                block_hash_hex=blk.hash,
                from_account=account,
            )
            storage.update_block_anchor(
                index=blk.index,
                anchored=True,
                tx_hash=receipt["tx_hash"],
                eth_block_number=receipt["eth_block_number"],
                gas_used=receipt["gas_used"],
            )
            on_chain_total += 1
            anchored_count += 1
        except Exception as exc:
            return anchored_count, f"Failed anchoring block #{blk.index}: {exc}"

    if anchored_count > 0:
        storage.create_backup()
    return anchored_count, f"Successfully anchored {anchored_count} pending block(s)."


def evaluate_chain_readonly(
    target_blocks: list[Block], client: LogRegistryClient
) -> tuple[VerificationResult, Optional[dict[int, str]], Optional[int], bool]:
    """Run read-only verification against local blocks and Ganache if reachable."""
    difficulty = int(st.session_state["difficulty"])
    bc = Blockchain(
        blocks=target_blocks, difficulty=difficulty, auto_create_genesis=False
    )

    on_chain_hashes: Optional[dict[int, str]] = None
    on_chain_total: Optional[int] = None
    contract_reachable = False

    ready, _ = client.is_contract_ready()
    if ready:
        try:
            on_chain_hashes, on_chain_total = client.get_all_on_chain_hashes()
            contract_reachable = True
        except Exception:
            contract_reachable = False

    result = bc.verify_chain(
        on_chain_hashes=on_chain_hashes,
        on_chain_total=on_chain_total,
        contract_reachable=contract_reachable,
    )
    return result, on_chain_hashes, on_chain_total, contract_reachable


def run_verification(client: LogRegistryClient) -> VerificationResult:
    """Verify the full local chain, compare on-chain, and record to `verification_history`."""
    cur_blocks, _, _ = storage.load_blocks()
    result, _, _, _ = evaluate_chain_readonly(cur_blocks, client)
    storage.save_verification_result(result)
    st.session_state["last_verification"] = result
    return result


def render_pending_anchor_alert(
    meta_rows: list[dict[str, Any]], client: LogRegistryClient, key_suffix: str
) -> None:
    """Display a warning and retry button whenever local blocks await anchoring."""
    pending = [m for m in meta_rows if not m.get("anchored", False)]
    if not pending:
        return
    render_banner(
        f"Pending On-Chain Confirmation ({len(pending)} slip(s))",
        (
            "One or more slips were sealed locally while Ganache or LogRegistry was unreachable. "
            "Start Ganache and deploy the contract if needed, then retry anchoring."
        ),
        variant="warning",
    )
    if st.button(
        "Retry anchoring pending slips", key=f"retry_anchor_{key_suffix}"
    ):
        with st.spinner("Anchoring pending slips to LogRegistry..."):
            count, msg = retry_pending_anchors(client)
        if count > 0:
            set_flash("success", msg)
            st.rerun()
        else:
            st.warning(msg)


def format_timestamp_short(ts: str) -> str:
    """Format ISO timestamps cleanly for tables."""
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M:%S UTC")
    except Exception:
        return ts


# ---------------------------------------------------------------------------
# Sidebar & Global Initialization
# ---------------------------------------------------------------------------

inject_theme()
init_session_state()
client = get_client()
ensure_genesis_block(client)

blocks, meta_rows, db_warnings = storage.load_blocks()
ganache_connected = client.is_connected()
contract_ready, contract_status_msg = client.is_contract_ready()
network_label = "Sepolia" if client.network_mode == "sepolia" else "Ganache"

with st.sidebar:
    render_html(
        f"""
        <div style="display:flex;align-items:center;gap:0.75rem;padding:0.4rem 0 0.8rem 0;">
            {get_logo_svg(38)}
            <div>
                <div style="font-family:'Zilla Slab',Georgia,serif;font-weight:700;font-size:1.1rem;color:#FFFFFF;">Evidence Room</div>
                <div style="font-size:0.75rem;color:#9AA1AE;">Tamper-Evident Log Tape</div>
            </div>
        </div>
        """
    )

    page = st.radio(
        "Navigation",
        [
            "Opening",
            "Seal a Log",
            "Inspect",
            "Tamper Test",
            "Chain & Contract",
        ],
        label_visibility="collapsed",
    )

    st.markdown("---")
    st.caption("Network & Seal Settings")
    if ganache_connected and contract_ready:
        render_html(status_badge(f"{network_label} + Contract Ready", "connected"))
    elif ganache_connected:
        render_html(status_badge(f"{network_label} Up (Contract Not Ready)", "warning"))
    else:
        render_html(status_badge(f"Offline Mode ({network_label} Unavailable)", "offline"))

    st.write("")
    new_diff = st.slider(
        "PoW Difficulty (leading zeros)",
        min_value=1,
        max_value=5,
        value=int(st.session_state["difficulty"]),
        help="Applies to newly mined slips and Proof-of-Work verification.",
    )
    if new_diff != st.session_state["difficulty"]:
        st.session_state["difficulty"] = new_diff
        storage.set_meta("difficulty", str(new_diff))

    pending_count = sum(1 for m in meta_rows if not m.get("anchored", False))
    if pending_count > 0:
        st.warning(f"{pending_count} slip(s) pending anchor")
        if st.button("Retry anchoring pending slips", key="sidebar_retry_anchor"):
            with st.spinner("Anchoring pending slips..."):
                cnt, msg = retry_pending_anchors(client)
            if cnt > 0:
                set_flash("success", msg)
                st.rerun()
            else:
                st.warning(msg)

show_flash()

if db_warnings:
    for warn in db_warnings:
        st.warning(warn)


# ---------------------------------------------------------------------------
# Screen 1: Opening
# ---------------------------------------------------------------------------
if page == "Opening":
    live_check, _, on_chain_total_val, _ = evaluate_chain_readonly(blocks, client)
    render_evidence_opening(
        blocks=blocks,
        meta_rows=meta_rows,
        verification=live_check,
        ganache_connected=ganache_connected,
        contract_ready=contract_ready,
        on_chain_total=on_chain_total_val,
    )

    render_pending_anchor_alert(meta_rows, client, "opening")

    bc_current = Blockchain(
        blocks=blocks,
        difficulty=int(st.session_state["difficulty"]),
        auto_create_genesis=False,
    )
    fingerprint = bc_current.compute_fingerprint()
    history_rows = storage.load_verification_history(limit=5)
    last_audit_txt = (
        format_timestamp_short(str(history_rows[0]["verified_at"]))
        + f" ({history_rows[0]['status']})"
        if history_rows
        else f"Live read-only audit: {live_check.status}"
    )

    col_left, col_right = st.columns([1.05, 1.35])
    with col_left:
        st.subheader("Chain Ledger Summary")
        render_panel("Chain Fingerprint (SHA-256)", fingerprint, ACCENT_GREEN)
        render_panel("Latest Audit Record", last_audit_txt, "#FFFFFF")

        level_counts = {lvl: 0 for lvl in VALID_LOG_LEVELS}
        for blk in blocks:
            lvl = blk.log_data.get("level", "INFO").upper()
            level_counts[lvl] = level_counts.get(lvl, 0) + 1
        chart_df = pd.DataFrame(
            {"Level": list(level_counts.keys()), "Slips": list(level_counts.values())}
        ).set_index("Level")
        st.bar_chart(chart_df, color="#01C38D")

    with col_right:
        st.subheader("Recent Evidence Slips")
        if blocks:
            recent_rows = []
            for blk, meta in reversed(list(zip(blocks, meta_rows))[-6:]):
                recent_rows.append(
                    {
                        "Slip": blk.index,
                        "Time": format_timestamp_short(blk.timestamp),
                        "Level": blk.log_data.get("level", ""),
                        "Source": blk.log_data.get("source", ""),
                        "Message": blk.log_data.get("message", ""),
                        "Seal": "Anchored" if meta.get("anchored") else "Pending",
                    }
                )
            st.dataframe(pd.DataFrame(recent_rows), use_container_width=True, hide_index=True)
        else:
            st.info("No slips recorded in local storage.")


# ---------------------------------------------------------------------------
# Screen 2: Seal a Log
# ---------------------------------------------------------------------------
elif page == "Seal a Log":
    render_hero(
        "Seal a Log",
        "Print a log onto a paper slip, compute its SHA-256 hash, stamp a wax seal, and link it onto the chain",
        right_html=status_badge(
            f"PoW Difficulty: {st.session_state['difficulty']}", "intact"
        ),
    )
    render_pending_anchor_alert(meta_rows, client, "seal_log")

    st.subheader("Enter New Log Slip")
    with st.form("seal_log_form", clear_on_submit=True):
        col1, col2, col3 = st.columns(3)
        with col1:
            source = st.text_input("Source", placeholder="e.g., auth-service")
        with col2:
            level = st.selectbox("Level", list(VALID_LOG_LEVELS))
        with col3:
            user = st.text_input("User", placeholder="e.g., alice")

        message = st.text_area(
            "Log Message",
            placeholder="Describe the security or system event...",
            height=96,
        )
        submitted = st.form_submit_button("Print, Seal & Anchor Log")

    if submitted:
        try:
            cleaned = validate_log_data(
                {"source": source, "level": level, "user": user, "message": message}
            )
            difficulty = int(st.session_state["difficulty"])
            current_blocks, _, _ = storage.load_blocks()
            bc = Blockchain(
                blocks=current_blocks,
                difficulty=difficulty,
                auto_create_genesis=False,
            )

            with st.spinner("Mining Proof of Work and anchoring on Ethereum..."):
                new_block = bc.add_block(cleaned)
                storage.save_block(new_block, anchored=False)
                account = get_active_account(client)
                anchored_ok, receipt, anchor_msg = try_anchor_single_block(
                    new_block, client, account
                )
                storage.create_backup()

            if anchored_ok and receipt:
                st.success(
                    f"Slip #{new_block.index} sealed and joined to the on-chain ledger."
                )
            else:
                st.warning(
                    f"Slip #{new_block.index} sealed locally (pending confirmation): {anchor_msg}"
                )

            render_sealing_theater(
                block=new_block,
                difficulty=difficulty,
                anchored_ok=anchored_ok,
                receipt=receipt,
                anchor_msg=anchor_msg,
            )

            updated_blocks, updated_meta, _ = storage.load_blocks()
            updated_ver, _, _, _ = evaluate_chain_readonly(updated_blocks, client)
            render_evidence_tape(updated_blocks, updated_meta, updated_ver)
        except ValueError as exc:
            st.error(f"Validation error: {exc}")
        except Exception as exc:
            st.error(f"Unexpected error while sealing log: {exc}")

    st.markdown("---")
    st.subheader("Bulk Import (.csv or .txt)")
    st.caption(
        "CSV requires columns: `source`, `level`, `user`, `message`. "
        "TXT supports either `LEVEL|source|user|message` per line or plain text lines."
    )
    uploaded = st.file_uploader(
        "Upload log file", type=["csv", "txt"], key="bulk_upload"
    )
    if uploaded is not None:
        try:
            raw_text = uploaded.getvalue().decode("utf-8")
        except UnicodeDecodeError:
            st.error("Could not decode uploaded file as UTF-8 text.")
            raw_text = ""

        if raw_text:
            parsed_entries: list[dict[str, str]] = []
            parse_errors: list[str] = []

            if uploaded.name.lower().endswith(".csv"):
                reader = csv.DictReader(io.StringIO(raw_text))
                if not reader.fieldnames:
                    parse_errors.append("CSV file appears empty or missing headers.")
                else:
                    norm_map = {h.strip().lower(): h for h in reader.fieldnames}
                    required = {"source", "level", "user", "message"}
                    missing_cols = required - set(norm_map.keys())
                    if missing_cols:
                        parse_errors.append(
                            f"CSV missing required column(s): {', '.join(sorted(missing_cols))}"
                        )
                    else:
                        for row_num, row in enumerate(reader, start=2):
                            candidate = {
                                "source": row.get(norm_map["source"], ""),
                                "level": row.get(norm_map["level"], ""),
                                "user": row.get(norm_map["user"], ""),
                                "message": row.get(norm_map["message"], ""),
                            }
                            try:
                                parsed_entries.append(validate_log_data(candidate))
                            except ValueError as exc:
                                parse_errors.append(f"Row {row_num}: {exc}")
            else:
                for line_num, raw_line in enumerate(raw_text.splitlines(), start=1):
                    line = raw_line.strip()
                    if not line:
                        continue
                    parts = [p.strip() for p in line.split("|", 3)]
                    if len(parts) == 4 and parts[0].upper() in VALID_LOG_LEVELS:
                        candidate = {
                            "level": parts[0],
                            "source": parts[1],
                            "user": parts[2],
                            "message": parts[3],
                        }
                    else:
                        candidate = {
                            "source": "bulk_import",
                            "level": "INFO",
                            "user": "importer",
                            "message": line,
                        }
                    try:
                        parsed_entries.append(validate_log_data(candidate))
                    except ValueError as exc:
                        parse_errors.append(f"Line {line_num}: {exc}")

            if parse_errors:
                st.error("File validation issues found:")
                for err in parse_errors[:10]:
                    st.write(f"- {err}")
            elif not parsed_entries:
                st.warning("No log entries found in uploaded file.")
            else:
                st.info(f"Ready to seal and import {len(parsed_entries)} log entries.")
                if st.button("Seal & Import All Entries", key="run_bulk_import"):
                    difficulty = int(st.session_state["difficulty"])
                    current_blocks, _, _ = storage.load_blocks()
                    bc = Blockchain(
                        blocks=current_blocks,
                        difficulty=difficulty,
                        auto_create_genesis=False,
                    )
                    account = get_active_account(client)
                    progress = st.progress(0)
                    anchored_total = 0

                    for idx, entry in enumerate(parsed_entries, start=1):
                        blk = bc.add_block(entry)
                        storage.save_block(blk, anchored=False)
                        ok, _, _ = try_anchor_single_block(blk, client, account)
                        if ok:
                            anchored_total += 1
                        progress.progress(idx / len(parsed_entries))

                    storage.create_backup()
                    st.success(
                        f"Sealed {len(parsed_entries)} slips ({anchored_total} anchored on-chain, "
                        f"{len(parsed_entries) - anchored_total} pending)."
                    )


# ---------------------------------------------------------------------------
# Screen 3: Inspect
# ---------------------------------------------------------------------------
elif page == "Inspect":
    live_check, _, _, _ = evaluate_chain_readonly(blocks, client)
    render_hero(
        "Inspect Evidence Tape",
        "Scroll the sealed paper tape horizontally and click any wax seal to examine its cryptographic proof",
        right_html=status_badge(
            f"{len(blocks)} Sealed Slips ({live_check.status})",
            "intact" if live_check.status == "INTACT" else "tampered",
        ),
    )

    render_evidence_tape(blocks, meta_rows, live_check)

    st.markdown("---")
    st.subheader("Searchable Ledger & Export")
    f1, f2, f3 = st.columns([2, 1.2, 1.2])
    with f1:
        search_query = st.text_input(
            "Search logs, hashes, users, or tx IDs",
            placeholder="Type keyword or hex prefix...",
        ).strip().lower()
    with f2:
        selected_levels = st.multiselect(
            "Filter by Level",
            options=list(VALID_LOG_LEVELS),
            default=list(VALID_LOG_LEVELS),
        )
    with f3:
        all_sources = sorted(
            {b.log_data.get("source", "") for b in blocks if b.log_data.get("source")}
        )
        selected_sources = st.multiselect(
            "Filter by Source",
            options=all_sources,
            default=all_sources,
        )

    filtered: list[tuple[Block, dict[str, Any]]] = []
    for blk, meta in zip(blocks, meta_rows):
        lvl = blk.log_data.get("level", "").upper()
        src = blk.log_data.get("source", "")
        if selected_levels and lvl not in selected_levels:
            continue
        if selected_sources and src not in selected_sources:
            continue
        if search_query:
            haystack = " ".join(
                [
                    str(blk.index),
                    blk.log_data.get("source", ""),
                    blk.log_data.get("level", ""),
                    blk.log_data.get("user", ""),
                    blk.log_data.get("message", ""),
                    blk.hash,
                    blk.previous_hash,
                    str(meta.get("tx_hash") or ""),
                ]
            ).lower()
            if search_query not in haystack:
                continue
        filtered.append((blk, meta))

    if not filtered:
        st.info("No slips match your current filter criteria.")
    else:
        table_data = []
        for blk, meta in filtered:
            table_data.append(
                {
                    "Index": blk.index,
                    "Time (UTC)": format_timestamp_short(blk.timestamp),
                    "Level": blk.log_data.get("level", ""),
                    "Source": blk.log_data.get("source", ""),
                    "User": blk.log_data.get("user", ""),
                    "Message": blk.log_data.get("message", ""),
                    "Block Hash": shorten_hex(blk.hash),
                    "Previous Hash": shorten_hex(blk.previous_hash),
                    "Anchored": "Yes" if meta.get("anchored") else "No",
                    "Tx ID": shorten_hex(meta.get("tx_hash")),
                }
            )
        st.dataframe(pd.DataFrame(table_data), use_container_width=True, hide_index=True)

        with st.expander("Individual Slip Records", expanded=False):
            for blk, meta in filtered:
                anchor_txt = "Anchored" if meta.get("anchored") else "Pending"
                st.markdown(f"**Slip #{blk.index} — {blk.log_data.get('source', '')}**")
                render_html(
                    level_badge(blk.log_data.get("level", "INFO"))
                    + " "
                    + status_badge(
                        anchor_txt, "intact" if meta.get("anchored") else "pending"
                    )
                )
                st.code(
                    f"Timestamp     : {blk.timestamp}\n"
                    f"User / Nonce  : {blk.log_data.get('user', '')} / {blk.nonce}\n"
                    f"Message       : {blk.log_data.get('message', '')}\n"
                    f"Block Hash    : {blk.hash}\n"
                    f"Previous Hash : {blk.previous_hash}\n"
                    f"Tx ID         : {meta.get('tx_hash') or 'Pending'} (Eth #{meta.get('eth_block_number') or 'N/A'})",
                    language="text",
                )

    st.subheader("Export Evidence Package")
    bc_export = Blockchain(
        blocks=blocks,
        difficulty=int(st.session_state["difficulty"]),
        auto_create_genesis=False,
    )
    fingerprint = bc_export.compute_fingerprint()
    saved_info = client.get_saved_contract_info()
    contract_addr = saved_info["address"] if saved_info else "Not Deployed"

    export_records = []
    for blk, meta in zip(blocks, meta_rows):
        row = blk.to_dict()
        row["anchored"] = bool(meta.get("anchored"))
        row["tx_hash"] = meta.get("tx_hash")
        row["eth_block_number"] = meta.get("eth_block_number")
        row["gas_used"] = meta.get("gas_used")
        export_records.append(row)
    json_bytes = json.dumps(export_records, indent=2).encode("utf-8")

    flat_rows = [
        {
            "index": blk.index,
            "timestamp": blk.timestamp,
            "level": blk.log_data.get("level", ""),
            "source": blk.log_data.get("source", ""),
            "user": blk.log_data.get("user", ""),
            "message": blk.log_data.get("message", ""),
            "previous_hash": blk.previous_hash,
            "nonce": blk.nonce,
            "hash": blk.hash,
            "anchored": bool(meta.get("anchored")),
            "tx_hash": meta.get("tx_hash") or "",
            "eth_block_number": meta.get("eth_block_number") or "",
            "gas_used": meta.get("gas_used") or "",
        }
        for blk, meta in zip(blocks, meta_rows)
    ]
    csv_bytes = pd.DataFrame(flat_rows).to_csv(index=False).encode("utf-8")

    report_lines = [
        "======================================================================",
        "  BLOCKCHAIN-BASED TAMPER-EVIDENT LOG INTEGRITY VERIFICATION REPORT",
        "======================================================================",
        f"Generated At        : {live_check.verified_at}",
        f"Verification Status : {live_check.status}",
        f"First Broken Block  : {live_check.first_broken_block if live_check.first_broken_block is not None else 'None'}",
        f"Total Local Blocks  : {live_check.total_local_blocks}",
        f"Valid Blocks        : {live_check.valid_blocks}",
        f"Invalid Local Blocks: {live_check.invalid_blocks}",
        f"Missing Locally     : {live_check.missing_blocks}",
        f"On-Chain Checked    : {live_check.on_chain_checked}",
        f"On-Chain Total      : {live_check.on_chain_total if live_check.on_chain_total is not None else 'N/A'}",
        f"On-Chain Notice     : {live_check.on_chain_notice}",
        f"Contract Address    : {contract_addr}",
        f"Chain Fingerprint   : {fingerprint}",
        "",
        "ISSUES FOUND:",
    ]
    if live_check.issues:
        for i, iss in enumerate(live_check.issues, start=1):
            report_lines.extend(
                [
                    f"  {i}. Block #{iss.block_index} - {iss.check_failed}",
                    f"     Reason  : {iss.reason}",
                    f"     Expected: {iss.expected}",
                    f"     Found   : {iss.found}",
                ]
            )
    else:
        report_lines.append("  None - all integrity checks passed.")
    report_lines.append("======================================================================")
    report_txt_bytes = "\n".join(report_lines).encode("utf-8")

    ex1, ex2, ex3 = st.columns(3)
    with ex1:
        st.download_button(
            "Download Chain (JSON)",
            data=json_bytes,
            file_name="chain_export.json",
            mime="application/json",
            use_container_width=True,
        )
    with ex2:
        st.download_button(
            "Download Chain (CSV)",
            data=csv_bytes,
            file_name="chain_export.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with ex3:
        st.download_button(
            "Download Verification Report (.txt)",
            data=report_txt_bytes,
            file_name="verification_report.txt",
            mime="text/plain",
            use_container_width=True,
        )


# ---------------------------------------------------------------------------
# Screen 4: Tamper Test
# ---------------------------------------------------------------------------
elif page == "Tamper Test":
    render_hero(
        "Tamper Test & Verification",
        "Edit a copy of a sealed log and watch verification expose changed characters, crack the seal, and mark hash differences",
        right_html=status_badge(
            "On-Chain Anchor Ready" if contract_ready else "Local Verification Mode",
            "connected" if contract_ready else "warning",
        ),
    )

    if not blocks:
        st.warning("Local chain is empty. Use Reset Demo Data or Restore from Backup below.")
    else:
        st.subheader("1. Edit a Copy of a Sealed Log")
        block_indices = [b.index for b in blocks]
        tc1, tc2 = st.columns([1, 2])
        with tc1:
            copy_idx = st.selectbox(
                "Select Sealed Slip",
                options=block_indices,
                index=min(len(block_indices) - 1, 1) if len(block_indices) > 1 else 0,
                key="tamper_copy_idx",
            )
            attack_mode = st.radio(
                "Tamper Scenario (runs on an isolated copy)",
                [
                    "Edit message only (no re-hashing)",
                    "Edit message + re-mine later blocks (tests on-chain anchor)",
                ],
                key="tamper_copy_mode",
            )
        target_pos = next((i for i, b in enumerate(blocks) if b.index == copy_idx), 0)
        target_blk = blocks[target_pos]
        orig_msg = target_blk.log_data.get("message", "")

        with tc2:
            edited_msg = st.text_area(
                f"Edited Copy of Slip #{copy_idx} Message (Original: \"{orig_msg}\")",
                value=orig_msg + " [edited]",
                height=108,
                key=f"tamper_copy_msg_{copy_idx}",
            )

        if st.button("Verify Edited Copy", key="btn_verify_copy", use_container_width=True):
            difficulty = int(st.session_state["difficulty"])
            copy_blocks = [Block.from_dict(b.to_dict()) for b in blocks]
            on_chain_ref_hashes: Optional[dict[int, str]] = None
            on_chain_ref_total: Optional[int] = None
            ref_contract_ok = False

            if contract_ready:
                try:
                    on_chain_ref_hashes, on_chain_ref_total = client.get_all_on_chain_hashes()
                    ref_contract_ok = True
                except Exception:
                    ref_contract_ok = False

            # If Ganache is offline and user tests re-mining, snapshot original copy hashes as reference
            if "re-mine" in attack_mode and not ref_contract_ok:
                on_chain_ref_hashes = {b.index: b.hash for b in blocks}
                on_chain_ref_total = len(blocks)
                ref_contract_ok = True

            copy_blocks[target_pos].log_data["message"] = edited_msg
            if "re-mine" in attack_mode:
                for pos_i in range(target_pos, len(copy_blocks)):
                    if pos_i > 0:
                        copy_blocks[pos_i].previous_hash = copy_blocks[pos_i - 1].hash
                    copy_blocks[pos_i].mine(difficulty)
                new_hash_val = copy_blocks[target_pos].hash
            else:
                new_hash_val = copy_blocks[target_pos].compute_hash()

            copy_bc = Blockchain(
                blocks=copy_blocks, difficulty=difficulty, auto_create_genesis=False
            )
            copy_ver = copy_bc.verify_chain(
                on_chain_hashes=on_chain_ref_hashes,
                on_chain_total=on_chain_ref_total,
                contract_reachable=ref_contract_ok,
            )
            st.session_state["tamper_test_payload"] = {
                "target_pos": target_pos,
                "target_index": copy_idx,
                "original_message": orig_msg,
                "edited_message": edited_msg,
                "original_hash": target_blk.hash,
                "new_hash": new_hash_val,
                "chain_blocks": copy_blocks,
                "verification": copy_ver,
                "attack_mode": attack_mode,
            }

        tp = st.session_state.get("tamper_test_payload")
        if tp is not None:
            ver_res: VerificationResult = tp["verification"]
            render_tamper_evidence_bench(
                target_pos=tp["target_pos"],
                target_index=tp["target_index"],
                original_message=tp["original_message"],
                edited_message=tp["edited_message"],
                original_hash=tp["original_hash"],
                new_hash=tp["new_hash"],
                chain_blocks=tp["chain_blocks"],
                verification=ver_res,
                attack_mode=tp["attack_mode"],
            )
            if ver_res.issues:
                issues_df = pd.DataFrame(
                    [
                        {
                            "Block Index": iss.block_index,
                            "Failed Check": iss.check_failed,
                            "Reason": iss.reason,
                            "Expected": iss.expected,
                            "Found": iss.found,
                        }
                        for iss in ver_res.issues
                    ]
                )
                st.dataframe(issues_df, use_container_width=True, hide_index=True)

    st.markdown("---")
    st.subheader("2. Live Database Verification & Direct SQLite Attack Sandbox")
    v_col, r_col, d_col = st.columns(3)
    with v_col:
        if st.button("Verify Live chain.db Now", key="verify_live_db_btn", use_container_width=True):
            with st.spinner("Running full verification on chain.db..."):
                live_res = run_verification(client)
            if live_res.status == "INTACT":
                set_flash("success", f"Live chain.db INTACT ({live_res.valid_blocks} slips verified).")
            else:
                set_flash("error", f"Live chain.db TAMPERED at block #{live_res.first_broken_block}.")
            st.rerun()

    with r_col:
        backup_available = storage.has_backup()
        if st.button(
            "Restore Live DB from Backup",
            disabled=not backup_available,
            key="btn_restore_backup",
            use_container_width=True,
        ):
            restored = storage.restore_from_backup()
            st.session_state["last_verification"] = None
            st.session_state["tamper_test_payload"] = None
            set_flash("success", f"Restored {restored} slip(s) from backup snapshot.")
            st.rerun()

    with d_col:
        if st.button("Reset Demo Data (10 Sample Logs)", key="btn_reset_demo", use_container_width=True, disabled=client.network_mode == "sepolia"):
            with st.spinner("Resetting database, redeploying contract (if connected), and sealing 10 sample slips..."):
                storage.clear_all_blocks()
                storage.clear_verification_history()
                st.session_state["last_verification"] = None
                st.session_state["tamper_test_payload"] = None

                contract_deployed = False
                account = get_active_account(client)
                if client.is_connected():
                    try:
                        client.deploy_contract(from_account=account)
                        contract_deployed = True
                    except Exception as exc:
                        st.warning(f"Could not redeploy contract (continuing offline): {exc}")

                difficulty = int(st.session_state["difficulty"])
                bc = Blockchain(difficulty=difficulty, auto_create_genesis=True)
                storage.save_block(bc.chain[0], anchored=False)
                if contract_deployed:
                    try_anchor_single_block(bc.chain[0], client, account)

                for sample in DEMO_SAMPLE_LOGS:
                    blk = bc.add_block(sample)
                    storage.save_block(blk, anchored=False)
                    if contract_deployed:
                        try_anchor_single_block(blk, client, account)

                storage.create_backup()
                storage.set_meta("initialized", "1")
            set_flash(
                "success",
                "Demo reset complete: Genesis + 10 sample slips sealed"
                + (" and anchored on LogRegistry!" if contract_deployed else " (offline mode)."),
            )
            st.rerun()

    with st.expander("Direct SQLite Tamper Actions (Mutates chain.db)", expanded=False):
        if blocks:
            db_indices = [b.index for b in blocks]
            s1, s2, s3 = st.columns(3)
            with s1:
                db_edit_idx = st.selectbox("Edit SQLite Block #", db_indices, key="db_edit_idx")
                db_edit_msg = st.text_input("Forged DB Message", value="[TAMPERED IN DB]", key="db_edit_msg")
                if st.button("Mutate SQLite Row", key="btn_db_edit"):
                    storage.tamper_edit_message(db_edit_idx, db_edit_msg)
                    set_flash("warning", f"Directly edited block #{db_edit_idx} in chain.db.")
                    st.rerun()
            with s2:
                db_del_idx = st.selectbox("Delete SQLite Block #", db_indices, key="db_del_idx")
                if st.button("Delete SQLite Row", key="btn_db_del"):
                    storage.tamper_delete_block(db_del_idx)
                    set_flash("warning", f"Directly deleted block #{db_del_idx} from chain.db.")
                    st.rerun()
            with s3:
                db_tail = st.number_input("Delete Trailing Slips", min_value=1, max_value=max(1, len(blocks)), value=1, key="db_tail_cnt")
                if st.button("Delete Trailing SQLite Rows", key="btn_db_tail"):
                    deleted = storage.tamper_delete_tail(int(db_tail))
                    set_flash("warning", f"Deleted last {deleted} slip(s) from chain.db.")
                    st.rerun()

    hist = storage.load_verification_history(limit=15)
    if hist:
        st.subheader("Live Audit History")
        hist_df = pd.DataFrame(
            [
                {
                    "Verified At": format_timestamp_short(h["verified_at"]),
                    "Status": h["status"],
                    "First Broken Block": (
                        f"#{h['first_broken_block']}"
                        if h["first_broken_block"] is not None
                        else "None"
                    ),
                    "Failed Checks": h["failed_checks"],
                    "On-Chain Checked": "Yes" if h["on_chain_checked"] else "No",
                }
                for h in hist
            ]
        )
        st.dataframe(hist_df, use_container_width=True, hide_index=True)


# ---------------------------------------------------------------------------
# Screen 5: Chain & Contract
# ---------------------------------------------------------------------------
elif page == "Chain & Contract":
    render_hero(
        "Ethereum Smart Contract (LogRegistry.sol)",
        ("Manage Sepolia wallet signing, contract state, checkpoints, and events" if client.network_mode == "sepolia" else "Manage Ganache RPC connection, unlocked accounts, contract deployment, checkpoints, and events"),
        right_html=status_badge(
            "Contract Connected" if contract_ready else "Contract Unavailable",
            "connected" if contract_ready else "offline",
        ),
    )

    if client.network_mode == "sepolia":
        st.subheader("Sepolia Network Configuration")
        st.caption("RPC endpoint and signing key are securely loaded from Streamlit Secrets; they are not displayed here.")
        st.write(f"**Network:** Ethereum Sepolia  |  **Chain ID:** 11155111")
        accounts = client.get_accounts()
        if accounts:
            st.write(f"**Signing wallet:** `{accounts[0]}`")
        st.write(f"**Contract:** `{client.contract_address}`")
        if not ganache_connected:
            st.error("Sepolia RPC unavailable or wrong chain. Check Streamlit Secrets and Alchemy endpoint.")
    else:
        st.subheader("Ganache Connection Settings")
        cfg1, cfg2 = st.columns([2.5, 1])
        with cfg1:
            rpc_input = st.text_input(
                "Ganache RPC URL",
                value=st.session_state["rpc_url"],
                placeholder="http://127.0.0.1:7545",
            )
        with cfg2:
            st.write("")
            st.write("")
            if st.button("Save & Reconnect", key="btn_save_rpc"):
                cleaned_rpc = rpc_input.strip() or DEFAULT_RPC_URL
                st.session_state["rpc_url"] = cleaned_rpc
                storage.set_meta("rpc_url", cleaned_rpc)
                st.rerun()
        accounts = client.get_accounts()
        if accounts:
            current_acct = get_active_account(client) or accounts[0]
            acct_idx = accounts.index(current_acct) if current_acct in accounts else 0
            chosen_acct = st.selectbox(
                "Active Ganache Account (unlocked, used for .transact())",
                options=accounts,
                index=acct_idx,
            )
            if chosen_acct != st.session_state.get("selected_account"):
                st.session_state["selected_account"] = chosen_acct
                storage.set_meta("selected_account", chosen_acct)
        else:
            st.warning(
                f"Ganache is not reachable at `{st.session_state['rpc_url']}`. "
                "Start Ganache to deploy contracts or anchor slips."
            )

    st.markdown("---")
    st.subheader("Contract Deployment & State")
    saved_info = client.get_saved_contract_info()

    if contract_ready:
        try:
            _, c_addr = client.get_contract()
            owner_addr = client.get_owner()
            total_on_chain = client.get_total_logs()
            total_checkpoints = client.get_total_checkpoints()
        except Exception:
            c_addr, owner_addr, total_on_chain, total_checkpoints = "Error", "Error", 0, 0
        render_panel("Deployed LogRegistry Address", c_addr, ACCENT_GREEN)
        c_left, c_mid, c_right = st.columns(3)
        with c_left:
            render_panel("Owner Address", owner_addr)
        with c_mid:
            render_panel("On-Chain Records", str(total_on_chain), ACCENT_GREEN)
        with c_right:
            render_panel("Checkpoints", str(total_checkpoints), ACCENT_GREEN)
    else:
        render_panel(
            "Contract Status",
            (saved_info["address"] + " — " if saved_info else "") + contract_status_msg,
            COLOR_WARNING,
        )

    if client.network_mode == "sepolia":
        st.info("Sepolia LogRegistry is already deployed. Remote redeployment is intentionally disabled.")
    elif st.button("Deploy / Redeploy Contract", key="btn_deploy_contract", disabled=not ganache_connected):
        try:
            with st.spinner("Compiling LogRegistry.sol (Solidity 0.8.19, paris) & deploying..."):
                acct = get_active_account(client)
                deploy_res = client.deploy_contract(from_account=acct)
            set_flash(
                "success",
                f"Deployed LogRegistry at `{deploy_res['address']}` "
                f"(tx `{shorten_hex(deploy_res['tx_hash'])}`, gas {deploy_res['gas_used']}).",
            )
            st.rerun()
        except Exception as exc:
            st.error(f"Deployment failed: {exc}")

    st.markdown("---")
    st.subheader("Chain Fingerprint Checkpoints")
    bc_fp = Blockchain(
        blocks=blocks,
        difficulty=int(st.session_state["difficulty"]),
        auto_create_genesis=False,
    )
    local_fp = bc_fp.compute_fingerprint()
    render_panel("Current Local Chain Fingerprint", local_fp, ACCENT_GREEN)

    cp_col1, cp_col2 = st.columns([2, 1])
    with cp_col1:
        if contract_ready:
            try:
                latest_cp = client.get_latest_checkpoint()
                if latest_cp:
                    cp_ts = datetime.fromtimestamp(
                        latest_cp["timestamp"], tz=timezone.utc
                    ).strftime("%Y-%m-%d %H:%M:%S UTC")
                    render_panel(
                        f"Latest On-Chain Checkpoint (Blocks: {latest_cp['block_count']} | {cp_ts})",
                        latest_cp["chain_fingerprint"],
                        ACCENT_GREEN,
                    )
                else:
                    st.info("No checkpoints anchored on this contract yet.")
            except Exception as exc:
                st.warning(f"Could not read latest checkpoint: {exc}")
        else:
            st.caption(f"Connect {network_label} and configure LogRegistry to read checkpoints.")

    with cp_col2:
        st.write("")
        if st.button(
            "Anchor Fingerprint Checkpoint",
            disabled=not contract_ready,
            key="btn_anchor_cp",
        ):
            try:
                with st.spinner("Sending anchorCheckpoint transaction..."):
                    acct = get_active_account(client)
                    cp_res = client.anchor_checkpoint(local_fp, from_account=acct)
                set_flash(
                    "success",
                    f"Checkpoint anchored! Tx: `{shorten_hex(cp_res['tx_hash'])}` "
                    f"(Gas: {cp_res['gas_used']})",
                )
                st.rerun()
            except Exception as exc:
                st.error(f"Checkpoint anchor failed: {exc}")

    st.markdown("---")
    st.subheader("Recent `LogAnchored` Events")
    if contract_ready:
        try:
            events = client.get_recent_events(limit=50)
            if events:
                ev_df = pd.DataFrame(
                    [
                        {
                            "Slip Index": e["index"],
                            "Anchored Hash": shorten_hex(e["block_hash"]),
                            "Submitter": shorten_hex(e["submitter"], 10, 8),
                            "Tx ID": shorten_hex(e["tx_hash"]),
                            "Sepolia Etherscan": f"https://sepolia.etherscan.io/tx/{e['tx_hash']}" if client.network_mode == "sepolia" else "",
                            "Eth Block": e["eth_block_number"],
                        }
                        for e in events
                    ]
                )
                st.dataframe(ev_df, use_container_width=True, hide_index=True)
            else:
                st.info("No LogAnchored events emitted yet.")
        except Exception as exc:
            st.warning(f"Unable to load events: {exc}")
    else:
        st.caption(f"Events will appear once {network_label} is connected and LogRegistry is available.")
