"""Frozen study definitions and file helpers; no scientific imports or networking."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import random
import uuid

TOOLS = Path(__file__).resolve().parent
PROJECT = Path("/home/wang/kitty/LLMBO_Para")
WORKSPACE = TOOLS.parents[1] if os.name == "nt" else PROJECT / "workspace"
SOURCE = WORKSPACE / ("LLMBO_Para_latest_20261111/restored_experiments/runs/f1101/"
                      "s872104-A00/20261101T055556Z_8d2778e12d1d_bfe03b33/source")
PARENT = WORKSPACE / "reproduction_20261114/region_gated_pilot_20261116/e2/selected-experiment-config.json"
TEMPLATE = SOURCE.parents[2] / "template.json"
SOURCE_INDEX = WORKSPACE / "reproduction_20261114/historical_source_verification.json"
ARMS = ("A00", "A10", "A01", "A11")
POOL = {"A00": "numeric", "A10": "llm_v3", "A01": "numeric", "A11": "llm_v3"}
RATES = ("0.5C", "1C", "2C")
ROUNDS = 50
TIMEOUT = 180
PHASE_TIMEOUT = 10800
MAIN_BUDGET = 198
SEED_GENERATOR = 20261120
SEEDS = tuple(random.Random(SEED_GENERATOR).sample(range(100000, 999999), 30))
EXCLUDED_PILOT_SEEDS = (872104, 195447, 221402, 513225, 162634)
SCIENTIFIC_PLAN = WORKSPACE / "LLMBO_Para_latest_20261111/docs/proposals/electrothermal-experiment-plan-2026-11-06.md"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False,
                                     separators=(",", ":")).encode()).hexdigest()


def utc():
    return datetime.now(timezone.utc).isoformat()


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    with tmp.open("x", encoding="utf8") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, path)


def append(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf8") as stream:
        stream.write(json.dumps(value, allow_nan=False, separators=(",", ":")) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def code_hashes():
    return {name: sha(TOOLS / name) for name in ("common.py", "worker.py", "run.py")}


def verify_source():
    pins = read(SOURCE_INDEX)["files"]
    if len(pins) != 107 or any(sha(SOURCE / p["path"]) != p["sha256"] for p in pins):
        raise RuntimeError("Pinned f1101 scientific source differs")
    return {p["path"]: p["sha256"] for p in pins}


def verify(root):
    p = read(root / "protocol.json")
    if (p["source_hashes"] != verify_source() or p["tool_hashes"] != code_hashes()
            or p["parent_sha256"] != sha(PARENT) or p["template_sha256"] != sha(TEMPLATE)
            or p["base_config_sha256"] != sha(root / "base-config.json")
            or p["plan_sha256"] != sha(SCIENTIFIC_PLAN)):
        raise RuntimeError("Frozen scientific inputs or study tools changed")
    if p["seeds"] != list(SEEDS) or p["arms"] != list(ARMS) or p["fit_rates"] != list(RATES):
        raise RuntimeError("Frozen task definitions differ")
    return p


def base_configuration(credential):
    cfg = deepcopy(read(PARENT))
    cfg["cell_id"] = "formal_30_seed_60s_three_rates_synthetic"
    cfg["fit_rates"] = list(RATES)
    cfg["conditions_by_rate"] = {r: cfg["conditions_by_rate"][r] for r in RATES}
    cfg["data"]["by_rate"] = {r: cfg["data"]["by_rate"][r] for r in RATES}
    for rate, case in cfg["data"]["by_rate"].items():
        case["source_id"] = f"formal-20261120:60s:{rate}"
        for name in ("voltage", "cell_temperature_k"):
            series = case[name]
            pairs = [(t, v) for t, v in zip(series["time_s"], series["values"]) if 0 <= t <= 60]
            series["time_s"], series["values"] = map(list, zip(*pairs))
            series["provenance"]["window_prefix_s"] = 60
            if (series["time_s"] != list(range(0, 61, 10))
                    or not all(map(math.isfinite, series["values"]))
                    or series["provenance"]["kind"] != "real_DFN_synthetic_generation"):
                raise ValueError("Incomplete synthetic observation grid")
        for name in ("current_a", "ambient_temperature_k"):
            series = case[name]
            if len(series["values"]) != 2 or series["values"][0] != series["values"][1]:
                raise ValueError("Expected a constant input profile")
            series["time_s"] = [0, 60]
        if case["current_a"]["values"] != [{"0.5C": 2.5, "1C": 5., "2C": 10.}[rate]] * 2:
            raise ValueError("C-rate input differs")
    template = read(TEMPLATE)
    cfg["optimization"] = deepcopy(template["optimization"])
    cfg["optimization"].pop("initial_plan", None)
    cfg["llm"] = deepcopy(template["llm"])
    base = credential["url"].rstrip("/").removesuffix("/v1")
    cfg["llm"].update(enabled=False, endpoint=base + "/v1/chat/completions",
                      model=credential["model"], timeout_s=float(TIMEOUT),
                      warmstart_preheader_tls_eof_continue=False)
    cfg["llm"]["task_options"]["region_preference_electrothermal"]["timeout_s"] = float(TIMEOUT)
    cfg["budgets"] = {"max_solver_calls": 0, "max_llm_requests": 0, "wall_clock_s": float(PHASE_TIMEOUT)}
    return cfg


def arm_order(seed):
    values = list(ARMS)
    random.Random(seed ^ 0x4C4C4D).shuffle(values)
    return values


def phase_limits(seed, software=False, rounds=ROUNDS):
    n = 0 if software else len(RATES)
    return {
        "numeric": {"DFN": 64 * n, "API": 0},
        "llm_v3": {"DFN": 64 * n, "API": 0 if software else 3},
        **{a: {"DFN": rounds * n, "API": 0 if software or a in ("A00", "A10") else rounds}
           for a in arm_order(seed)},
    }
