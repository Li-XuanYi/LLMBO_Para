import glob
import json
import os


ROOT = "/home/wang/kitty/LLMBO_Para/experiments/02_comparison/raw/formal-comparison/main-panel-20261121"
METHODS = ["NSGA-II", "SMPSO", "GDE3", "MOEA-D", "qLogEHVI", "JES-LB", "STAGE-BO", "MOBO-OSD"]
SEEDS = ["993676", "446704", "245821"]


def emit(record):
    print(json.dumps(record, ensure_ascii=False, separators=(",", ":")), flush=True)


for method in METHODS:
    for seed in SEEDS:
        run_dir = os.path.join(ROOT, method, "s" + seed)
        paths = sorted(
            glob.glob(os.path.join(run_dir, "eval-*.json")),
            key=lambda path: int(os.path.basename(path).split("-")[1].split(".")[0]),
        )
        for filename in ("summary.json", "meta.json"):
            path = os.path.join(run_dir, filename)
            if os.path.isfile(path):
                with open(path, encoding="utf-8") as stream:
                    emit({"record": filename.removesuffix(".json"), "method": method, "seed": seed, "data": json.load(stream)})
        indices = [int(os.path.basename(path).split("-")[1].split(".")[0]) for path in paths]
        emit({"record": "run", "method": method, "seed": seed, "eval_count": len(paths), "indices": indices})
        for path in paths:
            with open(path, encoding="utf-8") as stream:
                data = json.load(stream)
            emit(
                {
                    "record": "eval",
                    "method": method,
                    "seed": seed,
                    "index": int(os.path.basename(path).split("-")[1].split(".")[0]),
                    "evaluation_id": data.get("evaluation_id"),
                    "objectives": data.get("objectives"),
                    "costs": data.get("costs"),
                    "rates": data.get("rates"),
                }
            )
