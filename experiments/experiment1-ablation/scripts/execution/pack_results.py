"""Package only this experiment's evidence; credentials are outside the scope."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import tarfile

from common import ARMS, SEEDS, read, sha, utc, write


def pack(root, output, *, interim=False, failed_evidence=False):
    status = read(root / "status.json")
    if interim and failed_evidence:
        raise ValueError("Interim results and failed evidence are separate archive modes")
    if failed_evidence:
        from status import live
        if status["status"] not in ("failed_preserved", "completed_with_failures") or live(status.get("PID")):
            raise ValueError("Failed evidence requires an exited terminal coordinator")
    selected = []
    for seed in SEEDS:
        path = root / f"s{seed}/result.json"
        if not path.exists():
            continue
        state = read(path)
        if failed_evidence or state["status"] == "completed":
            if state["status"] == "completed" and set(state["arms"]) != set(ARMS):
                raise ValueError("A claimed completed seed is missing an arm")
            if failed_evidence and state["status"] == "running":
                raise ValueError("A seed is still running")
            selected.append(seed)
    if not interim and not failed_evidence and (status["status"] != "completed" or len(selected) != 30):
        raise ValueError("Final packaging requires all thirty complete seeds")
    if not selected:
        raise ValueError("No eligible seed evidence to package")
    if output.exists():
        raise FileExistsError("Evidence archives must not be overwritten")
    members = [root / name for name in ("protocol.json", "base-config.json", "status.json",
                                        "execution-code", "preflight")]
    members += [root / f"s{seed}" for seed in selected]
    if not interim:
        members += [p for p in (root / "coordinator.log", root / "analysis") if p.exists()]
        members += [p for p in (root / f"s{seed}.log" for seed in selected) if p.exists()]
    for version in ("recovery-v1", "recovery-v2", "recovery-v3"):
        if (root / version).exists():
            members.append(root / version)
    if failed_evidence and (root / "STOP.json").exists():
        members.append(root / "STOP.json")
    for path in members:
        if not path.resolve().is_relative_to(root.resolve()):
            raise ValueError("Evidence path escapes the experiment")
    with tarfile.open(output, "x:gz", compresslevel=5) as archive:
        for path in members:
            archive.add(path, arcname=root.name + "/" + path.relative_to(root).as_posix(), recursive=True)
    manifest = {"created_utc": utc(), "interim": interim, "failed_evidence": failed_evidence,
                "campaign_status": status["status"], "seeds": selected,
                "archive": output.name, "sha256": sha(output), "bytes": output.stat().st_size,
                "protocol_sha256": sha(root / "protocol.json"),
                "scope": "Only this formal experiment; no private directory or credential file"}
    write(output.with_suffix(output.suffix + ".manifest.json"), manifest)
    print(json.dumps(manifest), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--interim", action="store_true")
    mode.add_argument("--failed-evidence", action="store_true")
    args = parser.parse_args()
    pack(args.root.resolve(), args.output.resolve(), interim=args.interim,
         failed_evidence=args.failed_evidence)
