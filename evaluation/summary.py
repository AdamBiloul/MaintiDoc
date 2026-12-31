"""Rassemble les résultats complets d'une campagne, sans inclure les jetons."""

import csv
import json
import math
from pathlib import Path
from statistics import mean, median

source = Path("data/evaluation")
out = Path("evaluation/resultats")
out.mkdir(exist_ok=True)


def read(name):
    return json.loads((source / (name + ".json")).read_text())


def timing(rows):
    times = sorted(x["seconds"] for x in rows)
    return {
        "n": len(rows),
        "passed": sum(r["passed"] for r in rows),
        "mean_s": round(mean(times), 2),
        "median_s": round(median(times), 2),
        "p95_s": times[math.ceil(0.95 * len(times)) - 1],
        "max_s": max(times),
    }


live = [
    json.loads(line) for line in (source / "md100-live.jsonl").read_text().splitlines()
]
rank, api, components, samples = map(
    read, ("ranking", "api_checks", "components", "resources")
)
assert list(map(len, (live, rank, api, components))) == [36, 49, 26, 39]
assert len({row["id"] for rows in [live, rank, api, components] for row in rows}) == 150
duration = samples[-1][0] - samples[0][0]
assert len(samples) > 10 and duration >= sum(r["seconds"] for r in live) - 1
cpu = (samples[-1][1] - samples[0][1]) / 1e6 / duration
peak = max(x[2] for x in samples) / 2**30
summary = {
    "total": 150,
    "live": timing(live),
    "by_group": {},
    "ranking": {},
    "http_200": sum(r.get("http") == 200 for r in live),
    "retries": sum(r.get("retries", 0) for r in live),
    "citations": sum(r.get("citations", 0) for r in live),
    "verified": sum(r.get("verified", 0) for r in live),
    "controls": {
        "api": sum(x["passed"] for x in api),
        "components": sum(x["passed"] for x in components),
    },
    "resources": {
        "samples": len(samples),
        "elapsed_s": round(duration, 2),
        "cpu_cores_mean": round(cpu, 2),
        "peak_memory_gib": round(peak, 2),
    },
    "failed": [r["id"] for r in live + api + components if not r["passed"]],
}
for group in dict.fromkeys(x["id"].split("-")[0] for x in live):
    summary["by_group"][group] = timing(
        [x for x in live if x["id"].startswith(group + "-")]
    )
for split in ("dev", "test"):
    rows = [x for x in rank if x["split"] == split]
    summary["ranking"][split] = dict(
        n=len(rows),
        top1=sum(x["first_relevant"] == 1 for x in rows),
        **{k: round(mean(x[k] for x in rows), 4) for k in ("ndcg@5", "mrr@10")},
    )
for name, rows in [("md100", live), ("voron", rank), ("controles", api + components)]:
    with (out / (name + ".csv")).open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(
            f, fieldnames=list(dict.fromkeys(k for r in rows for k in r))
        )
        writer.writeheader()
        writer.writerows(rows)
with (out / "ressources.csv").open("w", newline="") as f:
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(["elapsed_s", "cpu_seconds", "memory_bytes"])
    for t, cpu_us, mem in samples:
        writer.writerow(
            [round(t - samples[0][0], 3), (cpu_us - samples[0][1]) / 1e6, mem]
        )
text = json.dumps(summary, ensure_ascii=False, indent=2)
(out / "synthese.json").write_text(text + "\n")
print(text)
