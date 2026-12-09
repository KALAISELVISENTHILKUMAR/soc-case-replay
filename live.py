"""Replay a bounded session of explicitly authorized local SOC exercise records."""
import argparse
from datetime import timedelta
import hashlib
import json
import re

from main import evaluate, replay
from stream_io import events

TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--minutes",type=int,default=15)
    parser.add_argument("--threshold",type=int,default=2)
    parser.add_argument("--limit",type=int,default=500)
    args=parser.parse_args()
    if not 1<=args.minutes<=1440 or not 1<=args.threshold<=100 or not 1<=args.limit<=3000:
        parser.error("invalid bounds")
    history, labels, prior = [],{},{}
    revision=0

    def update(message):
        nonlocal history, labels, prior, revision
        kind=message.get("kind")
        if kind=="evidence" and set(message)=={"kind","event"}:
            row=message["event"]
            if not isinstance(row,dict) or set(row)!={"id","account","source","kind","at"}:
                raise ValueError("invalid evidence fields")
            if any(not isinstance(row[k],str) or not TOKEN.fullmatch(row[k]) for k in ("id","account","source")):
                raise ValueError("use opaque evidence identifiers")
            if len(history)>=args.limit:
                raise ValueError("history limit")
            next_history=history+[json.dumps(row,sort_keys=True,separators=(",",":"))]
            next_labels=labels
        elif kind=="label" and set(message)=={"kind","anchor","value"} and type(message["value"]) is bool:
            next_history=history
            next_labels={**labels,message["anchor"]:message["value"]}
        else:
            raise ValueError("invalid message")
        raw="\n".join(next_history)
        found,anchors=replay(raw,timedelta(minutes=args.minutes),args.threshold)
        if next_labels.keys()-anchors:
            raise ValueError("label has no success anchor")
        # Remove the account before publishing findings to stdout.
        current={c["anchor"]:{k:v for k,v in c.items() if k!="account"} for c in found}
        changes=[{"anchor":k,"kind":("added" if k not in prior else "retracted" if k not in current else "revised")}
                 for k in sorted(prior.keys()|current.keys()) if prior.get(k)!=current.get(k)]
        label_scope=set(next_labels)
        score=evaluate([c for c in found if c["anchor"] in label_scope],label_scope,next_labels)
        history,labels,prior=next_history,next_labels,current
        revision+=1
        return {"revision":revision,"accepted_evidence":len(history),"evidence_sha256":hashlib.sha256(raw.encode()).hexdigest(),
                "change_set":changes,"cases":list(current.values()),"scored_anchors":len(labels),
                "unlabeled_anchors":len(anchors-label_scope),"label_score":score}

    return events(update)


if __name__=="__main__":
    raise SystemExit(main())
