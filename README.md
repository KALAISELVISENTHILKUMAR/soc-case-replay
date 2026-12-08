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
