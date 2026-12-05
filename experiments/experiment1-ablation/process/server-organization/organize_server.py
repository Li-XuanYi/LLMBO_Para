"""Archive experiment 01 without changing experiment data or running workloads."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import stat
import zipfile


PROJECT = Path("/home/wang/kitty/LLMBO_Para")
EXPERIMENT = PROJECT / "experiments/01_ablation"
CAMPAIGN_NAME = "formal-30seed-60s-3rate-20261120"
ORIGINAL = PROJECT / "runs" / CAMPAIGN_NAME
CANONICAL = EXPERIMENT / "raw" / CAMPAIGN_NAME


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def guard(path):
    path = Path(path)
    resolved = path.resolve()
    if os.path.commonpath([str(PROJECT), str(resolved)]) != str(PROJECT):
        raise ValueError("Path resolves outside project: " + str(path))
    return path


def project_processes():
    found = []
    own = os.getpid()
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) == own:
            continue
        try:
            args = (entry / "cmdline").read_bytes().split(b"\0")
            exe = Path(os.fsdecode(args[0])).name if args[0] else ""
            if "python" not in exe.lower():
                continue
            cwd = (entry / "cwd").resolve()
            if (str(cwd).startswith(str(PROJECT))
                    or any(b"formal20261120" in a or CAMPAIGN_NAME.encode() in a for a in args)):
                found.append({"pid": int(entry.name), "executable": exe, "cwd": str(cwd)})
        except (OSError, ValueError):
            continue
    return found


def tree_fingerprint(root):
    digest = hashlib.sha256()
    nfiles = nlinks = nbytes = 0
    for directory, dirs, filenames in os.walk(root, followlinks=False):
        dirs.sort()
        filenames.sort()
        for name in sorted(dirs + filenames):
            path = Path(directory) / name
            info = path.lstat()
            kind = "link" if stat.S_ISLNK(info.st_mode) else (
                "dir" if stat.S_ISDIR(info.st_mode) else "file"
            )
            link_target = os.readlink(path) if kind == "link" else None
            if kind == "link":
                guard(path)
                nlinks += 1
            elif kind == "file":
                nfiles += 1
                nbytes += info.st_size
            record = [
                str(path.relative_to(root)), kind, info.st_size, info.st_mtime_ns,
                info.st_ino, info.st_dev, link_target,
            ]
            digest.update((json.dumps(record, separators=(",", ":")) + "\n").encode())
    return {
        "sha256_of_relative_paths_inodes_sizes_mtimes": digest.hexdigest(),
        "files": nfiles, "symlinks": nlinks, "total_regular_file_bytes": nbytes,
    }


def write_new(path, value):
    guard(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--payload", type=Path, required=True)
    parser.add_argument("--expected-sha256", required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if Path("/home/wang/kitty").resolve() != Path("/home/wang/kitty"):
        raise ValueError("Kitty boundary resolves elsewhere.")
    if PROJECT.resolve() != PROJECT:
        raise ValueError("Project boundary resolves elsewhere.")
    guard(args.payload)
    guard(EXPERIMENT)
    guard(ORIGINAL)
    if EXPERIMENT.exists() or EXPERIMENT.is_symlink():
        raise ValueError("Experiment destination already exists.")
    if not ORIGINAL.is_dir() or ORIGINAL.is_symlink():
        raise ValueError("Expected the original physical campaign directory.")
    if sha(args.payload) != args.expected_sha256:
        raise ValueError("Payload SHA-256 mismatch.")
    active = project_processes()
    if active:
        raise RuntimeError("Project Python processes are active: " + json.dumps(active))
    raw_summary = json.loads(
        (ORIGINAL / "analysis-final-20261121/summary.json").read_text(encoding="utf-8")
    )
    if raw_summary.get("status") != "complete" or raw_summary.get("n_complete_four_arm_seeds") != 30:
        raise ValueError("Original campaign is not a complete 30-seed campaign.")
    with zipfile.ZipFile(args.payload) as archive:
        payload_manifest = json.loads(archive.read("provenance/payload_manifest.json"))
        planned_files = {entry["path"] for entry in payload_manifest["files"]}
        if set(archive.namelist()) != planned_files | {"provenance/payload_manifest.json"}:
            raise ValueError("Unexpected archive contents.")
        for item in payload_manifest["files"]:
            relative = Path(item["path"])
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError("Unsafe payload path.")
            guard(EXPERIMENT / relative)
            blob = archive.read(item["path"])
            if len(blob) != item["bytes"] or hashlib.sha256(blob).hexdigest() != item["sha256"]:
                raise ValueError("Payload file differs: " + item["path"])
        config = json.loads(archive.read("experiment.json"))
    raw_seeds = set(raw_summary.get("seeds", []))
    # Directory names are stable evidence even when the historical summary omits a seed list.
    raw_seeds.update(int(p.name[1:]) for p in ORIGINAL.iterdir()
                     if p.is_dir() and p.name.startswith("s") and p.name[1:].isdigit())
    if not set(config["selected_seed_order"]).issubset(raw_seeds):
        raise ValueError("A selected seed is absent from the original campaign.")
    top_bundles = sorted(
        p for p in (PROJECT / "runs").iterdir()
        if p.is_file() and not p.is_symlink() and p.name.startswith("formal-30seed-")
        and (p.name.endswith(".tar.gz") or p.name.endswith(".tar.gz.manifest.json"))
    )
    for path in top_bundles:
        guard(path)
        guard(EXPERIMENT / "archives" / path.name)
    links = {
        "config/protocol.json": CANONICAL / "protocol.json",
        "config/base-config.json": CANONICAL / "base-config.json",
        "analysis/original_30_seeds": CANONICAL / "analysis-final-20261121",
        "scripts/execution": PROJECT / "tools/formal20261120",
    }
    for name, target in links.items():
        guard(EXPERIMENT / name)
        guard(target)
    for base in [PROJECT / "experiments", EXPERIMENT / "raw", EXPERIMENT / "archives"]:
        guard(base)
    print(json.dumps({
        "mode": "execute" if args.execute else "preflight",
        "destination": str(EXPERIMENT),
        "source_campaign": str(ORIGINAL),
        "canonical_campaign": str(CANONICAL),
        "payload_files": len(payload_manifest["files"]) + 1,
        "top_level_bundles_to_relocate": [p.name for p in top_bundles],
        "original_seed_count": 30, "selected_seed_count": 12,
        "active_project_python_processes": active,
    }, indent=2), flush=True)
    if not args.execute:
        return
    os.umask(0o077)
    before = tree_fingerprint(ORIGINAL)
    critical_names = [
        "protocol.json", "base-config.json", "status.json",
        "analysis-final-20261121/summary.json",
        "analysis-final-20261121/per_seed_metrics.csv",
        "analysis-final-20261121/candidate_trajectories.csv",
        "analysis-final-20261121/paired_comparisons.csv",
    ]
    critical_hashes = {name: sha(ORIGINAL / name) for name in critical_names}
    source_inode = (ORIGINAL.stat().st_dev, ORIGINAL.stat().st_ino)
    EXPERIMENT.mkdir(parents=True)
    with zipfile.ZipFile(args.payload) as archive:
        for name in archive.namelist():
            path = guard(EXPERIMENT / name)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(archive.read(name))
    moves = []
    (EXPERIMENT / "raw").mkdir()
    ORIGINAL.rename(CANONICAL)
    try:
        ORIGINAL.symlink_to(os.path.relpath(CANONICAL, ORIGINAL.parent), target_is_directory=True)
    except Exception:
        CANONICAL.rename(ORIGINAL)
        raise
    moves.append({"original": str(ORIGINAL), "canonical": str(CANONICAL),
                  "compatibility_symlink": True})
    if (CANONICAL.stat().st_dev, CANONICAL.stat().st_ino) != source_inode:
        raise ValueError("The moved raw directory does not preserve its original inode.")
    for original in top_bundles:
        destination = EXPERIMENT / "archives" / original.name
        if destination.exists() or destination.is_symlink():
            raise ValueError("Bundle destination already exists.")
        original_hash = sha(original)
        original.rename(destination)
        try:
            original.symlink_to(os.path.relpath(destination, original.parent))
        except Exception:
            destination.rename(original)
            raise
        if sha(destination) != original_hash:
            raise ValueError("Relocated bundle hash mismatch.")
        moves.append({"original": str(original), "canonical": str(destination),
                      "sha256": original_hash, "compatibility_symlink": True})
    for relative, target in links.items():
        link = guard(EXPERIMENT / relative)
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(os.path.relpath(target, link.parent), target_is_directory=target.is_dir())
        if not link.exists() or link.resolve() != target.resolve():
            raise ValueError("Experiment link is invalid: " + relative)
    after = tree_fingerprint(CANONICAL)
    if before != after:
        raise ValueError("Raw campaign tree changed during relocation.")
    if any(sha(CANONICAL / name) != digest for name, digest in critical_hashes.items()):
        raise ValueError("A critical raw campaign file changed.")
    for item in payload_manifest["files"]:
        if sha(EXPERIMENT / item["path"]) != item["sha256"]:
            raise ValueError("Installed file hash mismatch: " + item["path"])
    if sha(EXPERIMENT / "inputs/ablation_results.docx") != config["source_word_sha256"]:
        raise ValueError("Archived authoritative Word hash mismatch.")
    record = {
        "experiment_id": "01_ablation",
        "organized_at_utc": datetime.now(timezone.utc).isoformat(),
        "project": str(PROJECT), "experiment": str(EXPERIMENT),
        "moves": moves, "original_campaign_content_unchanged": True,
        "raw_directory_inode_preserved": True, "raw_tree_before": before,
        "raw_tree_after": after, "critical_file_sha256": critical_hashes,
        "transferred_file_hashes_verified": True,
        "authoritative_word_sha256": config["source_word_sha256"],
        "selected_seeds": config["selected_seed_order"],
        "no_simulation_or_api_run": True, "no_environment_or_credentials_changed": True,
    }
    write_new(EXPERIMENT / "provenance/organization.json", record)
    index = PROJECT / "experiments/README.md"
    if index.exists():
        raise ValueError("Experiment index already exists; review it before editing.")
    index.write_text(
        "# Experiment Index\n\n"
        "| Number | Study | Directory |\n| --- | --- | --- |\n"
        "| 1 | Four-method ablation | [01_ablation](01_ablation/README.md) |\n\n"
        "Shared source snapshots, environments and private API configuration stay at "
        "project level. Experiment-specific inputs, results, figures, scripts and "
        "provenance are kept together under the numbered experiment directory.\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "status": "complete", "experiment": str(EXPERIMENT),
        "raw_files_preserved": after["files"],
        "raw_bytes_preserved": after["total_regular_file_bytes"],
        "relocated_entries": len(moves),
        "verified_payload_files": len(payload_manifest["files"]),
        "source_word_verified": True,
    }, indent=2), flush=True)


if __name__ == "__main__":
    main()
