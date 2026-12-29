# SPDX-License-Identifier: MIT
"""Offline consequences of individual Android requests. No HAL or disk operations.

Use summaries only. The first value in each column is the boot partition.
Only that value participates in the ABL decision. This cannot predict whether
an Android process will make a request or whether the device will accept it.
"""
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from slot_state import Outcome, decision, successful


def require(value, reason):
    if not value:
        raise ValueError(reason)


def summarize(cells, target, operation):
    require(set(cells) == {"a", "b"} and target in cells, "target")
    for column in cells.values():
        require(len(column) == 31 and all(type(x) is int and 0 <= x <= 255 for x in column),
                "incomplete or malformed attribute column")
    require(operation in ("confirm", "unbootable"), "unsupported request")
    # Return only counts and the next decision, never a modified table.
    mask = 64 if operation == "confirm" else 128
    changed = sum(not (value & mask) for value in cells[target])
    a, b = (cells[s][0] | (mask if s == target else 0) for s in ("a", "b"))
    state, retries = decision(b, a, skip_decrement=False)
    return changed, state, retries


def inspect(data):
    cells = data["cells"]
    require(set(cells) == {"a", "b"} and all(cells.values()), "columns")
    require((cells["a"][0], cells["b"][0]) == (0x72, 0x67), "different boot pair")
    for slot in ("a", "b"):
        delta, action, left = summarize(cells, slot, "confirm")
        require((delta, action, left) == (0, Outcome.CONFIRMED, 4), "different confirmation profile")
        print(f"confirmation {slot} changed_entries_per_table_set={delta} table_commit_possible=yes")
    require(all(successful(cells[k][0]) for k in cells), "not confirmed")
    mounts = data["mount"]
    require(len(mounts) == 9 and "menu" in mounts, "mapping sample")
    consistent = set()
    for name, row in mounts.items():
        f, g, c = row["logical"], row["firmware"], row["current"]
        require(all(s in ("a", "b") for s in (f, g, c)), "unknown slot")
        require(int(row["mismatch"]) == int(not (f == g == c)), "mount summary")
        if f == g == c == "a" and row["coherent"] == 1 and row["missing"] == 0:
            consistent.add(name)
    require(consistent == {"a", "a-agree", "menu"}, "different A mapping paths")
    print("A coverage and agreement", sorted(consistent), "of", len(mounts))
    clean = data["checkpoints"]["clean"]
    require(clean == dict(need=0, rollback=0, counter_write=0, mark_if_committed=0)
            and data["snapshots"]["missing"] == dict(snapshots=0, rollback_marker=0),
            "baseline update or checkpoint activity")
    require(data["checkpoints"]["retry-two"]["mark_if_committed"] == 1 and
            data["snapshots"]["source"]["rollback_marker"] == 1, "missing adverse controls")
    print("clean checkpoint and missing snapshot marker, no request in sampled branches")
    count = 0
    for current in ("a", "b"):
        rows = data["cleanup"][current]
        require(len(rows) == 12 and rows["absent"] == "-", "cleanup cases")
        for state, target in rows.items():
            if state != "merge-completed":
                require(target == "-", "unexpected unbootable request")
                continue
            require(target == ("b" if current == "a" else "a"), "unexpected target")
            changed, action, left = summarize(cells, target, "unbootable")
            require(changed == (1 if target == "b" else 27) and
                    action == (Outcome.ALTERNATE if target == "b" else Outcome.CONFIRMED),
                    "unexpected B outcome")
            print(f"conditional merge current={current} other={target} changed_entries_per_table_set={changed} "
                  f"B_decision={action.name} retries={left}")
            count += 1
    require(count == 2, "missing merge controls")
    print("No Android launch decision. Results are conditional on observed inputs and modeled calls.")


if __name__ == "__main__":
    inspect(json.load(sys.stdin))
