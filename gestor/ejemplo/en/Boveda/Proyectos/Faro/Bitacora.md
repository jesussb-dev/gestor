# Journal — Faro

## {{hace:1}} · Alert when a reading is missing

- Done: if the forecast does not arrive, the harbour gets a “no data” alert.
- Checked: 42 tests; a simulated forecast outage sends a single email.
- Pending: the threshold is still the same for every harbour.
- Next step: store each harbour's threshold in `faro/avisos.py`
- Branch and commit: `umbrales`

## {{hace:6}} · Email alerts

- Done: the alert goes out by email with the time and the reason.
- Next step: decide what happens when a reading is missing
- Branch and commit: `main`
