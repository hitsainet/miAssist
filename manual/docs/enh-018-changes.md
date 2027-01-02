---
title: What changed in ENH-018
---

# What changed in ENH-018

ENH-018 corrected how miAssist judges steering replies, reads detector verdicts and applies its
release bar. Each correction has a **fix id** `ENH-018/008/<finding>`. Answers computed after a fix
list its id in `fixes`; `miassist_rerun_list` (and your `/p/{key}` page) lists what you computed
before, with the call that redoes it.

| Fix id | Where | Before | Now |
|---|---|---|---|
| `ENH-018/008/F1` | steering sweep, save | A reply was fluent when its type-token ratio stayed above a cut-off; that ratio falls with length alone and misses script soup. | Rule `miassist.fluency/2`: empty, loop or script soup ([Steering](steering.md)). |
| `ENH-018/008/F2` | steering sweep, combined check | The unsteered reply was not judged, so a prompt the model already garbled could pass. | The unsteered reply is judged first; `baseline_not_fluent` when it fails. |
| `ENH-018/008/F3` | steering sweep | The usable strength depended on the order strengths were given in. | Strengths are sorted by size before the verdict. |
| `ENH-018/008/N1` | a sweep read later | Reading a turned-down sweep later proposed turning the feature up. | The sign of the swept strengths decides the direction. |
| `ENH-018/008/N3` | sweep, combined check | Replies were sampled without a seed, so a repeat could disagree. | A fixed seed. |
| `ENH-018/008/F9` | default strengths | Strengths could round to zero or repeat, and were not relative to the model. | Three significant figures, no zeros or repeats; relative to the measured steering scale when there is one. |
| `ENH-018/008/F6` | detector verdict | The AUROC headline could come from a set the rung does not count. | Named per set; the headline uses counting sets only. |
| `ENH-018/008/F7` | detector verdict | The operating point was not stated. | Target and realised false-alarm rates and in-distribution recall. |
| `ENH-018/008/F8` | detector verdict | Rates were rounded to the nearest value, which could cross a bar. | Counts first; catch rates rounded down, false alarms up. |
| `ENH-018/008/N2` | detector verdict | The caveat followed a stored flag and said the rate was "flattered". | Keyed by the splits; it says the rate equals the target by construction. |
| `ENH-018/008/F10` | evaluation report | Bar v1 judged cells with a rounded rule. | Bar v2: Wilson lower bound, unrounded, over the first 30 valid runs, each criterion approved by the operator or shown provisional. |

Reports judged under bar v1 are listed by `miassist-eval report --list-stale`, and cannot be
published.
