# Contributing to payterms

Thanks for helping make payment-terms math exact. The contributor
funnel here is deliberately small and vector-gated: a new term
pattern or a calendar extension is a self-contained pull request.

## Ground rules

- **Tests required on every PR.** A new term pattern means a grammar
  rule plus conformance vectors; a changed expectation in
  `vectors/vectors.json` is a breaking change and needs a changelog
  entry explaining why the old expectation was wrong.
- **No guessing.** The grammar is closed on purpose. If a term shape
  is ambiguous in the wild, open an issue with real invoice examples
  before adding a rule.
- **AI assistance must be disclosed** in the PR description, and you
  must be able to explain and defend every line you submit. Purely
  agentic PRs are closed.
- **Zero runtime dependencies** is a feature. Please do not add any.

## Adding a term pattern

1. Add the pattern to `src/payterms/parser.py` (`_match_base`), in
   the same precedence position the TypeScript implementation uses —
   the two implementations must stay behaviourally identical.
2. Add vectors to `vectors/vectors.json` (append-only; hand-compute
   the expected dates and note the reasoning in `note`).
3. Add parser/engine unit tests.
4. Run the suite: `PYTHONPATH=src python -m unittest discover -s tests`.

## Extending the calendars

The tables in `src/payterms/_calendar_data.py` cover 2024–2028.
Every December, extend them for the year after next from the
official sources named in each calendar (ECB TARGET closing days,
GOV.UK bank holidays, Federal Reserve K.8). Keep entries sorted,
unique, and sourced; note substitute/observed-day reasoning in the
`note` field. A calendar extension is a patch release.

## Releases

Semantic versioning, strictly. Calendar-table-only changes are
patch, a new term pattern is minor, and any change to an existing
vector's expected result is major.
