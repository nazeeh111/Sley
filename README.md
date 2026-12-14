# Sley

**Keep the draft. Change the footwork.**

Adapt a supported weaving draft to your physical pedals, fixed tie-ups and
allowed pedal pairs. Sley finds a pressing sequence that raises exactly the
original shafts, then exports the adapted WIF, actions and printable tie-up.
It runs locally with Python's standard library and your browser.

[Run locally](#run-locally) · [Compare a saved setup](docs/change-planning.md) · [Try this worked draft](docs/presentation/README.md) ·
[Download the complete example](https://github.com/nazeeh111/Sley/raw/0d2cb6538a16779490bf943294f6b017a05997a3/docs/presentation/worked-example.zip) ·
[Supported WIF profile](docs/wif.md)

<picture>
  <source media="(max-width: 600px)" srcset="docs/presentation/pressing-sequence-mobile.png">
  <img src="docs/presentation/pressing-sequence.png" alt="Sley shows the two-end drawdown, three physical pedals and all four presses. Selected pick 3 raises shafts 1 and 2 with pedal pair 1 + 2. Pick 4 is a rest, and pedal 3 is unused." width="1060">
</picture>

In the current source, choose **Try the four-pick draft**, then **Find plan**.
Read the four presses beside the cloth and select pick 3 to locate it in the
drawdown. Pedal 3 is fixed untied, so allowing **1 + 2** makes the difference
between a checked plan and an infeasible setup in the rising-shed model.
[See the worked constraints and export readback](docs/presentation/README.md).

## Run locally

Python 3.12 or newer. Sley uses the Python standard library and a local browser; it makes no remote calls.

From a source checkout:

```sh
python -m sley
```

The [v0.2.4 release](https://github.com/nazeeh111/Sley/releases/tag/v0.2.4) is a historical snapshot and does not include the newer `compare` optimizer described below. To run its wheel, download `sley-0.2.4-py3-none-any.whl` and launch:

```sh
python -m pip install ./sley-0.2.4-py3-none-any.whl
sley
```

The launcher opens a loopback URL. Use `sley --no-browser` to print it, or `sley --port 4476` to choose a local port. Ctrl+C stops the server and any calculation process.

## Use a draft

1. Open a WIF or use a bundled draft. **Try the four-pick draft** loads the fixed pedal and pair example. **Eight-shaft example** loads the larger bank-adaptation draft. For the checked AdaCAD 5.1.5 import, use Shaft/Treadle Loom mode; see the [profile notes](docs/wif.md).
2. Set the physical pedal count and edit allowed pairs. All-pairs, single-pedal and two-bank presets are editable constraints.
3. Keep selected pedals fixed to exact shaft sets, or choose **Keep untied**. Leave spare pedals **Free** for the solver. **Copy input pedal tie-up** copies only the selected source pedal; it does not assume the input describes your current hardware.
4. Find a plan. The pressing sequence follows the drawdown’s pick window. Select a pick in the table to inspect its shafts and pedals, or choose a pedal in the physical tie-up to jump to its next use. Cancel a running search if needed.
5. Optionally open **Minimize changes to an existing setup**. Copy the whole input tie-up only if it describes your hardware, or declare all pedals untied and edit each connection. **Minimize changes** uses this separate starting setup while respecting fixed assignments and allowed pairs.
6. Choose **Review connection changes** after a comparison. Read the shafts to remove and add on each affected pedal. The ZIP contains `adapted.wif`, `actions.csv` and printable `tie-up.html` with the same list.

WIF treadle numbers equal physical pedal positions, including unused gaps and unused fixed pedals. Every output pick retains its original index. Save/Open project stores the original WIF and constraints in a versioned JSON document; calculated results are not saved. Version 2 records each pedal as `null` (free), `[]` (fixed untied), or an exact shaft list. Version 1 projects reopen with all pedals free. Version 3 also saves the explicitly declared existing setup for comparison, or `null` when none is declared. Versions 1 and 2 remain supported. A fresh WIF import resets fixed assignments and the comparison setup; reducing the pedal count refuses to remove any fixed pedal. Editing inputs invalidates results and export. Invalid imports retain the current draft.

Try [the fixed-pedal project](sley/examples/fixed-pedals.sley.json) with **Open project**. Pedal 1 stays tied to shaft 1, pedal 3 stays untied, and the solver assigns pedal 2 to shaft 2. The four picks use pedal 1, pedal 2, the allowed pair 1+2, then no press. This self-authored example is also included in the wheel's `sley/examples` directory.

## Results and limits

- **Optimal:** the change-aware search proved the minimum connection changes, then paired pick occurrences, under the declared model.
- **Feasible:** a checked plan raises exactly the requested shafts using one pedal or one permitted pair per pick. A rest presses none.
- **Infeasible:** the finite search exhausted all relevant assignments for these fixed physical slots.
- **Unknown:** the work or time budget ended without a conclusion. No partial actions can export.

Supported input: explicit rising-shed WIF 1.1, at most eight shafts, ten physical pedals, 4,096 ends, 4,096 picks, 128 distinct lift sets and 1 MiB source text. Import reserves room for rewritten controls within the same 1 MiB export limit; excessive retained text is refused before search. Sparse zero/unthreaded positions are preserved. Multiple-shaft threading, ambiguous competing control paths, sinking/missing shed direction, unknown private control semantics and values beyond bounds are refused rather than guessed or trimmed. This is a declared interchange profile, not full WIF compliance.

The search solves distinct lifts together and expands every original pick afterward. Defaults are 500,000 work units and five seconds, with a separate 15-second child-process deadline and cancellation. Allowed pairs are user-defined constraints; the app does not model loom mechanics. [WIF preservation and model details](docs/wif.md).

## Verify

```sh
python -m unittest discover -s tests -v
node --test sley/static/model.test.mjs
```

The [hosted browser check](tests/browser.cjs) exercises project import, optimization, the connection list and invalidation in Chrome at 320, 390, 768 and 1440 pixels. The `sley-workbench` artifact retains synthetic screenshots for seven days. Automated accessibility checks cover only part of the experience.

Tests exercise original-index expansion, 4,096×4,096 drafts, a changed final pick, sparse late ends, bounded raw project JSON, physical gaps, refusal paths, worker cleanup and actual local HTTP export. The original finite solver was checked against independent exhaustive small-case enumeration. Independent [existing-reader readbacks](tools/existing_reader.py) matched the larger adapted draft's lifts, threading, colors, notes and physical actions. This reader is used for development verification only.

[MIT license](LICENSE).

## Compare the current tie-up

Run the supplied project straight from the checkout with a new output filename.

```sh
python -m sley compare sley/examples/change-aware.sley.json --export adapted.wif
```

The selected plan adds shaft 1 to pedal 1, removes shaft 2 from pedal 2 and adds shaft 2 to pedal 3. The JSON field `selected_changes` follows the chosen plan. A saved project needs an explicitly declared starting setup. [See the connection list and the eight-shaft proof](docs/change-planning.md).

The optional CLI optimizer minimizes **shaft-pedal connection additions/removals**
from your explicitly declared existing tie-up, then minimizes paired pressing
occurrences across every source pick, including repeats. These are declared
planning costs, not ergonomic or physical suitability claims. Pedal positions and
exact fixed assignments remain unchanged. The browser offers the same optimizer
through **Minimize changes**, alongside its ordinary first-feasible **Find plan** action.
The browser compares the first feasible incumbent with the best found result and exports
the latter. The first feasible incumbent may differ from the declared existing setup.
A feasible result without proof is usable, but is never labelled optimal.

Open [the change-aware project](sley/examples/change-aware.sley.json) to try a small
self-authored three-shaft example: the first feasible objective is 4 connection
changes / 0 paired picks; the proven best is 3 / 1. This demonstrates the declared
priority order, not an ergonomic or loom-mechanics recommendation.

For a separate WIF, save the starting setup and constraints as JSON.

```json
{"slot_count":3,"allowed_pairs":[[1,2],[1,3],[2,3]],
 "existing_tie_up":[[],[1,2,3],[]],"fixed_tie_up":[null,null,null]}
```

```sh
python -m sley compare draft.wif constraints.json --work-limit 500000 --seconds 5 > comparison.json
python -m sley compare draft.wif constraints.json --choose optimized --export chosen.wif
```

From an installed current-source package, `sley compare` is equivalent to `python -m sley compare`.

The report compares `initial_objective` and `objective` in that priority order,
includes the initial tie-up and the candidate's complete pressing sequence, and
reports `optimality: proven` only after exhaustive branch-and-bound completion.
`--choose initial` exports the verified starting incumbent instead. An existing
setup that already realizes all picks is the initial incumbent; otherwise the
first feasible plan is used. Fixed columns may require changes from the existing
setup and those changes count in the objective. Empty arrays mean untied pedals;
all existing pedals must be declared, while null is permitted only in fixed
assignments to mean free.

The search considers shaft subsets and prunes assignments with a proved capacity or cost bound. Larger problems
can exceed the work/time budget. A verified incumbent remains usable with
`optimality: not proven; budget exhausted`; `unknown` means no incumbent was found,
and never means infeasible. The report’s `objective_lower_bound` tracks a proved edit floor and unavoidable paired picks. It can be conservative. Existing output files are never overwritten.
Exports pass the same full lift/threading reimport verification as browser plans.
No additional dependencies, network service or supported loom family is implied.

## Larger workbench example

![A checked eight-shaft draft showing selected pick 1, physical pedals 4 and 8, and the preserved adapted drawdown](docs/workflow.jpg)

The retained eight-shaft capture illustrates another supported draft. It is separate from the newly executed four-pick case above.
