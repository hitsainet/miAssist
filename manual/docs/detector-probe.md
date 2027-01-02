---
title: Detector playbook
---

# Detector playbook

The detector playbook builds a dataset, trains a [probe](glossary.md#probe) in miWorkbench, and
reads its verdict back in plain words. GPU work waits for the operator's approval.

## How the verdict reads

- **AUROC.** The verdict names the set each [AUROC](glossary.md#auroc) interval came from ("its
  held-out set", "a set from a different source"). The headline is the lowest lower end among the
  sets the evidence rung counts; sets that do not count are listed in `data` but never decide it.
- **Operating point.** One sentence gives the false-alarm rate the bar was cut for, the rate it
  produced on the negatives it was set from, and the share of positives it caught on its held-out
  set.
- **Rates.** Each rate shows the count first ("caught 47 of 50"). Catch rates are rounded down and
  false alarms rounded up, to one decimal, so a rate is never rounded across a bar. A non-zero rate
  under 0.1 reads "under 0.1".
- **Caveat.** When the bar was cut on the negatives of the split it was tested on, the verdict says
  that the false-alarm rate read back on that split equals the target by construction and is not a
  measurement, and how many negatives set the bar. The caveat is decided by the splits the views
  were built from, not by a stored flag. Choosing the training split for calibration is refused.
