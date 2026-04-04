"""
Mitigation strategies — analysis + detection logic
"""

MITIGATIONS = {
    "ghost_injection": [
        "Multilateration (MLAT): cross-verify position from multiple receivers",
        "Require MLAT position match within 100m tolerance",
        "Flag aircraft with impossible physics (sudden position jumps)",
    ],
    "replay_attack": [
        "Timestamp-based replay window detection (±10s)",
        "Sequence number tracking per ICAO address",
        "Statistical velocity consistency checks",
    ],
    "identity_spoofing": [
        "Cross-reference with secondary radar (SSR Mode C/S)",
        "ADS-B authentication extensions (proposed in RTCA DO-260C)",
        "Cryptographic signing of ADS-B messages (research phase)",
    ],
    "crc_bypass": [
        "CRC-24 only detects accidental errors — not adversarial tampering",
        "Solution: append HMAC-SHA256 signature (requires ADS-B redesign)",
        "Short-term: ground-truth correlation with primary radar",
    ]
}

def print_mitigations():
    for attack, measures in MITIGATIONS.items():
        print(f"\n[{attack.upper()}]")
        for m in measures:
            print(f"  → {m}")