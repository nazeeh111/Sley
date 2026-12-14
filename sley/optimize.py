"""Bounded exact lexicographic search over physical shaft-pedal connections."""
import time

from .solver import (LimitReached, Meter, actions, attach_plan, fixed_assignments,
                     numbers, shaft_set, solve, validate)


def bounded_domains(old, locks, degrees, weights, shafts, meter):
    """Discard effects that cannot supply enough distinct shaft/lift incidences."""
    targets = set(weights) - {0}
    demand = sum(target.bit_count() for target in targets)
    # A pedal can supply itself and at most one different lift per legal
    # partner. All lifts using its effect must contain that effect.
    strict = {}
    for mask in range(1 << shafts):
        meter.charge()
        strict[mask] = sum(mask != t and mask & t == mask for t in targets)

    def capacity(effect, degree):
        return effect.bit_count() * ((effect in targets) + min(degree, strict[effect]))

    domains, maxima = [], []
    for current, lock, degree in zip(old, locks, degrees):
        meter.charge()
        # An unused free pedal is cheapest unchanged, even when its effect
        # occurs nowhere in the draft. Fixed effects are never substituted.
        effects = [lock] if lock is not None else [
            v for v in strict if v == current or capacity(v, degree)
        ]
        maxima.append(max(capacity(v, degree) for v in effects))
        domains.append(effects)
    slack = sum(maxima) - demand
    for i, domain in enumerate(domains):
        floor = maxima[i] - slack
        keep = [v for v in domain if capacity(v, degrees[i]) >= floor]
        domains[i] = sorted(keep, key=lambda v: ((v ^ old[i]).bit_count(), v))
    singles = set().union(*domains)
    forced_pairs = sum(weights[t] for t in targets - singles)
    return domains, forced_pairs


def optimize(project, existing_tie_up, *, pick_weights=None, work_limit=500_000, seconds=5):
    """Minimize connection edits first, then pair presses over all occurrences.

    The full mask space is considered, including unused old connections.
    Only proven-impossible or dominated choices are pruned.
    """
    masks, pairs = validate(project)
    count, shafts = len(project["slots"]), project["shafts"]
    existing = fixed_assignments(existing_tie_up, count, shafts)
    if any(row is None for row in existing):
        raise ValueError("existing_tie_up must declare every pedal; use [] for untied")
    old = tuple(shaft_set(row, shafts, "existing pedal") for row in existing)
    fixed = fixed_assignments(project.get("fixed_tie_up", [None] * count), count, shafts)
    locks = tuple(None if row is None else shaft_set(row, shafts, "fixed pedal") for row in fixed)
    weights = [1] * len(masks) if pick_weights is None else pick_weights
    if type(weights) is not list or len(weights) != len(masks) or any(type(w) is not int or not 1 <= w <= 4096 for w in weights) or sum(weights) > 4096:
        raise ValueError("pick_weights must contain positive occurrence counts totaling at most 4096")
    meter = Meter(work_limit, seconds)
    weights_by_mask = {}
    for mask, weight in zip(masks, weights):
        weights_by_mask[mask] = weights_by_mask.get(mask, 0) + weight

    def score(state):
        pair_count = 0
        for target, weight in weights_by_mask.items():
            pressed = actions(state, target, pairs)
            if pressed is None:
                return None
            pair_count += weight * (len(pressed) == 2)
        return sum((a ^ b).bit_count() for a, b in zip(state, old)), pair_count

    matches_locks = all(v is None or v == old[i] for i, v in enumerate(locks))
    best = score(old) if matches_locks else None
    incumbent = old if best is not None else None
    # Seed with the existing fast feasibility solver. Its complete search remains
    # authoritative for infeasibility; an interrupted optimization never is.
    if incumbent is None:
        seed = solve(project, work_limit=work_limit, seconds=seconds)
        meter.work = seed["work"]
        if seed["status"] == "feasible":
            incumbent = tuple(shaft_set(row["raises"], shafts, "solution") for row in seed["tie_up"])
            best = score(incumbent)
        elif seed["status"] == "infeasible":
            seed.update(optimality="infeasible", objective=None)
            return seed
    baseline = best
    initial_state = incumbent
    states = 0
    complete = False
    degrees = [0] * count
    for i, j in pairs:
        degrees[i] += 1
        degrees[j] += 1
    bound = [sum((v ^ old[i]).bit_count() for i, v in enumerate(locks) if v is not None), 0]

    targets = set(masks) - {0}

    def visit(prefix, edits, covered):
        nonlocal incumbent, best, states
        meter.charge()
        states += 1
        i = len(prefix)
        # Each remaining single action and each not-yet-fixed pair can
        # supply at most one additional distinct lift.
        if len(covered) + remaining_actions[i] < len(targets):
            return
        if best is not None and (edits + minimum_tail[i], forced_pairs) >= best:
            return
        if i == count:
            candidate = score(prefix)
            if candidate is not None and (best is None or candidate < best):
                incumbent, best = prefix, candidate
            return
        for value in domains[i]:
            cost = edits + (value ^ old[i]).bit_count()
            if cost + minimum_tail[i + 1] > ceiling:
                break
            if best is not None and (cost + minimum_tail[i + 1], forced_pairs) >= best:
                break
            newly_fixed = {value, *(value | prefix[j] for j in partners[i])}
            visit((*prefix, value), cost, covered | (newly_fixed & targets))

    try:
        domains, forced_pairs = bounded_domains(old, locks, degrees, weights_by_mask, shafts, meter)
        partners = [[a for a, b in pairs if b == i] for i in range(count)]
        minimum_tail = [0] * (count + 1)
        remaining_actions = [0] * (count + 1)
        for i in range(count - 1, -1, -1):
            minimum_tail[i] = minimum_tail[i + 1] + (domains[i][0] ^ old[i]).bit_count()
            single = not targets.isdisjoint(domains[i])
            remaining_actions[i] = remaining_actions[i + 1] + len(partners[i]) + single
        bound = [minimum_tail[0], forced_pairs]
        # Search by edit budget before considering more distant setups.
        # Exhausting a budget proves no solution below the next one.
        for ceiling in range(minimum_tail[0], (best[0] if best else count * shafts) + 1):
            bound[0] = ceiling
            visit((), 0, set())
            if best is not None and best[0] <= ceiling:
                complete = True
                break
    except LimitReached:
        pass
    report = {"status": "feasible" if incumbent is not None else "unknown", "work": meter.work,
              "work_limit": meter.limit, "elapsed_seconds": time.monotonic() - meter.started,
              "search_states": states, "unique_lifts": len(set(masks)),
              "candidate_effects": 1 << shafts, "semantics": "rising_shed_union",
              "declared_fixed_tie_up": fixed, "declared_existing_tie_up": existing,
              "optimality": "proven" if complete else "not proven; budget exhausted",
              "objective_order": ["connection_changes", "paired_pick_occurrences"],
              "objective": list(best) if best is not None else None,
              "initial_objective": list(baseline) if baseline is not None else None,
              "objective_lower_bound": bound,
              "source_pick_occurrences": sum(weights)}
    if incumbent is None:
        return report
    report["initial_tie_up"] = [numbers(effect) for effect in initial_state]
    return attach_plan(project, report, incumbent, masks, pairs)
