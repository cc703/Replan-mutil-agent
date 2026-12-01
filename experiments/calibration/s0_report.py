"""Small, explicit coverage summaries for S0 calibration."""

from typing import Any


def coverage(records: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Report all seeds and keep unresolved cases in the denominator."""
    result = []
    for gradient in ("R0", "R1", "R2", "R3"):
        for scale in ("S", "M", "L"):
            cells = sorted(
                (r for r in records.values() if r["gradient"] == gradient and r["scale"] == scale),
                key=lambda r: r["seed"],
            )
            result.append(
                {
                    "gradient": gradient,
                    "scale": scale,
                    "registered": 3,
                    "accepted": sum(r["status"] == "ACCEPTED" for r in cells),
                    "seeds": [
                        {"seed": r["seed"], "status": r["status"], "reason": r["reason"]}
                        for r in cells
                    ],
                }
            )
    return result


def certified_coverage(
    records: dict[str, dict[str, Any]], summary: dict[str, Any]
) -> list[dict[str, Any]]:
    """Show every registered seed, including stages not reached."""
    matrix = []
    for gradient in ("R1", "R2", "R3"):
        for scale in ("S", "M", "L"):
            cells = sorted(
                (r for r in records.values() if r["gradient"] == gradient and r["scale"] == scale),
                key=lambda r: r["seed"],
            )
            matrix.append(
                {
                    "gradient": gradient,
                    "scale": scale,
                    "registered": 3,
                    "seeds": [
                        {"seed": r["seed"], "construction": r["status"], **summary[r["case_id"]]}
                        for r in cells
                    ],
                }
            )
    return matrix
