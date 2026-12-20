# payterms (Python)

Parse invoice payment terms — "Net 30", "2/10 net 30", "30 days EOM",
"15 MFI", "10th prox", "Net 45 business days" — into an exact due
date, discount deadline, and discount amount, rolled over the right
business-day calendar, with a trace explaining every step.

Every invoicing tool re-implements "net 30 EOM" badly. The semantics
are fiddly: EOM anchors to the end of the invoice month; MFI/prox
anchors to a day of the following month; discount terms create two
deadlines; business-day terms need a calendar (TARGET2 for EUR
settlement, UK bank holidays, US Federal Reserve); roll conventions
(following / preceding / modified-following) change the answer at
month boundaries. `payterms` is the tested primitive for that job:
zero runtime dependencies, exact integer money math, and a
language-neutral conformance-vector suite shared with the TypeScript
implementation of the same library.

## Quickstart

```python
from payterms import parse_terms, due_date

terms = parse_terms("2/10 net 30 EOM")
result = due_date(
    terms,
    "2026-03-12",
    calendar="TARGET2",
    roll="modified-following",
    amount="10000.00",
)
result.due_date           # "2026-04-30"
result.discount_deadline  # "2026-03-23" (rolled from Sunday 2026-03-22)
result.discount_amount    # "200.00"
result.days_of_credit     # 49
```

Or from the shell:

```console
$ payterms "2/10 net 30 EOM" 2026-03-12 --calendar TARGET2 --roll modified-following --amount 10000.00
```

## Supported terms

| Term | Meaning |
| --- | --- |
| `Net 30` (also `n/30`, `30 days from invoice date`, `payable within 30 days`) | Due 30 calendar days after the invoice date |
| `Net 10 business days` | Due after 10 business days (invoice date never counted) |
| `2/10 net 30` | 2% discount if paid within 10 days; full amount due at Net 30 |
| `EOM` | Due on the last day of the invoice month |
| `Net 30 EOM` | Due 30 calendar days after the last day of the invoice month |
| `15 MFI` / `10th prox` | Due on that day of the month following the invoice month (clamped) |
| `Net monthly account` | Due on the last day of the month following the invoice month |
| `Due on receipt`, `COD`, `CIA`, `CWO`, `CBS`, … | Due on the trigger date (the date passed as invoice date) |

Anything else raises `PaytermsParseError` naming the offending token
— there is no fuzzy guessing, because a silently wrong due date on
somebody's invoice is worse than a loud error.

## Calendars and roll conventions

Bundled calendars (2024–2028, transcribed from the official
publications): `TARGET2` (ECB closing days), `UK` (GOV.UK England &
Wales bank holidays, substitute days included), `US` (Federal Reserve
K.8 settlement schedule). Without a calendar, only weekends (plus any
`extra_holidays` you pass) are non-business days. Asking a named
calendar about a date outside 2024–2028 raises `CalendarRangeError`
rather than guessing holidays.

Roll conventions: `none` (default), `following`, `preceding`,
`modified-following` — applied to the due date and discount deadline
together or separately (`roll_due` / `roll_discount`). Rolling never
moves a date before the invoice date (the floor rule).

## Money

Discount amounts use exact integer arithmetic: amounts are parsed to
cents, percentages to integers scaled by 10^4, and the single
rounding step is half-up to whole cents. Pass amounts as strings
(`"10000.00"`) so float artifacts cannot enter.

## Conformance vectors

`vectors/vectors.json` holds 126 language-neutral cases: every
grammar production, month boundaries, leap years, roll conventions
crossing months, TARGET2 Easter/Christmas closures, UK substitute
holidays, and the structured-error cases. The TypeScript and Python
implementations must produce identical results, including traces;
the vectors are append-only, and changing an expectation is a
breaking change.

## Errors

Every failure is a `PaytermsError` with a stable `code`
(`parse/unknown-terms`, `validation/invalid-date`,
`calendar/out-of-range`, …). Parse errors also carry `token` and a
human-readable `hint`.

## AI-use policy

AI assistance is used in developing this library and is disclosed
here. Every change is human-reviewed line by line, and the
conformance-vector suite plus the unit/property tests must pass on
every change. Contributions are held to the same standard: tests
required, no purely agentic pull requests.

## License

MIT. See `LICENSE`.
