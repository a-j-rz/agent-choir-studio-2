# Persona Dossiers

A file here, `dossiers/<figure_id>.json`, is a frozen description of how one figure reasons, built from
claims about the figure's own passages (Decisions O75). A writer model read a fixed, redacted sample of
those passages and wrote short claims, each citing the passages that show it; code checked every claim
(`python -m scripts.dossier check`), a blind verifier kept only the claims their passages support, and
the kept claims were rendered into one block. The file holds the claims, the chunk ids they cite, the
cut claims with their verdicts, the hashes they were built on and the rendered block, never passage text:
the sample and the writer's raw output hold corpus text and stay in `corpora/<figure_id>/data/`
(gitignored). The tooling is `scripts/dossier.py`; a dossier reaches no figure prompt until the A/B in O75.
