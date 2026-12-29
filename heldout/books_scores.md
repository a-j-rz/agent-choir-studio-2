# The books test, scored

`heldout/books_hypotheses.md` decides; `scripts/books_test.py` computed. Model: luna. Complete answers: 106.

|  | verdict |
|---|---|
| B1 | refuted |
| B2 | refuted |
| B3 | refuted |
| B4 | holds |
| B5 | holds |

## For each reader

| reader |  | over | found | holds for them |
|---|---|---|---|---|
| claude | B1 | 16 cells | gap 0.066, chance 0.01605 | False |
| claude | B2 | 16 cells | own-lent 0.066, own-none 0.084 | False |
| claude | B3 | 7 pairs and documents | same name 0.696, same books 0.725 | False |
| gemini | B1 | 16 cells | gap 0.097, chance 0.00493 | False |
| gemini | B2 | 16 cells | own-lent 0.097, own-none 0.097 | False |
| gemini | B3 | 7 pairs and documents | same name 0.621, same books 0.682 | False |

## B4: which passage

28 of 36 right.

|  | items | right |
|---|---|---|
| lent | 18 | 13 |
| own | 18 | 15 |
| high | 18 | 17 |
| low | 2 | 1 |
| medium | 16 | 10 |

## B5: flaws found, an answer

Own less none: -0.334.

| arm | answers | mean | D1 | D2 | D3 |
|---|---|---|---|---|---|
| own | 35 | 2.971 | 2.000 | 3.417 | 3.417 |
| lent | 35 | 2.800 | 2.083 | 2.833 | 3.545 |
| none | 36 | 3.306 | 2.667 | 3.250 | 4.000 |

# Beside, deciding nothing

## Overlaps, the mean and how many

### Claude

|  | own with own | lent with lent | none with none | own with lent (same name) | own with none | lent with none | own with partner's lent (same books) | own with partner's own (different name and books) |
|---|---|---|---|---|---|---|---|---|
| all | 0.776 (17) | 0.671 (17) | 0.767 (18) | 0.671 (68) | 0.697 (70) | 0.666 (70) | 0.712 (68) | 0.682 (34) |
| D1 | 0.760 (5) | 0.367 (6) | 0.633 (6) | 0.436 (22) | 0.527 (22) | 0.450 (24) | 0.545 (22) | 0.480 (10) |
| D2 | 0.733 (6) | 0.767 (6) | 0.700 (6) | 0.708 (24) | 0.717 (24) | 0.675 (24) | 0.758 (24) | 0.750 (12) |
| D3 | 0.833 (6) | 0.920 (5) | 0.967 (6) | 0.864 (22) | 0.833 (24) | 0.891 (22) | 0.827 (22) | 0.783 (12) |
| immanuel_kant/niccolo_machiavelli | 0.733 (6) | 0.640 (5) | 0.800 (6) | 0.627 (22) | 0.667 (24) | 0.664 (22) | 0.655 (22) | 0.683 (12) |
| adam_smith/florence_nightingale | 0.767 (6) | 0.667 (6) | 0.800 (6) | 0.658 (24) | 0.717 (24) | 0.625 (24) | 0.700 (24) | 0.683 (12) |
| thomas_hobbes/frederick_douglass | 0.840 (5) | 0.700 (6) | 0.700 (6) | 0.727 (22) | 0.709 (22) | 0.708 (24) | 0.782 (22) | 0.680 (10) |

### Gemini

|  | own with own | lent with lent | none with none | own with lent (same name) | own with none | lent with none | own with partner's lent (same books) | own with partner's own (different name and books) |
|---|---|---|---|---|---|---|---|---|
| all | 0.718 (17) | 0.659 (17) | 0.756 (18) | 0.603 (68) | 0.649 (70) | 0.640 (70) | 0.671 (68) | 0.624 (34) |
| D1 | 0.680 (5) | 0.467 (6) | 0.567 (6) | 0.418 (22) | 0.455 (22) | 0.467 (24) | 0.573 (22) | 0.460 (10) |
| D2 | 0.667 (6) | 0.667 (6) | 0.733 (6) | 0.600 (24) | 0.692 (24) | 0.633 (24) | 0.683 (24) | 0.700 (12) |
| D3 | 0.800 (6) | 0.880 (5) | 0.967 (6) | 0.791 (22) | 0.783 (24) | 0.836 (22) | 0.755 (22) | 0.683 (12) |
| immanuel_kant/niccolo_machiavelli | 0.667 (6) | 0.600 (5) | 0.800 (6) | 0.536 (22) | 0.633 (24) | 0.609 (22) | 0.618 (22) | 0.633 (12) |
| adam_smith/florence_nightingale | 0.733 (6) | 0.700 (6) | 0.767 (6) | 0.633 (24) | 0.683 (24) | 0.592 (24) | 0.667 (24) | 0.633 (12) |
| thomas_hobbes/frederick_douglass | 0.760 (5) | 0.667 (6) | 0.700 (6) | 0.636 (22) | 0.627 (22) | 0.717 (24) | 0.727 (22) | 0.600 (10) |

## The readers' agreement, over pairs of points within a part

|  | pairs | share | kappa |
|---|---|---|---|
| all | 15360 | 0.985 | 0.933 |
| D1 | 5025 | 0.989 | 0.933 |
| D2 | 5310 | 0.977 | 0.899 |
| D3 | 5025 | 0.990 | 0.961 |

## Citations and copied words, by points

| arm | points | opened | null | not opened | unknown | words not in the document |
|---|---|---|---|---|---|---|
| own | 175 | 156 | 17 | 2 | 0 | 3 |
| lent | 175 | 161 | 11 | 3 | 0 | 0 |
| none | 180 | 0 | 0 | 0 | 0 | 6 |
