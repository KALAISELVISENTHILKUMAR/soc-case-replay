"""Replay one frozen scenario using multiple versioned correlation configurations."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import sys

from main import evaluate, replay


def input_policy(records, lateness, policy):
    """Accept records at the watermark; older arrivals drop or fail."""
    maximum, kept, dropped = None, [], []
    for n, line in enumerate(records.splitlines(), 1):
        if not line.strip():
            kept.append(line)
            continue
        row = json.loads(line)
        stamp = datetime.fromisoformat(row["at"])
        if stamp.tzinfo is None:
            raise ValueError(f"line {n}: explicit time zone required")
        stamp = stamp.astimezone(timezone.utc)
        if maximum is not None and stamp < maximum - lateness and policy != "batch":
            if policy == "error":
                raise ValueError(f"line {n}: timestamp is behind the watermark")
            dropped.append({"line": n, "id": row["id"], "watermark": (maximum-lateness).isoformat()})
            kept.append("")  # Preserve original evidence line numbering.
        else:
            kept.append(line)
        maximum = max(maximum, stamp) if maximum is not None else stamp
    return "\n".join(kept), dropped


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("events", type=Path)
    p.add_argument("labels", type=Path)
    p.add_argument("config", type=Path)
    p.add_argument("--gate-version", help="exit 1 if this version's predictions differ from labels")
    args = p.parse_args()
    try:
        raw, config = args.events.read_bytes(), args.config.read_bytes()
        text = raw.decode()
        labels = json.loads(args.labels.read_text(encoding="utf-8"))
        # Validate the full input and retain its success anchor universe for evaluation.
        _, anchors = replay(text, timedelta(minutes=15), 2)
        versions, reports = set(), []
        for rule in json.loads(config):
            v, m, t, late, pol = (rule[k] for k in ("version","minutes","threshold","lateness_minutes","policy"))
            if (not isinstance(v, str) or not v.strip() or v in versions or pol not in ("batch","drop","error")
                    or not all(type(n) is int for n in (m,t,late)) or not (1 <= m <= 1440 and 1 <= t <= 100 and 0 <= late <= 1440)):
                raise ValueError("invalid or repeated rule configuration")
            versions.add(v)
            filtered, dropped = input_policy(text, timedelta(minutes=late), pol)
            cases, _ = replay(filtered, timedelta(minutes=m), t)
            reports.append({"version": v, "settings": rule, "dropped": dropped,
                            "alerts": cases, "evaluation": evaluate(cases, anchors, labels)})
        if not reports or (args.gate_version is not None and args.gate_version not in versions):
            raise ValueError("no matching rule version")
        print(json.dumps({"evidence_sha256": hashlib.sha256(raw).hexdigest(),
                          "config_sha256": hashlib.sha256(config).hexdigest(), "runs": reports}, indent=2,
                         sort_keys=True))
        return 1 if any(r["version"] == args.gate_version and r["evaluation"]["diff"] for r in reports) else 0
    except (AttributeError, TypeError, KeyError, OSError, ValueError) as exc:
        print(f"Replay comparison error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
