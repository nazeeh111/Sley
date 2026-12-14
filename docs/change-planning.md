# Which connections have to move?

Sley keeps physical pedal numbers throughout. **Minimize changes** compares a declared starting setup with legal tie-ups. It counts every shaft added to or removed from a pedal, including changes that fixed pedal assignments force. Among equally small edits it prefers fewer picks requiring two pedals. The export describes the best checked plan found.

[Tim McLarnan’s Treadle Reducer](https://www.cs.earlham.edu/~timm/treadle/) shows how pressing pairs can reduce a draft’s pedal requirements. [AdaCAD’s loom conversion](https://docs.adacad.org/docs/reference/operations/style/convert_loom/) illustrates how different controls can preserve a drawdown. Sley takes the physical slots, allowed pair graph and fixed connections as inputs. Its result concerns the [supported rising-shed model](wif.md). It cannot infer whether the declared starting setup matches your loom or whether two pedals are mechanically safe to press together.

## Reproduce the three changes

From a source checkout with Python 3.12 or newer, choose an unused output path and run

```sh
python -m sley compare sley/examples/change-aware.sley.json --export adapted.wif
```

The [saved project](../sley/examples/change-aware.sley.json) starts with all three shafts on pedal 2 and the other pedals untied. The first feasible plan takes four connection changes. The best plan takes three, with one paired press across eleven picks.

| Physical pedal | Remove shafts | Add shafts | Final shafts |
| --- | --- | --- | --- |
| 1 | None | 1 | 1 |
| 2 | 2 | None | 1, 3 |
| 3 | None | 2 | 2 |

The CLI reports this as `selected_changes`. Use `--choose initial` and a different output path to inspect the four-change option. A new file is published only after a complete WIF round trip. Exit 0 means a verified selection, 1 indicates an input or output error, and 2 with structured JSON indicates a search without a usable selection. Invalid command syntax also exits 2 with usage on stderr.

In the workbench open the same project, expand **Minimize changes to an existing setup** and choose **Minimize changes**. **Review connection changes** jumps to the list under the physical tie-up. The ZIP includes those changes in `tie-up.html` along with the checked connection and paired-pick counts. The sheet states whether the optimum was proved or the budget ended with a feasible plan. Editing a constraint invalidates both the list and the export.

## Why some searches can stop early

A **lift** is a set of shafts. Work with distinct nonempty lifts for feasibility. For each such lift choose one legal way to produce it. Count the required incidences, one for every shaft in every distinct lift. A valid tie-up has to provide them all. Repeats affect the paired-pick cost separately.

Consider a pedal with shaft set E and d legal partners. Pressed alone it can make E. Each partner can make at most one distinct union with E. Every larger target using the pedal must strictly contain E. A generous upper bound on the number of incidences the pedal can supply is therefore

```text
|E| × (1 if E is a target else 0, plus min(d, number of strict target supersets of E))
```

A shared shaft might count twice in a union. That only makes the bound more generous. If one candidate effect plus the maximum supply of every other pedal falls short of the total demand, no feasible assignment can contain that candidate. Preserve the old effect when a free pedal might be unused. Any other effect with zero possible supply is dominated by leaving that pedal unchanged. Fixed effects remain exact.

The [optimizer](../sley/optimize.py) computes the cheapest remaining edit cost per slot. A lift that cannot occur on any remaining single pedal contributes all its occurrences to the paired-pick lower bound. The search increases the edit budget from the sum of per-slot minima. A partially fixed setup is discarded if even one new distinct lift per unresolved action could not cover the missing lifts. Once the cheapest feasible budget is completely checked, the best paired count at that budget is optimal. If interrupted, the report retains the last checked incumbent and a conservative lower bound. A bound normally need not equal the final result.

## Eight-shaft check

The [bundled draft](../sley/examples/eight-shaft.wif) has sixteen distinct four-shaft lifts plus rests. Each pedal has four allowed partners across the two banks. Demand is 64 incidences. A one-shaft pedal can supply at most four, a two-shaft pedal eight, a three-shaft pedal six and a four-shaft pedal four. Larger effects cannot contribute. All eight pedals must reach eight, which requires exactly two shafts per pedal. Every non-rest pick must therefore use a pair.

| Starting connections | First plan edits | Minimum edits | Paired picks |
| --- | ---: | ---: | ---: |
| All untied | 16 | 16 | 61 |
| Pedal i tied to shaft i | 20 | 8 | 61 |
| Pedal i tied to shaft 9 − i | 24 | 8 | 61 |

The [regression](../tests/test_optimize.py) requires proofs and WIF readbacks for these three cases within 150,000 counted work units per case. The same file compares small problems against exhaustive enumeration with variable fixed assignments, pairs and repeated lifts.

```sh
python -m unittest discover -s tests -p test_optimize.py -v
python -m unittest discover -s tests -p test_compare.py -v
```

The work counter counts admitted steps. A refused step never consumes another unit. Wall time depends on the host and remains separately limited. Other drafts can exhaust the budget before a proof or even a first plan.
