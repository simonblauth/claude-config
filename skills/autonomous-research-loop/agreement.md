# Agreement runs: does an implementation reproduce its reference

The subject file for runs that compare what an implementation outputs with
what a trusted reference outputs on the same cases, such as a port against
the original engine (SKILL.md, Subjects). Agreement is the objective here;
where speed is, performance.md holds and treats agreement as its gate.

## Slots

- **Run and progress unit:** one build of the implementation on the whole
  case set, each case compared with the reference's output for it. The
  progress unit is the case; for a stochastic code, the sample count inside
  a case.
- **Replicate:** a deterministic code has none: the same build and inputs
  reproduce the output bit for bit, and a difference between two such runs
  is a defect to find first. A stochastic code redraws its random seed, on
  the reference's side as well as the implementation's; cases, inputs and
  sample counts stay pinned.
- **Default band and judged statistic:** none until measured. For a
  stochastic code the band is the reference against itself under another
  seed, per case and per region of the output; it shrinks with the sample
  count, so it holds for one sample count only. For a deterministic code the
  band is the tolerance the user set, or the round-off the pipeline brief
  derives. The statistic is the difference to the reference in the user's
  metric, per case and per region; DEFINITIONS.md names it.
- **Lever classes:** a defect (the code does not do what its own
  specification says), a model choice (both sides are legitimate: an
  interpolation scheme, a cutoff, a step rule, a sampling method), numerics
  (precision, summation order, random number stream), inputs and data
  (tables, units, geometry, conventions). **Safe levers:** defects, and
  every choice that moves the implementation toward what the reference
  does. A choice that departs from the reference on purpose waits.
- **Pipeline brief:** the reference, its version and how its output was
  produced; the case set and what each case isolates; the metric and the
  bar with where they come from; which parts of the implementation each
  case exercises; which intermediate quantities both sides can output.
- **VOID and crash signatures:** a case set, sample count or input that
  differs between the two sides; a reference of another version than the
  registration names; a comparison of a stochastic run against a single
  reference seed whose band was never measured.
- **Registration additions:** the reference's version, the case set and the
  sample count; for a diagnosis unit, the intermediate quantity it compares.
- **Diagnostics:** Diagnostics for a finished unit, below.

## Decision rules

- **Test the comparison first.** The reference against itself passes (ideal
  case) and a deliberately perturbed output fails (null case), at the sample
  count the unit uses.
- **Strata are cases and regions.** Guard the case and the region where the
  output is smallest or changes fastest; an aggregate inside the band can
  hide one region far outside it.
- **Many comparisons need a joint criterion.** With many cases and regions
  some differences fall outside a band by chance alone, so "every one
  inside the band" fails a correct implementation. Register how the unit is
  judged as a whole: the share of comparisons allowed outside the band,
  from the band's own coverage, or a test on the distribution of the
  differences in units of the band; and beside it a cap that no single
  difference may pass. The reference against itself must pass the same
  criterion.
- **A difference smaller than the band is not agreement shown,** only
  disagreement not shown. Name the size of difference the unit could have
  detected. More samples narrow it, at a cost the registration states.
- **Build the case set as a ladder,** from cases that isolate one part to
  cases that use all of them. A failure on a low rung is localized before a
  higher rung is read.
- **Localize by substitution.** Swap one part for the reference's, or
  compare an intermediate quantity both sides produce, one part per unit.
- **A defect is fixed, a model choice is a knob** (SKILL.md, Code changes).
  Which one a difference is shows in the specification: when it fixes the
  behaviour, the other behaviour is a defect.
- **Two compensating errors pass together.** After every fix, re-run the
  rungs below it.

## Diagnostics for a finished unit

Run them in order; stop when one explains the result.

1. **Agreement table:** per case and region, the difference, the band and
   the detectable size.
2. **Where it sits:** the difference over the output's axes; a difference
   confined to one region names the part that acts there.
3. **Ladder:** the lowest rung that fails.
4. **Intermediate quantities** of the failing rung, the reference's beside
   them.
5. **Sample-count scaling,** for a stochastic code: a difference that stays
   while the band shrinks is real.
