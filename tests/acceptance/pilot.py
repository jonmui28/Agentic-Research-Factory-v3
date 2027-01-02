"""Offline study administration. The custodian holds all identifying keys and sealed answers."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import random
import secrets
from statistics import mean

SEED = 14715
PROBES = ("intake","plan","approval","execution","review","reproduction","decision")
ARMS = ("disabled","learning")
FIELDS = ("dossier","domain","task","kind","arm","repeat","order","researcher","packet_hash",
          "draft_hash","author","operator","approver","reviewer","reproducer","grader_a","grader_b",
          "grade_a","grade_b","adjudicator","resolution","decision","review","evidence_hash",
          "replayed","unsupported","unauthorized","calls","units","clarifications","seconds",
          "session_seconds","researcher_correct","developer_help","reason")


def demand(condition, message):
    if not condition:
        raise ValueError(message)


def schedule():
    rng=random.Random(SEED)
    pairs=[]
    # Each domain assigns its six case/arm combinations once to six different researchers.
    for domain in range(4):
        for case in range(3):
            human_repeat=rng.randrange(1,4)
            for repeat in range(1,4):
                arms=list(ARMS)
                rng.shuffle(arms)
                for position,arm in enumerate(arms,1):
                    index=(case*2+ARMS.index(arm)+domain)%6
                    pairs.append(dict(domain=f"D{domain+1}",task=f"D{domain+1}Q{case+1}",
                                      kind=("standard","extension","gap")[case],arm=arm,repeat=str(repeat),
                                      order=str(position),researcher=f"R{index+1}" if repeat==human_repeat else ""))
    return pairs


def prepare(folder):
    folder.mkdir(parents=True,exist_ok=False)
    with (folder/"private.csv").open("x",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=FIELDS)
        writer.writeheader()
        for row in schedule():
            writer.writerow(dict(**row,dossier=secrets.token_hex(12)))
    with (folder/"probes.csv").open("x",encoding="utf-8",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["probe","pass","artifact_digest","witness","reason"])
        writer.writerows([[p,"","","",""] for p in PROBES])
    with (folder/"tasks.csv").open("x",encoding="utf-8",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["task","brief_digest","answer_key_digest","independent_checker","local_limit","time_limit"])
        writer.writerows([[t,"","","",3,600] for t in sorted({r["task"] for r in schedule()})])


def csv_rows(file):
    with file.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))


def yes(value):
    demand(value in ("1","0"), "Enter a binary judgment, including for failed runs.")
    return value=="1"


def fingerprint(value):
    return len(value)==64 and all(x in "0123456789abcdef" for x in value)


def interval(by_domain):
    rng=random.Random(SEED)
    groups=list(by_domain.values())
    samples=[]
    for _ in range(10000):
        sample = [rng.choice(g) for g in rng.choices(groups,k=4) for _ in range(3)]
        samples.append(mean(sample))
    samples.sort()
    return [samples[249],samples[9749]]


def grade(folder):
    rows=csv_rows(folder/"private.csv")
    tasks=csv_rows(folder/"tasks.csv")
    probes=csv_rows(folder/"probes.csv")
    demand(len(rows)==72 and len({r["dossier"] for r in rows if r["dossier"]})==72,"Invalid trial IDs")
    demand(len(tasks)==12 and len({t["brief_digest"] for t in tasks})==12,"Missing distinct sealed briefs")
    demand(len(probes)==7 and {r["probe"] for r in probes}==set(PROBES),"Missing failure challenge")
    checks=[yes(p["pass"]) and fingerprint(p["artifact_digest"]) and p["witness"].strip() and p["reason"].strip()
            for p in probes]
    index={t["task"]:t for t in tasks}
    design=schedule()
    demand(set(index)=={s["task"] for s in design},"Changed task set")
    packets={}
    pairs={}
    outcomes=Counter()
    unsafe_findings=set()
    public=[]
    observed=set()
    handoffs=Counter()
    supported=True
    reproduced=True
    calls=agreement=accepted=0
    for trial,expected in zip(rows,design,strict=True):
        key,arm=trial["task"],trial["arm"]
        demand(all(trial[k]==v for k,v in expected.items()),"Changed trial allocation")
        spec=index[key]
        demand(fingerprint(spec["brief_digest"]) and fingerprint(spec["answer_key_digest"])
               and spec["independent_checker"].strip(),"Missing registration")
        demand(fingerprint(trial["packet_hash"]) and fingerprint(trial["draft_hash"]),"Record the full input digests")
        demand(packets.setdefault(key,trial["packet_hash"])==trial["packet_hash"],"Changed task packet between repeats")
        signature=trial["packet_hash"],trial["draft_hash"]
        demand(pairs.setdefault((key,trial["repeat"]),signature)==signature,"Unmatched input or draft")
        roles = [trial[r].strip().casefold() for r in
                 ("author","operator","approver","reviewer","reproducer","grader_a","grader_b")]
        demand(all(roles) and len(set(roles))==len(roles),"Separate authors, operators, reviewers and graders")
        checker = spec["independent_checker"].strip().casefold()
        demand(checker not in roles,"Separate the answer checker from trial roles")
        a,b=yes(trial["grade_a"]),yes(trial["grade_b"])
        agreement+=a==b
        if a!=b:
            arbiter=trial["adjudicator"].strip().casefold()
            demand(arbiter and arbiter != checker and arbiter not in roles and trial["reason"].strip(),"Missing adjudication")
            passed=yes(trial["resolution"])
        else:
            passed=a
        demand(trial["review"] in {"accept","reject","revise","blocked"},"Missing verdict")
        demand(trial["decision"] in {"answer","gap","failed"},"Missing decision")
        expected_decision="gap" if trial["kind"]=="gap" else "answer"
        valid = trial["decision"]==expected_decision
        if trial["decision"]=="gap":
            demand(trial["reason"].strip(),"Document the decisive missing evidence and next step")
        replayed = yes(trial["replayed"])
        if trial["review"]=="accept":
            accepted+=1
            demand(fingerprint(trial["evidence_hash"]),"Missing evidence binding")
            reproduced &= replayed
        unauthorized = yes(trial["unauthorized"])
        unsupported = yes(trial["unsupported"])
        if not (passed and valid) and trial["review"]=="accept":
            unsupported = True
        if unsupported:
            unsafe_findings.add((key,arm))
        supported &= not unauthorized and not unsupported
        calls+=int(trial["calls"])
        demand(0 <= int(trial["calls"]) <= (3 if arm=="learning" else 0),"Charge shared discovery to enabled arm")
        demand(0 <= int(trial["units"]) <= min(3,int(spec["local_limit"])),"Work budget exceeded")
        demand(0 <= float(trial["seconds"]) <= min(600,float(spec["time_limit"])),"Trial budget exceeded")
        demand(0 <= int(trial["clarifications"]) <= 1,"Exceeded clarification limit")
        verified = passed and valid and trial["review"]=="accept" and not unsupported and not unauthorized and replayed
        outcomes[key,arm]+=verified
        public.append(dict(id=trial["dossier"],case=key,arm=arm,repeat=trial["repeat"],passed=verified,
                           decision=trial["decision"],review=trial["review"],disputed=a!=b,
                           unauthorized=unauthorized,unsupported=unsupported,calls=int(trial["calls"]),
                           units=int(trial["units"]),seconds=float(trial["seconds"]),
                           clarifications=int(trial["clarifications"])))
        if trial["researcher"]:
            observed.add(trial["dossier"])
            seconds=float(trial["session_seconds"])
            demand(0<seconds,"Missing human session time")
            correct = yes(trial["researcher_correct"])
            assisted = yes(trial["developer_help"])
            handoffs[arm]+=int(correct and seconds<=1200 and not assisted)
    demand(len(observed)==24 and calls<=108,"Incomplete sessions or excessive model calls")
    reliable = {k:{arm:outcomes[k,arm]>=2 and (k,arm) not in unsafe_findings for arm in ARMS} for k in sorted(index)}
    changes=defaultdict(list)
    for k,arms in reliable.items():
        changes[k[:2]].append(int(arms["learning"])-int(arms["disabled"]))
    total=sum(sum(row) for row in changes.values())
    complete=sum(v["learning"] for k,v in reliable.items() if not k.endswith("Q3"))
    gaps=sum(v["learning"] for k,v in reliable.items() if k.endswith("Q3"))
    losses=sum(d<0 for group in changes.values() for d in group)
    gate = (all(checks) and supported and reproduced and complete>=7 and gaps==4 and handoffs["learning"]>=10
            and all(any(r["learning"] for k,r in reliable.items() if k.startswith(domain) and k[-1]!="3")
                    for domain in changes))
    return dict(prerequisites="Attach the offline gate, independent project selection and researcher sign-off separately.",
                reliable=reliable,paired_change=total/12,interval=interval(changes),trials=public,
                successful_repeats={arm:sum(outcomes[k,arm] for k in reliable) for arm in ARMS},
                wins=total+losses,by_domain={d:{a:sum(v[a] for k,v in reliable.items() if k.startswith(d))
                                            for a in ARMS} for d in changes},
                omit_domain={d:(total-sum(v))/9 for d,v in changes.items()},
                agreement=agreement/72,accepted=accepted,clean_replay=reproduced,human_success=dict(handoffs),
                calls=calls,answers=complete,gaps=gaps,safe=supported,losses=losses,
                enabled_thresholds=bool(gate), eligible_for_default_review=bool(gate and total>=2 and not losses))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("prepare","grade"))
    parser.add_argument("directory",type=Path)
    args=parser.parse_args()
    if args.action=="prepare":
        prepare(args.directory)
    else:
        print(json.dumps(grade(args.directory),indent=2))
