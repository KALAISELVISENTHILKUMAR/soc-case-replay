import argparse
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import sys


def replay(records, window, threshold):
    """Build deterministic incident candidates from frozen synthetic evidence."""
    marks, seen = [], set()
    for line_no, line in enumerate(records.splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            event_id, account, source, kind = (row[k] for k in ("id", "account", "source", "kind"))
            if any(not isinstance(v, str) or not v.strip() for v in (event_id, account, source)):
                raise ValueError("identifiers must be nonempty strings")
            if event_id in seen:
                raise ValueError("duplicate event ID")
            if kind not in {"auth_failure", "auth_success", "mfa_reset"}:
                raise ValueError("unknown kind")
            now = datetime.fromisoformat(row["at"])
            if now.tzinfo is None:
                raise ValueError("explicit timezone required")
            seen.add(event_id)
            marks.append((now.astimezone(timezone.utc), line_no, event_id, account, source, kind))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"event line {line_no}: {exc}") from exc
    recent = defaultdict(deque)
    cases = []
    for now, line, event_id, account, source, kind in sorted(marks):
        bucket = recent[account]
        while bucket and now - bucket[0][0] > window:
            bucket.popleft()
        if kind != "auth_success":
            bucket.append((now, line, event_id, source, kind))
        else:
            failures = [e for e in bucket if e[3] == source and e[4] == "auth_failure"]
            resets = [e for e in bucket if e[4] == "mfa_reset"]
            if len(failures) >= threshold and resets:
                evidence = sorted([*failures, *resets])
                cases.append({"anchor": event_id, "account": account, "at": now.isoformat(),
                              "evidence_ids": [e[2] for e in evidence] + [event_id],
                              "evidence_lines": [e[1] for e in evidence] + [line],
                              "disposition": "review"})
            # Success resets failure streaks for this source, not independent sources.
            recent[account] = deque(e for e in bucket if not (e[3] == source and e[4] == "auth_failure"))
    return cases, {m[2] for m in marks if m[-1] == "auth_success"}


def evaluate(cases, anchors, labels):
    if not isinstance(labels, dict) or set(labels) != anchors or any(type(v) is not bool for v in labels.values()):
        raise ValueError("provide a boolean label for every success anchor and no other IDs")
    predicted = {case["anchor"] for case in cases}
    tp = sum(v and k in predicted for k, v in labels.items())
    fp = sum(not v and k in predicted for k, v in labels.items())
    fn = sum(v and k not in predicted for k, v in labels.items())
    tn = len(labels) - tp - fp - fn
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": tp/(tp+fp) if tp+fp else None,
            "recall": tp/(tp+fn) if tp+fn else None,
            "diff": [k for k in sorted(labels) if labels[k] != (k in predicted)]}


def main():
    p = argparse.ArgumentParser(description=__doc__ or "Synthetic SOC replay")
    p.add_argument("events", type=Path)
    p.add_argument("--labels", type=Path)
    p.add_argument("--minutes", type=int, default=15)
    p.add_argument("--threshold", type=int, default=2)
    a = p.parse_args()
    if not 1 <= a.minutes <= 1440 or not 1 <= a.threshold <= 100:
        p.error("minutes must be 1..1440; threshold must be 1..100")
    try:
        raw = a.events.read_bytes()
        cases, anchors = replay(raw.decode(), timedelta(minutes=a.minutes), a.threshold)
        result = {"evidence_sha256": hashlib.sha256(raw).hexdigest(),
                  "config": {"minutes": a.minutes, "threshold": a.threshold}, "cases": cases}
        if a.labels:
            result["evaluation"] = evaluate(cases, anchors, json.loads(a.labels.read_text(encoding="utf-8")))
        print(json.dumps(result, indent=2, sort_keys=True))
        return 1 if result.get("evaluation", {}).get("diff") else 0
    except (OSError, ValueError) as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
