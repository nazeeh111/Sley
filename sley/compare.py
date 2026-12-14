"""Explicit compare, choose and WIF export for change-aware adaptation."""
import argparse
import json
import os
import tempfile
from pathlib import Path

from .engine import (MAX_BODY, MAX_PROJECT, MAX_WIF, connection_changes, constraints,
                     parse_json, validate_project)
from .wif import adapt, export_wif, import_wif


def read_bounded(path, limit, name):
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{name} exceeds the {limit}-byte input limit")
    return data


def publish_new(path, text):
    """Close a complete owned sibling before exclusively publishing its inode."""
    descriptor, temporary = tempfile.mkstemp(prefix=".sley-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        # Hard-link creation is atomic and refuses an existing destination,
        # including a destination created after staging began.
        os.link(temporary, path)
    finally:
        os.unlink(temporary)


def print_comparison(result, choice, selected=None):
    changes = (connection_changes(result["declared_existing_tie_up"], selected["tie_up"])
               if selected is not None else None)
    print(json.dumps({"selected": choice, "selected_changes": changes, "comparison": result,
                      "selected_objective": result.get("initial_objective") if choice == "initial" else result.get("objective")}, indent=2))


def main(argv=None):
    parser = argparse.ArgumentParser(prog=f"{argparse.ArgumentParser().prog} compare", description=__doc__)
    parser.add_argument("source", type=Path, help="saved project with an existing setup, or a WIF with constraints")
    parser.add_argument("constraints", type=Path, nargs="?", help="JSON: slot_count, allowed_pairs, existing_tie_up; optional fixed_tie_up")
    parser.add_argument("--work-limit", type=int, default=500_000)
    parser.add_argument("--seconds", type=float, default=5)
    parser.add_argument("--choose", choices=("initial", "optimized"), default="optimized")
    parser.add_argument("--export", type=Path, help="write selected WIF to a new file")
    args = parser.parse_args(argv)
    try:
        if args.constraints is None:
            project = read_bounded(args.source, MAX_PROJECT, "project").decode("utf-8-sig")
            if project.lstrip().upper().startswith("[WIF]"):
                raise ValueError("supply a constraints JSON file after the WIF, or pass a saved project")
            config = validate_project(project)
            if config.get("existing_tie_up") is None:
                raise ValueError("declare the existing setup in Sley, then save a version 3 project")
            source = config["wif"]
        else:
            config = parse_json(read_bounded(args.constraints, MAX_BODY, "constraints JSON"))
            required = {"slot_count", "allowed_pairs", "existing_tie_up"}
            if type(config) is not dict or set(config) not in (required, required | {"fixed_tie_up"}):
                raise ValueError("constraints require slot_count, allowed_pairs, existing_tie_up; optional fixed_tie_up")
            source = read_bounded(args.source, MAX_WIF, "WIF").decode("utf-8")
        slots, pairs = constraints(config["slot_count"], config["allowed_pairs"])
        document = import_wif(source)
        result = adapt(document, slots, pairs, fixed_tie_up=config.get("fixed_tie_up"),
                       existing_tie_up=config["existing_tie_up"], work_limit=args.work_limit, seconds=args.seconds)
        if result["status"] != "feasible":
            print_comparison(result, args.choose)
            return 2
        selected = result
        if args.choose == "initial":
            if result.get("initial_tie_up") is None:
                raise ValueError("no verified initial incumbent available")
            selected = adapt(document, slots, pairs, fixed_tie_up=result["initial_tie_up"], seconds=5)
        if selected["status"] != "feasible":
            raise ValueError("could not recheck the selected initial setup")
        if args.export:
            output = export_wif(document, selected)
            publish_new(args.export, output)
        print_comparison(result, args.choose, selected)
        return 0
    except (OSError, ValueError, UnicodeError) as error:
        parser.exit(1, f"sley compare: {error}\n")
