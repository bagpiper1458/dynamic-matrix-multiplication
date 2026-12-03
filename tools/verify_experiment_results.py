"""Verify the published experiment evidence, without rerunning timing workloads.

The saved manifests hash exact bytes. Git attributes preserve result files and
the recorded CRLF fixture checkout on every CI platform.
"""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def verify(base, hashes, snapshot_root=None):
    for name, expected in hashes.items():
        path = base / name
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected and snapshot_root is not None:
            snapshot = snapshot_root / path.relative_to(ROOT)
            if snapshot.is_file():
                actual = hashlib.sha256(snapshot.read_bytes()).hexdigest()
        if actual != expected:
            raise SystemExit(f"Evidence hash mismatch: {path.relative_to(ROOT)}")
    return len(hashes)


def main():
    count = 0
    for relative in ("experiments/shared-gh/results", "experiments/reuse-budget/results-2026-11-30"):
        folder = ROOT / relative
        metadata = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
        count += verify(ROOT, metadata["source_sha256"], folder / "source-snapshots")
        count += verify(folder, metadata["data_sha256"])
        derived = folder / "report-metadata.json"
        if derived.exists():
            report = json.loads(derived.read_text(encoding="utf-8"))
            count += verify(folder.parent, report["source_sha256"], folder / "source-snapshots")
            count += verify(folder, report["derived_sha256"])
    print(f"PASS: {count} recorded source, raw-data and report hashes match")


if __name__ == "__main__":
    main()
