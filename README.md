# SOC Case Replay

Correlate logged authentication failures, account resets and successes using a replayable, frozen evidence file. Compare review candidates with labeled success anchors.

## Quick start

Python 3.11+; no dependencies or network.

```sh
python main.py events.jsonl --labels labels.json
python -m unittest -v
```

The synthetic sample has one true positive and one true negative. Each case references source line numbers; the report fingerprints the evidence bytes. Exit 1 indicates evaluation mismatches and 2 indicates input errors.

## Scope and limitations

A transparent rule, not proof of compromise; no live ingestion, time-skew correction, or production baselining.

AI-assisted portfolio starter; verified against local synthetic fixtures, not deployed.

## Rule replay and arrival-lateness regression

```sh
python compare.py events.jsonl labels.json versions.json --gate-version batch-baseline-v1
python compare.py events.jsonl labels.json versions.json --gate-version strict-arrival-v2
python compare.py events.jsonl labels.json versions.json --gate-version loose-batch-v3
```

The baseline matches both labels. Strict arrival has a false negative because
out-of-order evidence is behind the watermark; the loose version has a false
positive because one routine failure is sufficient. A gate exits 1 when its
selected version differs from the labels, while still returning the comparison.
For `drop` and `error`, the watermark is the largest event time seen so far
minus the configured lateness, rather than wall time. Exact-watermark arrivals
are accepted. `batch` ignores arrival time and sorts by event timestamps.
Dropped arrivals retain their original source coordinates, and all runs use
the full success-anchor label population to avoid hiding misses. This is an
offline replay model, not a streaming window engine or a production detection
accuracy claim.

## Live operator-fed session

Run in the foreground, paste one JSON object from `live-demo.jsonl` per line,
and watch the JSON result arrive before entering the next line. For a
reproducible run with the included synthetic evidence:

```sh
python live.py < live-demo.jsonl
python -m unittest -v
```

Local JSONL stdin adds opaque evidence or labels after a success is available. New out-of-order evidence can change existing cases, so each accepted input emits an incremented revision with added/revised/retracted case IDs, the new evidence digest and labeled-only metrics. Unlabeled anchors are counted separately.

On a typical POSIX terminal Ctrl+D sends EOF; Ctrl+C interrupts a run.
Sessions are bounded and in-memory. Incomplete records are held until their
newline arrives; an incomplete record at EOF or validation failure is reported
without committing proposed state. Exit 2 means an input was rejected; exit 0
means the input was accepted and does not imply no findings.

**Interview tradeoff:** this is an operator-owned, bounded local replay, not
a SIEM connector or autonomous responder. It favors deterministic evidence
and explicit correction over high-throughput parsing. Source IDs and
timestamps are not authenticated; digests identify content but do not prove
custody. Only use synthetic or explicitly authorized, minimized records.
AI-assisted live workflow; exercised locally with subprocess tests, not deployed.
