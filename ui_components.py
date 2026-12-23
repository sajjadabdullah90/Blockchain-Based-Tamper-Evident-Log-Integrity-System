"""
Custom SVG, CSS, and vanilla JavaScript Evidence Room components rendered via
`st.components.v1.html(..., scrolling=False)`.

Visual concept:
  - System logs are printed onto textured archival paper slips feeding out of a
    mechanical log printer.
  - Each slip is stamped with a unique embossed wax seal deterministically
    generated from its real SHA-256 block hash.
  - Consecutive slips are joined by metallic chain links (representing
    `previous_hash` chaining).
  - Every animation is driven strictly by real data from `blockchain.py`,
    `storage.py`, and `contract_client.py`, and respects `prefers-reduced-motion`.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Optional

import streamlit.components.v1 as components

from blockchain import Block, VerificationResult

LEVEL_COLORS: dict[str, str] = {
    "INFO": "#01C38D",
    "WARNING": "#F5B841",
    "ERROR": "#FF8A5C",
    "CRITICAL": "#FF5C5C",
}


def _safe_json(data: Any) -> str:
    """Serialize Python data safely for embedding inside an HTML <script> tag."""
    return json.dumps(data).replace("</", "<\\/")


def _fmt_short_time(ts: str) -> str:
    """Format ISO timestamps cleanly for evidence slips."""
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M:%S UTC")
    except Exception:
        return ts


def _base_css() -> str:
    """Shared fonts, dark palette, paper texture classes, scrollbars, and reduced-motion rules."""
    return """
    @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:wght@400;500;600&family=Zilla+Slab:wght@500;600;700&display=swap');

    :root, html, body {
        color-scheme: dark;
        margin: 0;
        padding: 0;
        border: 0 !important;
        outline: none !important;
        background: transparent;
        color: #FFFFFF;
        font-family: 'IBM Plex Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
        font-weight: 400;
        overflow: hidden;
    }
    * { box-sizing: border-box; }

    @supports not selector(::-webkit-scrollbar) {
        * {
            scrollbar-width: thin;
            scrollbar-color: #01C38D #132D46;
        }
    }
    *::-webkit-scrollbar {
        width: 7px;
        height: 7px;
    }
    *::-webkit-scrollbar-track {
        background: #132D46;
        border-radius: 999px;
    }
    *::-webkit-scrollbar-thumb {
        background: #01C38D;
        border-radius: 999px;
    }
    *::-webkit-scrollbar-thumb:hover {
        background: #14D8A0;
    }
    *::-webkit-scrollbar-corner {
        background: #132D46;
    }

    h1, h2, h3, .slab {
        font-family: 'Zilla Slab', Georgia, serif;
    }
    .mono {
        font-family: 'IBM Plex Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    }
    .pill {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        padding: 4px 11px;
        border-radius: 999px;
        font-size: 11.5px;
        font-weight: 600;
        white-space: nowrap;
    }
    .dot {
        width: 7px;
        height: 7px;
        border-radius: 50%;
        display: inline-block;
    }

    /* Archival paper slip with subtle ruled ledger lines & perforated edges */
    .paper-slip {
        position: relative;
        background-color: #F3EDE0;
        background-image:
            repeating-linear-gradient(
                to bottom,
                transparent 0px,
                transparent 18px,
                rgba(25, 30, 41, 0.055) 19px
            );
        color: #191E29;
        border-radius: 4px;
        border-left: 1px solid #D6CCB6;
        border-right: 1px solid #D6CCB6;
        box-shadow: 0 6px 18px rgba(0, 0, 0, 0.42);
    }
    .paper-slip::before,
    .paper-slip::after {
        content: "";
        position: absolute;
        left: 0;
        right: 0;
        height: 6px;
        background-size: 12px 6px;
        background-repeat: repeat-x;
        pointer-events: none;
    }
    .paper-slip::before {
        top: -5px;
        background-image: radial-gradient(circle at 6px 0px, transparent 3.2px, #F3EDE0 3.4px);
    }
    .paper-slip::after {
        bottom: -5px;
        background-image: radial-gradient(circle at 6px 6px, transparent 3.2px, #F3EDE0 3.4px);
    }

    @media (prefers-reduced-motion: reduce) {
        *, *::before, *::after {
            animation-duration: 0.01ms !important;
            animation-iteration-count: 1 !important;
            transition-duration: 0.01ms !important;
        }
    }
    """


def _seal_and_link_js() -> str:
    """Shared vanilla JS generators for hash-seeded embossed wax seals and metallic chain links."""
    return """
    function waxPalette(state) {
        if (state === 'cracked') {
            return { hi: '#FF8282', mid: '#FF5C5C', lo: '#8F1D1D', rim: '#5A1111', ink: '#FFE5E5' };
        }
        if (state === 'pending') {
            return { hi: '#FFD16B', mid: '#F5B841', lo: '#A87410', rim: '#6B4806', ink: '#FFF4D6' };
        }
        return { hi: '#2BE0AE', mid: '#01C38D', lo: '#017756', rim: '#014D38', ink: '#E6FFF8' };
    }

    function buildWaxSealSvg(hashHex, state, size, uid) {
        const h = (hashHex || '0'.repeat(64)).toLowerCase().replace(/^0x/, '').padEnd(64, '0');
        const pal = waxPalette(state);
        const cx = 50, cy = 50;
        const gradId = 'wg_' + uid;
        const filtId = 'wf_' + uid;

        // Deterministic scalloped organic wax perimeter from first 16 nibbles
        const lobes = 16;
        let rimPts = [];
        for (let i = 0; i < lobes; i++) {
            const nib = parseInt(h[i], 16);
            const angle = (i / lobes) * Math.PI * 2;
            const r = 41 + (nib % 5) * 1.35;
            rimPts.push([cx + Math.cos(angle) * r, cy + Math.sin(angle) * r]);
        }
        let dRim = '';
        for (let i = 0; i < lobes; i++) {
            const p0 = rimPts[i];
            const p1 = rimPts[(i + 1) % lobes];
            const mx = (p0[0] + p1[0]) / 2;
            const my = (p0[1] + p1[1]) / 2;
            if (i === 0) {
                const prev = rimPts[lobes - 1];
                dRim += 'M ' + ((prev[0] + p0[0]) / 2).toFixed(1) + ' ' + ((prev[1] + p0[1]) / 2).toFixed(1) + ' ';
            }
            dRim += 'Q ' + p0[0].toFixed(1) + ' ' + p0[1].toFixed(1) + ' ' + mx.toFixed(1) + ' ' + my.toFixed(1) + ' ';
        }
        dRim += 'Z';

        // Deterministic geometric sigil from remaining hash nibbles
        const sides = 3 + (parseInt(h[16], 16) % 6);
        const rotOffset = (parseInt(h[17], 16) / 16) * Math.PI;
        let polyPts = [];
        for (let s = 0; s < sides; s++) {
            const a = rotOffset + (s / sides) * Math.PI * 2;
            const rad = 18 + (parseInt(h[18 + (s % 4)], 16) % 4);
            polyPts.push((cx + Math.cos(a) * rad).toFixed(1) + ',' + (cy + Math.sin(a) * rad).toFixed(1));
        }

        const spokes = 4 + (parseInt(h[22], 16) % 6);
        let spokeLines = '';
        for (let k = 0; k < spokes; k++) {
            const a = rotOffset + (k / spokes) * Math.PI * 2;
            const rIn = 6 + (parseInt(h[23 + (k % 5)], 16) % 4);
            const rOut = 24 + (parseInt(h[28 + (k % 4)], 16) % 5);
            spokeLines += '<line x1="' + (cx + Math.cos(a) * rIn).toFixed(1) + '" y1="' + (cy + Math.sin(a) * rIn).toFixed(1) +
                '" x2="' + (cx + Math.cos(a) * rOut).toFixed(1) + '" y2="' + (cy + Math.sin(a) * rOut).toFixed(1) +
                '" stroke="' + pal.ink + '" stroke-width="1.35" stroke-opacity="0.72" stroke-linecap="round"/>';
        }

        // Outer embossed hash-dots ring
        let dots = '';
        for (let d = 0; d < 12; d++) {
            const nib = parseInt(h[32 + d], 16);
            if (nib >= 5) {
                const a = (d / 12) * Math.PI * 2;
                const dr = nib > 10 ? 1.8 : 1.1;
                dots += '<circle cx="' + (cx + Math.cos(a) * 32).toFixed(1) + '" cy="' + (cy + Math.sin(a) * 32).toFixed(1) +
                    '" r="' + dr + '" fill="' + pal.ink + '" fill-opacity="0.78"/>';
            }
        }

        // Crack lines if seal is broken
        let crackSvg = '';
        if (state === 'cracked') {
            crackSvg =
                '<path d="M 20 18 L 43 44 L 35 54 L 54 68 L 47 86" fill="none" stroke="#191E29" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"/>' +
                '<path d="M 43 44 L 68 35 L 82 40" fill="none" stroke="#191E29" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>' +
                '<path d="M 35 54 L 18 65" fill="none" stroke="#191E29" stroke-width="2" stroke-linecap="round"/>' +
                '<path d="M 20 18 L 43 44 L 35 54 L 54 68 L 47 86" fill="none" stroke="#FFFFFF" stroke-opacity="0.45" stroke-width="0.9" stroke-linecap="round"/>';
        }

        return (
            '<svg width="' + size + '" height="' + size + '" viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg">' +
            '<defs>' +
                '<radialGradient id="' + gradId + '" cx="36%" cy="32%" r="68%">' +
                    '<stop offset="0%" stop-color="' + pal.hi + '"/>' +
                    '<stop offset="55%" stop-color="' + pal.mid + '"/>' +
                    '<stop offset="100%" stop-color="' + pal.lo + '"/>' +
                '</radialGradient>' +
                '<filter id="' + filtId + '" x="-15%" y="-15%" width="130%" height="130%">' +
                    '<feDropShadow dx="0" dy="2" stdDeviation="2" flood-color="#000000" flood-opacity="0.45"/>' +
                '</filter>' +
            '</defs>' +
            '<g filter="url(#' + filtId + ')">' +
                '<path d="' + dRim + '" fill="url(#' + gradId + ')" stroke="' + pal.rim + '" stroke-width="1.6"/>' +
                '<circle cx="50" cy="50" r="36" fill="none" stroke="' + pal.rim + '" stroke-width="1.4" stroke-opacity="0.65"/>' +
                '<circle cx="50" cy="50" r="28" fill="none" stroke="' + pal.ink + '" stroke-width="1.1" stroke-opacity="0.55"/>' +
                spokeLines +
                '<polygon points="' + polyPts.join(' ') + '" fill="none" stroke="' + pal.ink + '" stroke-width="1.6" stroke-opacity="0.88" stroke-linejoin="round"/>' +
                '<circle cx="50" cy="50" r="' + (4 + (parseInt(h[44], 16) % 4)) + '" fill="' + pal.ink + '" fill-opacity="0.82"/>' +
                dots +
                crackSvg +
            '</g>' +
            '</svg>'
        );
    }

    function buildChainLinkSvg(broken) {
        if (broken) {
            return (
                '<svg width="46" height="32" viewBox="0 0 46 32" xmlns="http://www.w3.org/2000/svg">' +
                    '<g transform="rotate(-18 13 16)">' +
                        '<rect x="2" y="9" width="17" height="14" rx="7" fill="none" stroke="#FF5C5C" stroke-width="3.2"/>' +
                        '<line x1="16" y1="7" x2="21" y2="24" stroke="#191E29" stroke-width="4"/>' +
                    '</g>' +
                    '<g transform="rotate(18 33 16)">' +
                        '<rect x="27" y="9" width="17" height="14" rx="7" fill="none" stroke="#FF5C5C" stroke-width="3.2"/>' +
                        '<line x1="25" y1="8" x2="30" y2="25" stroke="#191E29" stroke-width="4"/>' +
                    '</g>' +
                    '<path d="M 20 8 L 26 14 M 26 8 L 20 14" stroke="#FF5C5C" stroke-width="1.8" stroke-linecap="round"/>' +
                '</svg>'
            );
        }
        return (
            '<svg width="46" height="32" viewBox="0 0 46 32" xmlns="http://www.w3.org/2000/svg">' +
                '<rect x="2" y="9" width="21" height="14" rx="7" fill="none" stroke="#535B68" stroke-width="4.2"/>' +
                '<rect x="2" y="9" width="21" height="14" rx="7" fill="none" stroke="#A6B0BF" stroke-width="1.6"/>' +
                '<rect x="23" y="9" width="21" height="14" rx="7" fill="none" stroke="#535B68" stroke-width="4.2"/>' +
                '<rect x="23" y="9" width="21" height="14" rx="7" fill="none" stroke="#A6B0BF" stroke-width="1.6"/>' +
                '<rect x="13" y="13.5" width="20" height="5" rx="2.5" fill="#C4CBD6" stroke="#363D48" stroke-width="1.1"/>' +
            '</svg>'
        );
    }
    """


def _render_component(html_body: str, height: int) -> None:
    """Render a self-contained HTML document via st.components.v1.html."""
    components.html(html_body, height=height, scrolling=False)


# ---------------------------------------------------------------------------
# Screen 1: Opening — Evidence Room Printer Feeding Paper Tape Into Chain
# ---------------------------------------------------------------------------


def render_evidence_opening(
    blocks: list[Block],
    meta_rows: list[dict[str, Any]],
    verification: VerificationResult,
    ganache_connected: bool,
    contract_ready: bool,
    on_chain_total: Optional[int],
) -> None:
    """Render the Opening Evidence Room stage with printer feeding tape into sealed chain."""
    recent_pairs = list(zip(blocks, meta_rows))[-5:]
    base_pos = max(0, len(blocks) - len(recent_pairs))
    slips: list[dict[str, Any]] = []
    for offset, (blk, meta) in enumerate(recent_pairs):
        pos = base_pos + offset
        is_broken = pos in verification.broken_positions
        anchored = bool(meta.get("anchored", False))
        seal_state = (
            "cracked"
            if is_broken
            else ("intact" if anchored else "pending")
        )
        link_broken = (
            verification.first_broken_block is not None
            and pos > 0
            and (pos in verification.broken_positions)
            and ((pos - 1) in verification.broken_positions)
        )
        slips.append(
            {
                "index": blk.index,
                "level": blk.log_data.get("level", "INFO").upper(),
                "source": blk.log_data.get("source", ""),
                "message": blk.log_data.get("message", ""),
                "shortHash": f"{blk.hash[:10]}...{blk.hash[-6:]}" if len(blk.hash) > 18 else blk.hash,
                "hash": blk.hash,
                "sealState": seal_state,
                "linkBroken": link_broken,
                "anchored": anchored,
            }
        )

    payload = _safe_json(
        {
            "slips": slips,
            "status": verification.status,
            "totalLocal": len(blocks),
            "onChainTotal": on_chain_total,
            "missingBlocks": verification.missing_blocks,
            "ganacheConnected": ganache_connected,
            "contractReady": contract_ready,
        }
    )

    ganache_pill = (
        '<span class="pill" style="color:#01C38D;background:rgba(1,195,141,0.14);border:1px solid rgba(1,195,141,0.45);">'
        '<span class="dot" style="background:#01C38D;"></span>Ganache Connected</span>'
        if ganache_connected
        else '<span class="pill" style="color:#FF8A5C;background:rgba(255,138,92,0.14);border:1px solid rgba(255,138,92,0.45);">'
        '<span class="dot" style="background:#FF8A5C;"></span>Off-Chain Mode</span>'
    )
    chain_pill = (
        f'<span class="pill" style="color:#01C38D;background:rgba(1,195,141,0.14);border:1px solid rgba(1,195,141,0.45);">'
        f'On-Chain: {on_chain_total} / {len(blocks)} Sealed</span>'
        if contract_ready and on_chain_total is not None
        else f'<span class="pill" style="color:#F5B841;background:rgba(245,184,65,0.14);border:1px solid rgba(245,184,65,0.45);">'
        f'Local Ledger: {len(blocks)} Slip(s)</span>'
    )
    ver_color = "#01C38D" if verification.status == "INTACT" else "#FF5C5C"
    ver_pill = (
        f'<span class="pill" style="color:{ver_color};background:rgba(19,45,70,0.9);border:1px solid {ver_color};">'
        f'Chain State: {verification.status}</span>'
    )

    html_doc = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><style>
{_base_css()}
.room-stage {{
    background: linear-gradient(160deg, #132D46 0%, #191E29 68%);
    border: 1px solid rgba(105, 110, 121, 0.38);
    border-radius: 12px;
    padding: 22px 24px 18px 24px;
}}
.top-row {{
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 16px;
    flex-wrap: wrap;
    margin-bottom: 18px;
}}
.room-title {{
    font-family: 'Zilla Slab', Georgia, serif;
    font-size: 30px;
    font-weight: 700;
    color: #FFFFFF;
    margin: 0 0 6px 0;
    line-height: 1.15;
}}
.room-lead {{
    font-size: 15px;
    color: #D0D6E0;
    margin: 0;
}}
.room-lead strong {{
    color: #01C38D;
    font-weight: 600;
}}
.pills-col {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    justify-content: flex-end;
}}
.bench {{
    display: flex;
    align-items: center;
    gap: 0;
    background: rgba(25, 30, 41, 0.72);
    border: 1px solid rgba(105, 110, 121, 0.3);
    border-radius: 10px;
    padding: 18px 16px;
    overflow-x: auto;
}}
.printer-wrap {{
    flex-shrink: 0;
    display: flex;
    align-items: center;
}}
@keyframes feedSlide {{
    0%, 100% {{ transform: translateX(0px); }}
    50% {{ transform: translateX(4px); }}
}}
.tape-feed {{
    display: flex;
    align-items: center;
    margin-left: -10px;
    animation: feedSlide 4s ease-in-out infinite;
}}
.slip-unit {{
    display: flex;
    align-items: center;
    flex-shrink: 0;
}}
.mini-slip {{
    width: 170px;
    padding: 10px 10px 8px 10px;
    display: flex;
    flex-direction: column;
    gap: 4px;
}}
.ms-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-bottom: 1px dashed rgba(25, 30, 41, 0.25);
    padding-bottom: 3px;
    font-size: 11px;
    font-weight: 600;
}}
.ms-lvl {{
    font-size: 9.5px;
    font-weight: 700;
    padding: 1px 6px;
    border-radius: 3px;
    border: 1px solid currentColor;
}}
.ms-msg {{
    font-size: 11px;
    line-height: 1.3;
    color: #2A3140;
    height: 30px;
    overflow: hidden;
}}
.ms-foot {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-top: 2px;
}}
.ms-hash {{
    font-size: 9.5px;
    color: #4A5260;
}}
.ghost-slip {{
    width: 152px;
    border: 1.5px dashed #FF5C5C;
    border-radius: 6px;
    padding: 14px 10px;
    text-align: center;
    color: #FF5C5C;
    font-size: 11.5px;
    font-weight: 600;
    background: rgba(255, 92, 92, 0.08);
}}
</style></head>
<body>
<div class="room-stage">
    <div class="top-row">
        <div>
            <h1 class="room-title">Blockchain-Based Tamper-Evident Log Integrity System</h1>
            <p class="room-lead">Change one character in a log and the <strong>seal breaks</strong>.</p>
        </div>
        <div class="pills-col">
            {ganache_pill}
            {chain_pill}
            {ver_pill}
        </div>
    </div>

    <div class="bench">
        <div class="printer-wrap" id="printer-slot"></div>
        <div class="tape-feed" id="tape-feed"></div>
    </div>
</div>
<script>
(function() {{
    const D = {payload};
    {_seal_and_link_js()}

    const lampColor = D.status === 'TAMPERED' ? '#FF5C5C' : (D.ganacheConnected ? '#01C38D' : '#F5B841');
    document.getElementById('printer-slot').innerHTML =
        '<svg width="154" height="142" viewBox="0 0 154 142" xmlns="http://www.w3.org/2000/svg">' +
            '<rect x="6" y="22" width="132" height="98" rx="10" fill="#132D46" stroke="#696E79" stroke-width="2"/>' +
            '<rect x="18" y="8" width="96" height="18" rx="4" fill="#191E29" stroke="#696E79" stroke-width="1.5"/>' +
            '<rect x="24" y="13" width="84" height="8" rx="2" fill="#F3EDE0"/>' +
            '<rect x="16" y="34" width="108" height="24" rx="4" fill="#191E29" stroke="rgba(105,110,121,0.5)" stroke-width="1.2"/>' +
            '<text x="24" y="50" fill="#FFFFFF" font-family="IBM Plex Mono, monospace" font-size="10" font-weight="600">LOG PRINTER #01</text>' +
            '<circle cx="112" cy="46" r="4.5" fill="' + lampColor + '"/>' +
            '<rect x="128" y="58" width="22" height="40" rx="3" fill="#191E29" stroke="#696E79" stroke-width="1.6"/>' +
            '<rect x="134" y="64" width="6" height="28" rx="2" fill="#0D121A"/>' +
            '<circle cx="32" cy="88" r="10" fill="#191E29" stroke="#696E79" stroke-width="1.5"/>' +
            '<circle cx="32" cy="88" r="4" fill="#01C38D"/>' +
            '<line x1="54" y1="84" x2="112" y2="84" stroke="#696E79" stroke-width="2" stroke-linecap="round"/>' +
            '<line x1="54" y1="92" x2="96" y2="92" stroke="#696E79" stroke-width="2" stroke-linecap="round"/>' +
            '<text x="20" y="135" fill="#9AA1AE" font-family="IBM Plex Sans, sans-serif" font-size="10">Continuous Evidence Feed</text>' +
        '</svg>';

    const feed = document.getElementById('tape-feed');
    if (!D.slips.length) {{
        feed.innerHTML = '<div style="color:#9AA1AE;font-size:12.5px;padding-left:18px;">No sealed slips yet.</div>';
        return;
    }}

    const lvlColors = {{ INFO: '#017756', WARNING: '#A87410', ERROR: '#C85328', CRITICAL: '#B32424' }};

    D.slips.forEach(function(s, i) {{
        const unit = document.createElement('div');
        unit.className = 'slip-unit';

        if (i === 0) {{
            const leadTape = document.createElement('div');
            leadTape.style.cssText = 'width:22px;height:42px;background:#F3EDE0;border-top:1px dashed #B9AE96;border-bottom:1px dashed #B9AE96;';
            unit.appendChild(leadTape);
        }} else {{
            const link = document.createElement('div');
            link.style.cssText = 'display:flex;align-items:center;margin:0 -3px;z-index:2;';
            link.innerHTML = buildChainLinkSvg(s.linkBroken);
            unit.appendChild(link);
        }}

        const slip = document.createElement('div');
        slip.className = 'paper-slip mini-slip';

        const head = document.createElement('div');
        head.className = 'ms-head';
        const idxSpan = document.createElement('span');
        idxSpan.textContent = s.index === 0 ? '#0 GENESIS' : ('#' + s.index + ' ' + s.source.slice(0, 10));
        const lvlSpan = document.createElement('span');
        lvlSpan.className = 'ms-lvl';
        lvlSpan.style.color = lvlColors[s.level] || '#191E29';
        lvlSpan.textContent = s.level;
        head.append(idxSpan, lvlSpan);

        const msg = document.createElement('div');
        msg.className = 'ms-msg';
        msg.textContent = s.message;

        const foot = document.createElement('div');
        foot.className = 'ms-foot';
        const hEl = document.createElement('span');
        hEl.className = 'ms-hash mono';
        hEl.textContent = s.shortHash;
        const sealEl = document.createElement('div');
        sealEl.innerHTML = buildWaxSealSvg(s.hash, s.sealState, 44, 'open_' + s.index);
        foot.append(hEl, sealEl);

        slip.append(head, msg, foot);
        unit.appendChild(slip);
        feed.appendChild(unit);
    }});

    if (D.missingBlocks > 0) {{
        const wrap = document.createElement('div');
        wrap.className = 'slip-unit';
        const link = document.createElement('div');
        link.style.cssText = 'display:flex;align-items:center;margin:0 -3px;';
        link.innerHTML = buildChainLinkSvg(true);
        const ghost = document.createElement('div');
        ghost.className = 'ghost-slip';
        ghost.textContent = D.missingBlocks + ' slip(s) missing locally (deleted)';
        wrap.append(link, ghost);
        feed.appendChild(wrap);
    }}
}})();
</script>
</body>
</html>"""
    _render_component(html_doc, height=302)


# ---------------------------------------------------------------------------
# Screen 2: Seal a Log — Print Slip -> Char-by-Char Hash -> Wax Stamp -> Chain
# ---------------------------------------------------------------------------


def render_sealing_theater(
    block: Block,
    difficulty: int,
    anchored_ok: bool,
    receipt: Optional[dict[str, Any]],
    anchor_msg: str,
) -> None:
    """Animate real slip printing, char-by-char SHA-256 reveal, wax seal stamp, and chain join."""
    payload = _safe_json(
        {
            "index": block.index,
            "timestamp": _fmt_short_time(block.timestamp),
            "source": block.log_data.get("source", ""),
            "level": block.log_data.get("level", "INFO"),
            "user": block.log_data.get("user", ""),
            "message": block.log_data.get("message", ""),
            "nonce": block.nonce,
            "hash": block.hash,
            "previousHash": block.previous_hash,
            "difficulty": difficulty,
            "anchoredOk": anchored_ok,
            "txHash": receipt.get("tx_hash", "") if receipt else "",
            "ethBlock": receipt.get("eth_block_number") if receipt else None,
            "gasUsed": receipt.get("gas_used") if receipt else None,
            "anchorMsg": anchor_msg,
        }
    )

    html_doc = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><style>
{_base_css()}
.theater {{
    background: linear-gradient(155deg, #132D46 0%, #191E29 100%);
    border: 1px solid rgba(105, 110, 121, 0.36);
    border-radius: 12px;
    padding: 18px 20px;
}}
.stage-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 14px;
    gap: 10px;
    flex-wrap: wrap;
}}
.stage-title {{
    font-family: 'Zilla Slab', Georgia, serif;
    font-size: 18px;
    font-weight: 700;
    color: #FFFFFF;
}}
.step-row {{
    display: grid;
    grid-template-columns: 1.25fr 1fr;
    gap: 16px;
    align-items: stretch;
}}
@media (max-width: 780px) {{
    .step-row {{ grid-template-columns: 1fr; }}
}}
.slip-stage {{
    padding: 16px 18px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 14px;
    min-height: 170px;
}}
.slip-text {{
    flex: 1;
    font-size: 12.5px;
    line-height: 1.45;
}}
.slip-meta {{
    font-size: 11px;
    color: #4A5260;
    border-bottom: 1px dashed rgba(25, 30, 41, 0.25);
    padding-bottom: 5px;
    margin-bottom: 6px;
}}
.slip-msg {{
    font-size: 13.5px;
    font-weight: 600;
    color: #191E29;
    min-height: 40px;
    word-break: break-word;
}}
.seal-dock {{
    width: 98px;
    height: 98px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}}
@keyframes stampDrop {{
    0% {{ transform: scale(1.9) translateY(-18px); opacity: 0; }}
    65% {{ transform: scale(0.92) translateY(2px); opacity: 1; }}
    100% {{ transform: scale(1) translateY(0); opacity: 1; }}
}}
.seal-stamped {{
    animation: stampDrop 0.42s cubic-bezier(0.22, 1, 0.36, 1) forwards;
}}
.hash-ledger {{
    background: #191E29;
    border: 1px solid rgba(105, 110, 121, 0.35);
    border-radius: 10px;
    padding: 14px 16px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    gap: 10px;
}}
.lbl {{
    font-size: 10.5px;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #9AA1AE;
    font-weight: 600;
}}
.hash-stream {{
    font-size: 12.5px;
    line-height: 1.5;
    word-break: break-all;
    color: #FFFFFF;
    background: rgba(19, 45, 70, 0.55);
    border: 1px solid rgba(105, 110, 121, 0.3);
    border-radius: 8px;
    padding: 9px 11px;
    min-height: 54px;
}}
.pow-zero {{
    color: #01C38D;
    font-weight: 700;
}}
.chain-join {{
    display: flex;
    align-items: center;
    gap: 10px;
    padding-top: 4px;
    font-size: 12px;
    color: #D0D6E0;
}}
.link-anim {{
    opacity: 0.25;
    transform: translateX(-12px);
    transition: opacity 0.4s ease, transform 0.4s ease;
}}
.link-anim.joined {{
    opacity: 1;
    transform: translateX(0);
}}
</style></head>
<body>
<div class="theater">
    <div class="stage-head">
        <div class="stage-title">Evidence Slip Sealing Sequence — Block #{block.index}</div>
        <span class="pill" id="phase-pill" style="color:#01C38D;background:rgba(1,195,141,0.14);border:1px solid rgba(1,195,141,0.4);">Printing slip...</span>
    </div>
    <div class="step-row">
        <div class="paper-slip slip-stage">
            <div class="slip-text">
                <div class="slip-meta mono" id="slip-meta"></div>
                <div class="slip-msg" id="slip-msg"></div>
                <div style="margin-top:8px;font-size:11px;color:#4A5260;" class="mono" id="slip-nonce"></div>
            </div>
            <div class="seal-dock" id="seal-dock"></div>
        </div>

        <div class="hash-ledger">
            <div>
                <div class="lbl" style="margin-bottom:4px;">SHA-256 Digest (Difficulty {difficulty} • Nonce {block.nonce})</div>
                <div class="hash-stream mono" id="hash-stream"></div>
            </div>
            <div class="chain-join">
                <div class="link-anim" id="link-slot"></div>
                <div id="chain-msg" style="word-break:break-all;"></div>
            </div>
        </div>
    </div>
</div>
<script>
(function() {{
    const D = {payload};
    {_seal_and_link_js()}
    const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    const pill = document.getElementById('phase-pill');
    const slipMeta = document.getElementById('slip-meta');
    const slipMsg = document.getElementById('slip-msg');
    const slipNonce = document.getElementById('slip-nonce');
    const sealDock = document.getElementById('seal-dock');
    const hashStream = document.getElementById('hash-stream');
    const linkSlot = document.getElementById('link-slot');
    const chainMsg = document.getElementById('chain-msg');
    const timers = [];

    const sealState = D.anchoredOk ? 'intact' : 'pending';
    slipMeta.textContent = '#' + D.index + ' | ' + D.level + ' | ' + D.source + ' | ' + D.user + ' | ' + D.timestamp;
    linkSlot.innerHTML = buildChainLinkSvg(false);

    function renderHashPrefix(len) {{
        const sub = D.hash.slice(0, len);
        const zeros = sub.slice(0, Math.min(len, D.difficulty));
        const rest = sub.slice(Math.min(len, D.difficulty));
        hashStream.innerHTML = '<span class="pow-zero">' + zeros + '</span>' + rest;
    }}

    function finalizeAnchor() {{
        linkSlot.classList.add('joined');
        if (D.anchoredOk) {{
            pill.textContent = 'Sealed & Joined On-Chain';
            chainMsg.innerHTML =
                '<span style="color:#01C38D;font-weight:600;">Joined chain after confirmation</span><br/>' +
                '<span class="mono" style="font-size:11px;color:#9AA1AE;">Tx: ' + D.txHash + ' | Eth #' + D.ethBlock + ' | Gas ' + D.gasUsed + '</span>';
        }} else {{
            pill.textContent = 'Sealed Locally (Pending Anchor)';
            pill.style.color = '#F5B841';
            pill.style.borderColor = 'rgba(245,184,65,0.45)';
            pill.style.background = 'rgba(245,184,65,0.14)';
            chainMsg.innerHTML =
                '<span style="color:#F5B841;font-weight:600;">Awaiting on-chain confirmation</span><br/>' +
                '<span style="font-size:11px;color:#9AA1AE;"></span>';
            chainMsg.querySelector('span:last-child').textContent = D.anchorMsg;
        }}
    }}

    function stampSeal() {{
        const wrap = document.createElement('div');
        if (!reduced) wrap.className = 'seal-stamped';
        wrap.innerHTML = buildWaxSealSvg(D.hash, sealState, 92, 'theater_' + D.index);
        sealDock.innerHTML = '';
        sealDock.appendChild(wrap);
    }}

    if (reduced) {{
        slipMsg.textContent = D.message;
        slipNonce.textContent = 'Mined Nonce: ' + D.nonce;
        renderHashPrefix(D.hash.length);
        stampSeal();
        finalizeAnchor();
        return;
    }}

    // Step 1: Print text onto the paper slip
    const fullMsg = D.message;
    const msgSteps = Math.min(28, Math.max(10, fullMsg.length));
    for (let i = 1; i <= msgSteps; i++) {{
        timers.push(setTimeout(function() {{
            const cut = Math.ceil((i / msgSteps) * fullMsg.length);
            slipMsg.textContent = fullMsg.slice(0, cut);
        }}, i * 16));
    }}

    // Step 2: Generate real hash character by character
    const hashStart = msgSteps * 16 + 80;
    timers.push(setTimeout(function() {{
        pill.textContent = 'Generating SHA-256 hash...';
        slipNonce.textContent = 'Real Nonce: ' + D.nonce;
    }}, hashStart));

    for (let c = 1; c <= D.hash.length; c++) {{
        timers.push(setTimeout(function() {{
            renderHashPrefix(c);
        }}, hashStart + c * 15));
    }}

    // Step 3: Stamp wax seal down
    const stampTime = hashStart + D.hash.length * 15 + 110;
    timers.push(setTimeout(function() {{
        pill.textContent = 'Stamping wax seal...';
        stampSeal();
    }}, stampTime));

    // Step 4: Join chain after transaction confirmation
    const joinTime = stampTime + 460;
    timers.push(setTimeout(finalizeAnchor, joinTime));

    window.addEventListener('beforeunload', function() {{
        timers.forEach(clearTimeout);
    }});
}})();
</script>
</body>
</html>"""
    _render_component(html_doc, height=286)


# ---------------------------------------------------------------------------
# Screen 3: Inspect — Horizontal Scrollable Paper Tape of All Sealed Logs
# ---------------------------------------------------------------------------


def render_evidence_tape(
    blocks: list[Block],
    meta_rows: list[dict[str, Any]],
    verification: VerificationResult,
) -> None:
    """Render a horizontal scrollable tape of all sealed logs; clicking a seal opens its dossier."""
    first_broken_pos: Optional[int] = (
        min(verification.broken_positions) if verification.broken_positions else None
    )
    slips: list[dict[str, Any]] = []
    for pos, (blk, meta) in enumerate(zip(blocks, meta_rows)):
        is_broken = pos in verification.broken_positions
        anchored = bool(meta.get("anchored", False))
        seal_state = "cracked" if is_broken else ("intact" if anchored else "pending")
        link_broken = (
            first_broken_pos is not None
            and pos > 0
            and (pos in verification.broken_positions)
            and ((pos - 1) in verification.broken_positions)
        )
        slips.append(
            {
                "pos": pos,
                "index": blk.index,
                "isGenesis": blk.index == 0,
                "timestamp": blk.timestamp,
                "shortTime": _fmt_short_time(blk.timestamp),
                "level": blk.log_data.get("level", "INFO").upper(),
                "source": blk.log_data.get("source", ""),
                "user": blk.log_data.get("user", ""),
                "message": blk.log_data.get("message", ""),
                "nonce": blk.nonce,
                "hash": blk.hash,
                "previousHash": blk.previous_hash,
                "dataHash": blk.data_hash(),
                "anchored": anchored,
                "txHash": meta.get("tx_hash") or "",
                "ethBlock": meta.get("eth_block_number"),
                "gasUsed": meta.get("gas_used"),
                "sealState": seal_state,
                "linkBroken": link_broken,
            }
        )

    payload = _safe_json({"slips": slips})

    html_doc = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><style>
{_base_css()}
.tape-shell {{
    background: rgba(19, 45, 70, 0.55);
    border: 1px solid rgba(105, 110, 121, 0.36);
    border-radius: 12px;
    padding: 14px 16px;
}}
.tape-top {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 10px;
    gap: 10px;
    flex-wrap: wrap;
}}
.tape-title {{
    font-family: 'Zilla Slab', Georgia, serif;
    font-size: 16px;
    font-weight: 700;
    color: #FFFFFF;
}}
.tape-hint {{
    font-size: 12px;
    color: #B7BEC8;
}}
.tape-scroll {{
    display: flex;
    align-items: center;
    overflow-x: auto;
    padding: 10px 6px 14px 6px;
    background: rgba(25, 30, 41, 0.72);
    border: 1px solid rgba(105, 110, 121, 0.28);
    border-radius: 10px;
}}
.tape-unit {{
    display: flex;
    align-items: center;
    flex-shrink: 0;
}}
.tape-slip {{
    width: 196px;
    padding: 11px 12px 9px 12px;
    transition: transform 0.2s ease, box-shadow 0.2s ease;
}}
.tape-slip.active {{
    transform: translateY(-3px);
    box-shadow: 0 0 0 2px #01C38D, 0 10px 24px rgba(1, 195, 141, 0.24);
}}
.ts-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 11.5px;
    font-weight: 700;
    border-bottom: 1px dashed rgba(25, 30, 41, 0.25);
    padding-bottom: 4px;
    margin-bottom: 5px;
}}
.ts-msg {{
    font-size: 11.5px;
    line-height: 1.32;
    color: #2A3140;
    height: 32px;
    overflow: hidden;
    margin-bottom: 6px;
}}
.ts-foot {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 6px;
}}
.seal-btn {{
    background: transparent;
    border: none;
    padding: 0;
    cursor: pointer;
    border-radius: 50%;
    transition: transform 0.18s ease;
}}
.seal-btn:hover {{ transform: scale(1.1); }}
.dossier {{
    margin-top: 12px;
    background: #191E29;
    border: 1px solid rgba(1, 195, 141, 0.4);
    border-radius: 10px;
    padding: 14px 16px;
    display: grid;
    grid-template-columns: 112px 1fr 1.45fr;
    gap: 14px;
    align-items: center;
}}
@media (max-width: 780px) {{
    .dossier {{ grid-template-columns: 1fr; }}
}}
.d-lbl {{
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #9AA1AE;
    margin-bottom: 2px;
}}
.d-val {{
    font-size: 12.5px;
    color: #FFFFFF;
    margin-bottom: 7px;
    overflow-wrap: anywhere;
    word-break: break-all;
}}
.d-hash {{
    font-size: 11px;
    color: #01C38D;
    margin-bottom: 7px;
    overflow-wrap: anywhere;
    word-break: break-all;
}}
</style></head>
<body>
<div class="tape-shell">
    <div class="tape-top">
        <div class="tape-title">Sealed Evidence Tape ({len(slips)} Slip(s))</div>
        <div class="tape-hint">Scroll horizontally across all sealed logs • Click any wax seal to open its dossier</div>
    </div>
    <div class="tape-scroll" id="tape-scroll"></div>
    <div class="dossier" id="dossier"></div>
</div>
<script>
(function() {{
    const D = {payload};
    {_seal_and_link_js()}
    const slips = D.slips || [];
    const scrollEl = document.getElementById('tape-scroll');
    const dossierEl = document.getElementById('dossier');

    if (!slips.length) {{
        scrollEl.innerHTML = '<div style="color:#9AA1AE;font-size:12.5px;padding:10px;">No sealed logs found.</div>';
        dossierEl.style.display = 'none';
        return;
    }}

    let selectedPos = slips.length - 1;

    function openDossier(s) {{
        dossierEl.innerHTML = '';
        const sealCol = document.createElement('div');
        sealCol.style.textAlign = 'center';
        sealCol.innerHTML = buildWaxSealSvg(s.hash, s.sealState, 96, 'dos_' + s.index) +
            '<div style="font-size:10.5px;color:#9AA1AE;margin-top:4px;" class="mono">Seal #' + s.index + '</div>';

        const infoCol = document.createElement('div');
        infoCol.innerHTML =
            '<div class="d-lbl">Block &amp; Timestamp</div><div class="d-val" id="dos-blk"></div>' +
            '<div class="d-lbl">Source / User / Level / Nonce</div><div class="d-val" id="dos-src"></div>' +
            '<div class="d-lbl">Log Entry Message</div><div class="d-val" id="dos-msg"></div>';
        infoCol.querySelector('#dos-blk').textContent =
            'Local Block #' + s.index + (s.isGenesis ? ' (GENESIS)' : '') +
            (s.ethBlock !== null && s.ethBlock !== undefined ? ' • Eth Block #' + s.ethBlock : ' • Off-Chain') +
            ' • ' + s.timestamp;
        infoCol.querySelector('#dos-src').textContent =
            s.source + ' • ' + s.user + ' • ' + s.level + ' • Nonce ' + s.nonce;
        infoCol.querySelector('#dos-msg').textContent = s.message;

        const hashCol = document.createElement('div');
        hashCol.innerHTML =
            '<div class="d-lbl">Block Hash (SHA-256)</div><div class="d-hash mono" id="dos-hash"></div>' +
            '<div class="d-lbl">Previous Block Hash</div><div class="d-hash mono" style="color:#B7BEC8;" id="dos-prev"></div>' +
            '<div class="d-lbl">Transaction ID (Ganache)</div><div class="d-val mono" style="font-size:11px;" id="dos-tx"></div>';
        hashCol.querySelector('#dos-hash').textContent = s.hash;
        hashCol.querySelector('#dos-prev').textContent = s.previousHash;
        hashCol.querySelector('#dos-tx').textContent = s.txHash
            ? (s.txHash + (s.gasUsed ? ' (Gas: ' + s.gasUsed + ')' : ''))
            : 'Pending on-chain anchor';

        dossierEl.append(sealCol, infoCol, hashCol);
    }}

    function renderTape() {{
        scrollEl.innerHTML = '';
        slips.forEach(function(s, idx) {{
            const unit = document.createElement('div');
            unit.className = 'tape-unit';
            if (idx > 0) {{
                const link = document.createElement('div');
                link.style.cssText = 'display:flex;align-items:center;margin:0 -3px;z-index:2;';
                link.innerHTML = buildChainLinkSvg(s.linkBroken);
                unit.appendChild(link);
            }}

            const slip = document.createElement('div');
            slip.className = 'paper-slip tape-slip' + (idx === selectedPos ? ' active' : '');

            const head = document.createElement('div');
            head.className = 'ts-head';
            const idxEl = document.createElement('span');
            idxEl.textContent = s.isGenesis ? '#0 GENESIS' : ('#' + s.index + ' ' + s.source.slice(0, 12));
            const lvlEl = document.createElement('span');
            lvlEl.style.fontSize = '10px';
            lvlEl.textContent = s.level;
            head.append(idxEl, lvlEl);

            const msgEl = document.createElement('div');
            msgEl.className = 'ts-msg';
            msgEl.textContent = s.message;

            const foot = document.createElement('div');
            foot.className = 'ts-foot';
            const metaText = document.createElement('div');
            metaText.style.cssText = 'font-size:9.5px;color:#4A5260;line-height:1.3;';
            metaText.innerHTML = '<div class="mono">' + s.hash.slice(0, 10) + '...</div><div>' +
                (s.anchored ? 'Anchored' : 'Pending') + '</div>';

            const btn = document.createElement('button');
            btn.className = 'seal-btn';
            btn.title = 'Click seal #' + s.index + ' to inspect';
            btn.innerHTML = buildWaxSealSvg(s.hash, s.sealState, 50, 'tape_' + s.index + '_' + idx);
            btn.addEventListener('click', function() {{
                selectedPos = idx;
                renderTape();
                openDossier(s);
            }});

            foot.append(metaText, btn);
            slip.append(head, msgEl, foot);
            unit.appendChild(slip);
            scrollEl.appendChild(unit);
        }});
        // Scroll newest slip into view on initial render
        if (scrollEl.lastElementChild) {{
            scrollEl.scrollLeft = scrollEl.scrollWidth;
        }}
    }}

    renderTape();
    openDossier(slips[selectedPos]);
}})();
</script>
</body>
</html>"""
    _render_component(html_doc, height=455 if slips else 130)


# ---------------------------------------------------------------------------
# Screen 4: Tamper Test — Glowing Changed Chars, Cracking Seal, Hash Diff
# ---------------------------------------------------------------------------


def render_tamper_evidence_bench(
    target_pos: int,
    target_index: int,
    original_message: str,
    edited_message: str,
    original_hash: str,
    new_hash: str,
    chain_blocks: list[Block],
    verification: VerificationResult,
    attack_mode: str,
) -> None:
    """Render the real-result tamper test: glowing diff chars, cracking wax seal, hash comparison, chain links."""
    first_broken_pos: Optional[int] = (
        min(verification.broken_positions) if verification.broken_positions else None
    )
    start_pos = max(0, min(target_pos - 1, max(0, len(chain_blocks) - 5)))
    end_pos = min(len(chain_blocks), start_pos + 5)

    chain_slice: list[dict[str, Any]] = []
    for pos in range(start_pos, end_pos):
        blk = chain_blocks[pos]
        is_broken = pos in verification.broken_positions
        # Break metal link to previous slip ONLY if verify_chain() actually flagged broken continuity
        link_broken = (
            first_broken_pos is not None
            and pos > 0
            and (pos in verification.broken_positions)
            and ((pos - 1) in verification.broken_positions)
            and any(
                iss.row_position == pos and iss.check_failed in ("Chain Continuity", "Chain Link (previous_hash)", "Index Sequence")
                for iss in verification.issues
            )
        )
        chain_slice.append(
            {
                "pos": pos,
                "index": blk.index,
                "isTarget": pos == target_pos,
                "hash": blk.hash,
                "shortHash": f"{blk.hash[:8]}...{blk.hash[-6:]}" if len(blk.hash) > 16 else blk.hash,
                "broken": is_broken,
                "linkBroken": link_broken,
            }
        )

    payload = _safe_json(
        {
            "targetIndex": target_index,
            "origMsg": original_message,
            "editMsg": edited_message,
            "origHash": original_hash,
            "newHash": new_hash,
            "status": verification.status,
            "firstBroken": verification.first_broken_block,
            "missingBlocks": verification.missing_blocks,
            "attackMode": attack_mode,
            "chainSlice": chain_slice,
        }
    )

    html_doc = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><style>
{_base_css()}
.tamper-bench {{
    background: linear-gradient(155deg, #132D46 0%, #191E29 100%);
    border: 1px solid rgba(255, 92, 92, 0.45);
    border-radius: 12px;
    padding: 18px 20px;
}}
.tb-top {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 14px;
    gap: 10px;
    flex-wrap: wrap;
}}
.tb-title {{
    font-family: 'Zilla Slab', Georgia, serif;
    font-size: 18px;
    font-weight: 700;
}}
.slip-compare {{
    display: grid;
    grid-template-columns: 1fr 124px;
    gap: 16px;
    align-items: center;
    margin-bottom: 14px;
}}
@media (max-width: 720px) {{
    .slip-compare {{ grid-template-columns: 1fr; }}
}}
.edited-slip {{
    padding: 14px 16px;
}}
.char-glow {{
    background: rgba(255, 92, 92, 0.34);
    color: #9E1414;
    font-weight: 700;
    border-bottom: 2px solid #FF5C5C;
    border-radius: 2px;
    padding: 0 1px;
    box-shadow: 0 0 8px rgba(255, 92, 92, 0.45);
}}
@keyframes sealCrackShake {{
    0%, 100% {{ transform: translateX(0) rotate(0deg); }}
    20% {{ transform: translateX(-5px) rotate(-3deg); }}
    40% {{ transform: translateX(5px) rotate(3deg); }}
    60% {{ transform: translateX(-4px) rotate(-2deg); }}
    80% {{ transform: translateX(4px) rotate(2deg); }}
}}
.seal-cracking {{
    animation: sealCrackShake 0.55s ease;
}}
.hash-diff-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
    margin-bottom: 14px;
}}
@media (max-width: 760px) {{
    .hash-diff-grid {{ grid-template-columns: 1fr; }}
}}
.hash-card {{
    background: #191E29;
    border: 1px solid rgba(105, 110, 121, 0.35);
    border-radius: 10px;
    padding: 11px 13px;
}}
.h-lbl {{
    font-size: 10.5px;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #9AA1AE;
    margin-bottom: 5px;
    font-weight: 600;
}}
.h-box {{
    font-size: 12px;
    line-height: 1.5;
    word-break: break-all;
}}
.hx-same {{ color: #9AA1AE; }}
.hx-orig {{ background: rgba(1, 195, 141, 0.24); color: #01C38D; font-weight: 700; border-radius: 2px; }}
.hx-new {{ background: rgba(255, 92, 92, 0.3); color: #FF5C5C; font-weight: 700; border-radius: 2px; }}
.mini-chain {{
    display: flex;
    align-items: center;
    overflow-x: auto;
    padding: 10px 10px 12px 10px;
    background: rgba(25, 30, 41, 0.72);
    border: 1px solid rgba(105, 110, 121, 0.3);
    border-radius: 10px;
}}
.mc-node {{
    display: flex;
    align-items: center;
    flex-shrink: 0;
}}
.mc-pill {{
    background: #F3EDE0;
    color: #191E29;
    border-radius: 6px;
    padding: 7px 10px;
    font-size: 11px;
    min-width: 126px;
    border: 2px solid transparent;
}}
.mc-pill.broken {{
    border-color: #FF5C5C;
}}
.mc-pill.dim {{
    opacity: 0.62;
    border-color: #FF8A5C;
}}
</style></head>
<body>
<div class="tamper-bench">
    <div class="tb-top">
        <div class="tb-title" id="tb-title">Tamper Verification Result</div>
        <span class="pill" id="tb-pill"></span>
    </div>

    <div class="slip-compare">
        <div class="paper-slip edited-slip">
            <div style="font-size:11px;color:#4A5260;border-bottom:1px dashed rgba(25,30,41,0.25);padding-bottom:4px;margin-bottom:6px;" class="mono">
                Edited Copy of Slip #{target_index} — Changed characters glow
            </div>
            <div style="font-size:14px;font-weight:600;line-height:1.45;word-break:break-word;" id="glow-msg"></div>
            <div style="font-size:11px;color:#4A5260;margin-top:6px;" id="orig-ref"></div>
        </div>
        <div style="text-align:center;" id="cracked-seal-box"></div>
    </div>

    <div class="hash-diff-grid">
        <div class="hash-card">
            <div class="h-lbl">Original Sealed Hash (Expected)</div>
            <div class="h-box mono" id="orig-hash-box"></div>
        </div>
        <div class="hash-card">
            <div class="h-lbl" id="new-hash-lbl">Recomputed Hash After Edit (Found)</div>
            <div class="h-box mono" id="new-hash-box"></div>
        </div>
    </div>

    <div class="h-lbl" style="margin-bottom:6px;">Chain Link Impact (Driven by Real verify_chain() Result)</div>
    <div class="mini-chain" id="mini-chain"></div>
</div>
<script>
(function() {{
    const D = {payload};
    {_seal_and_link_js()}
    const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const isTampered = D.status === 'TAMPERED';

    const pill = document.getElementById('tb-pill');
    pill.textContent = isTampered
        ? ('SEAL BROKEN — First Failure at #' + D.firstBroken)
        : 'INTACT (No Change Detected)';
    pill.style.color = isTampered ? '#FF5C5C' : '#01C38D';
    pill.style.border = '1px solid ' + (isTampered ? '#FF5C5C' : '#01C38D');
    pill.style.background = isTampered ? 'rgba(255,92,92,0.16)' : 'rgba(1,195,141,0.16)';

    // Highlight changed characters in edited message
    const glowEl = document.getElementById('glow-msg');
    const a = D.origMsg || '';
    const b = D.editMsg || '';
    if (!b.length) {{
        glowEl.textContent = '(Deleted / Empty)';
    }} else {{
        for (let i = 0; i < b.length; i++) {{
            const span = document.createElement('span');
            span.textContent = b[i];
            if (i >= a.length || b[i] !== a[i]) {{
                span.className = 'char-glow';
            }}
            glowEl.appendChild(span);
        }}
    }}
    document.getElementById('orig-ref').textContent = 'Original text: "' + a + '"';

    // Seal: cracked when tampered, intact otherwise
    const sealBox = document.getElementById('cracked-seal-box');
    const sealState = isTampered ? 'cracked' : 'intact';
    sealBox.innerHTML = '<div class="' + (isTampered && !reduced ? 'seal-cracking' : '') + '">' +
        buildWaxSealSvg(D.origHash, sealState, 96, 'tamp_' + D.targetIndex) +
        '</div><div style="font-size:11px;font-weight:700;margin-top:4px;color:' +
        (isTampered ? '#FF5C5C' : '#01C38D') + ';">' + (isTampered ? 'SEAL CRACKED' : 'SEAL INTACT') + '</div>';

    // Side-by-side hash diff
    const oBox = document.getElementById('orig-hash-box');
    const nBox = document.getElementById('new-hash-box');
    const oh = (D.origHash || '').padEnd(64, '0');
    const nh = (D.newHash || '').padEnd(64, '0');
    let diffs = 0;
    let oHtml = '', nHtml = '';
    for (let i = 0; i < 64; i++) {{
        if (oh[i] === nh[i]) {{
            oHtml += '<span class="hx-same">' + oh[i] + '</span>';
            nHtml += '<span class="hx-same">' + nh[i] + '</span>';
        }} else {{
            diffs++;
            oHtml += '<span class="hx-orig">' + oh[i] + '</span>';
            nHtml += '<span class="hx-new">' + nh[i] + '</span>';
        }}
    }}
    oBox.innerHTML = oHtml;
    nBox.innerHTML = nHtml;
    document.getElementById('new-hash-lbl').textContent =
        'Hash After Edit (' + diffs + '/64 hex chars changed)';

    // Chain links slice driven strictly by real verify_chain() broken_positions & issues
    const mc = document.getElementById('mini-chain');
    D.chainSlice.forEach(function(item, idx) {{
        const wrap = document.createElement('div');
        wrap.className = 'mc-node';
        if (idx > 0) {{
            const link = document.createElement('div');
            link.innerHTML = buildChainLinkSvg(item.linkBroken);
            wrap.appendChild(link);
        }}
        const node = document.createElement('div');
        node.className = 'mc-pill' + (item.broken ? (item.isTarget ? ' broken' : ' dim') : '');
        node.innerHTML = '<div style="font-weight:700;">#' + item.index + (item.isTarget ? ' (EDITED)' : '') + '</div>' +
            '<div class="mono" style="font-size:9.5px;color:#4A5260;">' + item.shortHash + '</div>' +
            '<div style="font-size:9.5px;font-weight:600;color:' + (item.broken ? '#B32424' : '#017756') + ';">' +
            (item.broken ? (item.linkBroken ? 'Link Broken' : 'Seal Mismatch') : 'Intact') + '</div>';
        wrap.appendChild(node);
        mc.appendChild(wrap);
    }});

    if (D.missingBlocks > 0) {{
        const wrap = document.createElement('div');
        wrap.className = 'mc-node';
        const link = document.createElement('div');
        link.innerHTML = buildChainLinkSvg(true);
        const ghost = document.createElement('div');
        ghost.style.cssText = 'border:1.5px dashed #FF5C5C;border-radius:6px;padding:8px 10px;color:#FF5C5C;font-size:11px;font-weight:600;';
        ghost.textContent = D.missingBlocks + ' missing locally';
        wrap.append(link, ghost);
        mc.appendChild(wrap);
    }}
}})();
</script>
</body>
</html>"""
    _render_component(html_doc, height=492)
