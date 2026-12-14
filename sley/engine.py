"""Bounded request validation, physical results and complete in-memory exports."""
import csv
import hashlib
import html
import io
import json
from pathlib import Path
import zipfile

from .solver import duplicate_guard, validate, fixed_assignments
from .wif import import_wif, adapt, export_wif, scalar, rows

MAX_BODY = 16 * 1024 * 1024  # Includes a 7 MiB project string escaped inside JSON.
MAX_PROJECT = 7 * 1024 * 1024
MAX_WIF = 1024 * 1024
CHECK_WORK = 500_000
_UNSET = object()


def exact_keys(value, expected, name="request"):
    if type(value) is not dict or set(value) != set(expected):
        raise ValueError(f"{name} requires exactly: {', '.join(sorted(expected))}")


def parse_json(raw):
    if type(raw) not in (str, bytes) or len(raw.encode() if isinstance(raw, str) else raw) > MAX_BODY:
        raise ValueError("JSON exceeds the 16 MiB envelope limit")
    def integer(token):
        if len(token) > 6:
            raise ValueError("JSON integer exceeds six characters")
        return int(token)
    def reject(token):
        raise ValueError("JSON numbers must be integers")
    try:
        return json.loads(raw, object_pairs_hook=duplicate_guard, parse_int=integer,
                          parse_float=reject, parse_constant=reject)
    except (RecursionError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError("invalid bounded JSON") from error


def constraints(count, pairs):
    if type(count) is not int or not 1 <= count <= 10:
        raise ValueError("physical pedal count must be from 1 to 10")
    slots = [{"id": i, "label": f"Pedal {i}"} for i in range(1, count + 1)]
    validate({"model": "rising_shed_union", "shafts": 1, "threading": [1],
              "slots": slots, "allowed_pairs": pairs, "liftplan": [[1]]})
    return slots, sorted([sorted(pair) for pair in pairs])


def prepare(wif, slot_count=_UNSET, allowed_pairs=None, fixed_tie_up=_UNSET, existing_tie_up=_UNSET):
    document = import_wif(wif)
    if len({tuple(lift) for lift in document.liftplan}) > 128:
        raise ValueError("supported limit: at most 128 distinct lift sets per draft")
    payload = {"wif": wif}
    if slot_count is not _UNSET:
        _, normalized = constraints(slot_count, allowed_pairs)
        fixed = fixed_assignments([None] * slot_count if fixed_tie_up is _UNSET else fixed_tie_up,
                                  slot_count, document.shafts)
        payload.update(slot_count=slot_count, allowed_pairs=normalized, fixed_tie_up=fixed)
        if existing_tie_up is not _UNSET:
            existing = fixed_assignments(existing_tie_up, slot_count, document.shafts)
            if any(raises is None for raises in existing):
                raise ValueError("existing tie-up requires every physical pedal, including untied pedals")
            payload["existing_tie_up"] = existing
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
    return document, payload, digest


def imported(wif):
    document, _, digest = prepare(wif)
    sections = document.sections
    table = sections.get("COLOR TABLE", {})
    if table:
        low, high = [scalar(v, 0, 65535, "Palette Range") for v in sections["COLOR PALETTE"]["RANGE"].split(",")]
        colors = {}
        for index, raw in table.items():
            channels = [scalar(v, low, high, "color channel") for v in raw.split(",")]
            colors[int(index)] = "#" + "".join(f"{((v - low) * 510 + high - low) // (2 * (high - low)):02x}" for v in channels)
    else:
        colors = {}
    def expanded(prefix, count, fallback):
        default = scalar(sections[prefix].get("COLOR", "0").split(",")[0], 0, 256, "default color")
        overrides = {scalar(k, 1, count, "color index"): scalar(v, 1, 256, "color override") for k, v in sections.get(f"{prefix} COLORS", {}).items()}
        return [colors.get(overrides.get(i, default), fallback) for i in range(1, count + 1)]
    return {"digest": digest, "title": sections.get("TEXT", {}).get("TITLE", "Untitled draft"),
            "shafts": document.shafts, "ends": len(document.threading), "picks": len(document.liftplan),
            "threading": document.threading, "liftplan": document.liftplan,
            "source_tie_up": (rows(sections["TIEUP"],
                                    scalar(sections["WEAVING"]["TREADLES"], 1, 64, "source treadles"),
                                    document.shafts, "TIEUP")
                               if document.mode == "tieup_treadling" else None),
            "warp_colors": expanded("WARP", len(document.threading), "#ddd9cf"),
            "weft_colors": expanded("WEFT", len(document.liftplan), "#394348")}


def validate_project(raw):
    if type(raw) is not str or len(raw.encode("utf-8")) > MAX_PROJECT:
        raise ValueError("project exceeds the 7 MiB UTF-8 file limit")
    project = parse_json(raw)
    if type(project) is not dict or project.get("format") != "sley-project" or type(project.get("version")) is not int or project["version"] not in (1, 2, 3):
        raise ValueError("project requires format sley-project and version 1, 2 or 3")
    keys = {"format", "version", "wif", "slot_count", "allowed_pairs"}
    if project["version"] >= 2:
        keys.add("fixed_tie_up")
    if project["version"] == 3:
        keys.add("existing_tie_up")
    exact_keys(project, keys, "project")
    fields = {k: v for k, v in project.items() if k not in {"format", "version"}}
    if fields.get("existing_tie_up", _UNSET) is None:
        fields.pop("existing_tie_up")
    _, normalized, _ = prepare(**fields)
    if project["version"] == 3:
        return {"format": "sley-project", "version": 3, "existing_tie_up": None, **normalized}
    return {"format": "sley-project", "version": 2, **normalized}


def solve_request(payload):
    document, normalized, _ = prepare(**payload)
    slots, pairs = constraints(normalized["slot_count"], normalized["allowed_pairs"])
    comparison = ({"existing_tie_up": normalized["existing_tie_up"]}
                  if "existing_tie_up" in normalized else {})
    return adapt(document, slots, pairs, fixed_tie_up=normalized["fixed_tie_up"],
                 work_limit=CHECK_WORK, seconds=5, **comparison)


def connection_changes(existing, tie_up):
    """Exact physical edits from a declared starting setup, in pedal order."""
    edits = []
    for row in sorted(tie_up, key=lambda r: r["physical_slot"]):
        slot = row["physical_slot"]
        before = set(existing[slot - 1])
        after = set(row["raises"])
        if before != after:
            edits.append({"physical_slot": slot, "remove": sorted(before - after),
                          "add": sorted(after - before)})
    return edits


def public_result(result):
    response = {k: result[k] for k in ("status", "work", "work_limit", "elapsed_seconds")}
    response["declared_fixed_tie_up"] = result["declared_fixed_tie_up"]
    if "optimality" in result:
        response.update({k: result[k] for k in
                         ("optimality", "objective", "initial_objective", "objective_lower_bound")
                         if k in result})
    if result["status"] == "feasible":
        if "declared_existing_tie_up" in result:
            response["connection_changes"] = connection_changes(result["declared_existing_tie_up"], result["tie_up"])
        response["tie_up"] = [{"physical_slot": row["physical_slot"], "raises": row["raises"]} for row in result["tie_up"]]
        response["picks"] = [{k: row[k] for k in ("pick", "physical_slots", "raised_shafts")} for row in result["picks"]]
    return response


def export_bundle(payload, result):
    document, normalized, _ = prepare(**payload)
    if result["status"] != "feasible" or result["declared_allowed_pairs"] != normalized["allowed_pairs"]:
        raise ValueError("export requires the completed current feasible plan")
    if result.get("declared_fixed_tie_up") != normalized["fixed_tie_up"]:
        raise ValueError("fixed pedal assignments changed")
    existing = normalized.get("existing_tie_up")
    if result.get("declared_existing_tie_up") != existing:
        raise ValueError("existing pedal setup changed")
    count = normalized["slot_count"]
    rows_by_slot = {}
    for row in result["tie_up"]:
        slot = row["physical_slot"]
        if type(slot) is not int or not 1 <= slot <= count or slot in rows_by_slot:
            raise ValueError("plan must retain unique declared physical pedal positions")
        rows_by_slot[slot] = row
    if set(rows_by_slot) != set(range(1, count + 1)):
        raise ValueError("physical slot count changed")
    for slot, fixed in enumerate(normalized["fixed_tie_up"], 1):
        if fixed is not None and rows_by_slot[slot]["raises"] != fixed:
            raise ValueError("plan changed an exact fixed pedal assignment")
    wif = export_wif(document, result)
    actions = io.StringIO(newline="")
    writer = csv.writer(actions)
    writer.writerow(["pick", "raised_shafts", "physical_slots"])
    for row in result["picks"]:
        writer.writerow([row["pick"], " ".join(map(str, row["raised_shafts"])), " ".join(map(str, row["physical_slots"]))])
    title = html.escape(document.sections.get("TEXT", {}).get("TITLE", "Untitled draft"))
    sheet = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · Sley</title>
<style>
body {{font:16px/1.45 system-ui,sans-serif;max-width:50rem;margin:auto;padding:1rem;color:#292d24;overflow-wrap:anywhere}}
h1,h2 {{line-height:1.2;color:#315942;break-after:avoid}}
h1 {{font:600 1.6rem Georgia,serif}} h2 {{font-size:1.2rem;margin-top:1.75rem}}
table {{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}}
th,td {{padding:.5rem;border-bottom:1px solid #b9c3b2;text-align:left}}
thead th {{border-block:2px solid #315942}}
@media print {{body {{font-size:10pt;padding:0}} td,th {{padding:.25rem}} tr {{break-inside:avoid}}}}
</style><main><h1>{title}</h1>
<p>WIF treadle numbers equal physical pedal positions. Fixed assignments remain exact, including pedals that are never pressed.</p>
"""

    def table(heading, headers, values):
        labels = "".join(f'<th scope="col">{h}</th>' for h in headers)
        cells = "".join("<tr>" + "".join(f"<td>{html.escape(str(cell))}</td>" for cell in row)
                        + "</tr>" for row in values)
        return f"<h2>{heading}</h2><table><thead><tr>{labels}</tr></thead><tbody>{cells}</tbody></table>"

    def numbers(items, empty="None"):
        return ", ".join(map(str, items)) or empty

    if existing is not None:
        changes = connection_changes(existing, result["tie_up"])
        edits = sum(len(row["remove"]) + len(row["add"]) for row in changes)
        paired = sum(len(row["physical_slots"]) == 2 for row in result["picks"])
        if [edits, paired] != result.get("objective"):
            raise ValueError("comparison objective disagrees with physical plan")
        proof = result.get("optimality")
        if proof == "proven":
            status = "Optimality proven for the declared setup and constraints."
        elif proof == "not proven; budget exhausted":
            status = "Optimality unproven. The search budget ended with this feasible plan."
        else:
            raise ValueError("missing or unrecognized comparison status")
        sheet += (f"<p><strong>{status}</strong> {edits} connection change{'s' if edits != 1 else ''}"
                  f" · {paired} paired pick{'s' if paired != 1 else ''}.</p>")
        if changes:
            sheet += table("Changes from the declared setup", ["Pedal", "Remove shafts", "Add shafts"],
                           ((e["physical_slot"], numbers(e["remove"]), numbers(e["add"])) for e in changes))
        else:
            sheet += "<p>No connection changes from the declared setup.</p>"
    sheet += table("Tie-up", ["Physical pedal", "Raised shafts"],
                   ((i, numbers(row["raises"], "Untied")) for i, row in sorted(rows_by_slot.items())))
    sheet += table("Pressing sequence", ["Pick", "Physical pedals", "Raised shafts"],
                   ((row["pick"], numbers(row["physical_slots"], "No press"), numbers(row["raised_shafts"]))
                    for row in result["picks"]))
    sheet += "</main></html>"
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("adapted.wif", wif)
        archive.writestr("actions.csv", actions.getvalue())
        archive.writestr("tie-up.html", sheet)
    return output.getvalue()


def fixed_pedals_example():
    source = Path(__file__).with_name("examples") / "fixed-pedals.sley.json"
    return validate_project(source.read_text(encoding="utf-8"))


def example():
    return {"wif": (Path(__file__).with_name("examples") / "eight-shaft.wif").read_text(),
            "slot_count": 8, "allowed_pairs": [[i, j] for i in range(1, 5) for j in range(5, 9)]}
