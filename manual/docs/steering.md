---
title: Steering playbook
---

# Steering playbook

The steering playbook finds a [feature](glossary.md#feature) for a concept, tries it at several
[steering strengths](glossary.md#steering-strength), saves a cluster with a dial from 0 to 1, and
hands it to the operator to serve. Each GPU run waits for the operator's approval in miWorkbench.

## How a sweep is read

A sweep answers your prompt once unsteered and once at each strength. miAssist reads every reply
with rule `miassist.fluency/2`. A reply has **fallen apart** when it is:

- **empty**: no words at all;
- **a loop**: half or more of its three-word runs repeat an earlier one;
- **script soup**: it mixes three or more writing systems, or two or more that neither your prompt
  nor the unsteered reply used.

A reply wholly in one new writing system is a language change, not a collapse. Languages written
without spaces (Chinese, Japanese, Thai and others) are counted one character at a time, so they
are not mistaken for one long word. These cut-offs are provisional until a labelled study measures
them; the answer says so.

The unsteered reply is judged first. If it has already fallen apart, no strength can be judged
against it: the answer's state is `baseline_not_fluent` and the next step asks for another prompt.
The **usable strength** is the strongest one whose reply, and every gentler one in the same
direction, stayed fluent. The order the strengths were given in does not matter.

Each strength gives one reply, sampled with a fixed seed, so the same sweep gives the same replies.

## Which strengths are tried

When miWorkbench has measured the feature's **steering scale** (the size of the model's own signal
at that layer next to the feature's direction), the strengths are small fractions of that signal,
and the answer's `strength_unit` is `relative_push`. Each row also shows the
[relative push](glossary.md#relative-push) miWorkbench measured for that strength; miAssist shows it
as returned and never recomputes it.

Without a measured scale, the strengths are fractions of the feature's
[max activation](glossary.md#max-activation), the unit is `max_activation_fraction`, and the answer
says so: those strengths compare only with each other, not across features.

Every list of strengths, yours included, is rounded to three significant figures, capped at 300
either way, and cleared of zeros and repeats. A list that mixes turning a feature up and down, or
keeps fewer than two values, is refused before anything is filed.

To turn a feature down, ask for direction `less`. A sweep read later keeps the direction it was
swept in.
