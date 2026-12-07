# Normaliser, stage 2: live run and score

Stage 1 is committed. This stage makes exactly 120 live `normaliser` calls, then scores them
against a sealed answer key. Unexpected outcomes are reported, never re-run. Never print a term,
gloss, sense id or packet content to the terminal: counts, rates and hashes only.

## 0. Pre-flight (no model call)

- Do not source `guard.sh`. Confirm `OPENAI_BASE_URL` is unset in the shell and absent from
  `.env` (do not read `.env`; check with `grep -c OPENAI_BASE_URL .env` and report the count).
- `traces/normalise/sample.json` sha256 = `35c78043…` and `shortlists.json` = `6b0a00d3…`
  (print both full hashes; the prefixes must match).
- `prompts/normaliser.md` sha256 = `2b70e5734ed48ee58e32b50dbfd97453da081af124c8595f756b17ab8accd4e0`.
- The `normaliser` role's model in `core/config.py` is `gpt-6-luna`, effort low.
- `answer_key.json` (repo root, uncommitted) sha256 =
  `fb15ca9afeec68590039f21f47fb9156cda13f91a92d8a769eccb97a843f2dac`. Move it to
  `traces/normalise/answer_key.json` and confirm the hash again.
- `python -m scripts.normalise_probe --selftest` green.

Stop and report if any check fails.

## 1. Key alignment (no model call)

The key is keyed by packet number `"1"…"120"`, not `item_id`. Confirm that packet item n is
sample item n: for each n, the packet's `text` and `gloss` equal the sample's (compare in code,
print only "120 of 120 aligned" or the count that failed). If `--score` expects `item_id`, add a
`--key-by-number` flag that translates through the sample order; no other change to `--score`.
Add one selftest case for it, and show it failing under a mutation (off-by-one in the
translation), run with `PYTHONDONTWRITEBYTECODE=1`, restored by hash.

## 2. Live run

```
python -m scripts.normalise_probe --run --sample-sha <full sample hash> --shortlists-sha <full shortlists hash>
```

120 calls, run cap $0.10. Report: calls made, cost, invalid count, refusals or errors, and the
sha256 of `choices.json`. Do not re-run anything.

## 3. Score

```
python -m scripts.normalise_probe --score traces/normalise/answer_key.json traces/normalise/choices.json [--key-by-number]
```

Report every metric separately (precision of picks with its n, none rate with its n, coverage,
shortlist recall, lineage agreement, agreement with stems), and pass or fail on each rule value
(precision ≥ 0.9, none rate ≥ 0.9). Never a combined figure. Also write
`traces/normalise/score_detail.json`: per item, packet number, key, choice, whether the key sense
was in the shortlist. Print only its hash.

## 4. Report

The checks, the run figures, the score, the hashes. List changed files. Do not commit.
