"""Concept normalisation: offline, beside the stem matcher, never inside a run.

Embeddings shortlist senses; a model chooses one sense or none; code places the choice against a
figure's compiled Horizon. Annotation only: no figure, Oracle, Editor or Detective input changes.

  sense_records   one record per sense, in horizon.load_tree order, with the text that is embedded
  build_index     every record's text embedded as a passage (no query instruction), the same
                  pinned model and checks as retrieval/vectors.py; index_sha256 says what it is
  shortlist       the item embedded as a query (with the corpus's query instruction); the top k
                  senses by cosine, ties by record order. Cosines and ranks go to the trace only
  chooser_input   the one input item the chooser sees: the item and its candidates, sorted by
                  sense_id, never by rank, so position carries no similarity signal
  text_format     strict schema: reason, then choice (the shortlist's ids plus "none")
  check_choice    exactly one output message must validate (H4); anything else is invalid,
                  recorded raw, never repaired
  place           a chosen sense against one figure's compiled Horizon: beyond | unreached | his

Stage 3, the confirmer: when the chooser picks a sense, a second call sees the item and that one
sense alone (label and summary: no id, no other candidate) and answers yes or no. Code accepts the
pick only on yes; no makes the item none; an invalid confirmer output makes it invalid.

  confirm_input   the one input item the confirmer sees
  confirm_format  strict schema: reason, then same (yes | no)
  check_confirm   exactly one output message must validate (H4); else invalid, never repaired
"""

import hashlib
import json
from pathlib import Path

from core.config import EMBEDDING, NORMALISE
from retrieval import vectors

REPO_ROOT = Path(__file__).resolve().parent.parent
# The frozen chooser prompt (stage 1). Asserted at every load: a changed prompt fails loudly.
PROMPT_SHA256 = "2b70e5734ed48ee58e32b50dbfd97453da081af124c8595f756b17ab8accd4e0"
# The frozen confirmer prompt (stage 3), asserted the same way.
CONFIRM_PROMPT_SHA256 = "8e3967ee479062078295718fe3788f5bbca0328bac5e79ffe72c3ccddc81d858"
NONE = "none"
YES, NO = "yes", "no"


class NormaliseError(Exception):
    pass


def load_prompt(path: Path | None = None, expected_sha256: str = PROMPT_SHA256) -> str:
    """The chooser prompt's text, after asserting its SHA-256 (the bytes as stored)."""
    path = Path(path) if path is not None else REPO_ROOT / NORMALISE.prompt_path
    data = path.read_bytes()
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected_sha256:
        raise NormaliseError(f"{path.name}: sha256 {actual} is not the frozen {expected_sha256}")
    return data.decode("utf-8")


def sense_records(lineages) -> list[dict]:
    """One record per sense, in the order given (horizon.load_tree's: lineage file, then list)."""
    records = []
    for lineage in lineages:
        for sense in lineage.senses:
            terms = ", ".join(sense.terms) if sense.terms else "none"
            records.append({"sense_id": sense.sense_id, "lineage_id": lineage.lineage_id,
                            "label": sense.label, "summary": sense.summary,
                            "text": f"{sense.label}. {sense.summary} Terms: {terms}."})
    return records


def index_sha256(records) -> str:
    """The records' JSON (sorted keys), then the model id and revision, hashed together."""
    blob = (json.dumps(records, sort_keys=True, ensure_ascii=False) + "\n"
            + EMBEDDING.model_id + "\n" + EMBEDDING.revision)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def build_index(model, records) -> dict:
    """Every record's text embedded as a passage, through retrieval/vectors.py's own checks
    (length gate, unit norms). No cache."""
    chunks = [{"chunk_id": r["sense_id"], "locator": r["lineage_id"], "text": r["text"]}
              for r in records]
    return {"records": records, "vectors": vectors.embed_passages(model, chunks),
            "index_sha256": index_sha256(records)}


def query_text(item) -> str:
    """What is embedded for an item: its text, then its gloss when it has one."""
    return item["text"] if not item.get("gloss") else f"{item['text']}: {item['gloss']}"


def shortlist(index, model, text, k) -> list[dict]:
    """The top k senses by cosine to the text, embedded as a query; ties by record order."""
    query = vectors.embed_query(model, text, instruction=True)
    vectors.check_norms(query[None, :])
    cosines = index["vectors"] @ query  # both unit length: dot product = cosine
    order = sorted(range(len(cosines)), key=lambda i: (-float(cosines[i]), i))
    return [{"sense_id": index["records"][i]["sense_id"], "cosine": float(cosines[i]),
             "rank": rank} for rank, i in enumerate(order[:k], 1)]


def chooser_input(item, shortlist, records) -> dict:
    """The one input item sent: the item, and its candidates sorted by sense_id. No cosine and
    no rank: candidate order carries no similarity signal."""
    by_id = {r["sense_id"]: r for r in records}
    ids = sorted(s["sense_id"] for s in shortlist)
    payload = {"item": {"text": item["text"], "gloss": item.get("gloss")},
               "candidates": [{"sense_id": i, "label": by_id[i]["label"],
                               "summary": by_id[i]["summary"]} for i in ids]}
    return {"role": "user", "content": json.dumps(payload, ensure_ascii=False, indent=2)}


def choice_enum(shortlist) -> list[str]:
    return sorted(s["sense_id"] for s in shortlist) + [NONE]


def text_format(shortlist) -> dict:
    """Strict JSON: reason (string), then choice (the shortlist's sense ids, or "none")."""
    return {"type": "json_schema", "name": "normaliser_choice", "strict": True,
            "schema": {"type": "object",
                       "properties": {"reason": {"type": "string"},
                                      "choice": {"type": "string", "enum": choice_enum(shortlist)}},
                       "required": ["reason", "choice"], "additionalProperties": False}}


def _valid(text, allowed):
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return None
    if (not isinstance(data, dict) or set(data) != {"reason", "choice"}
            or not isinstance(data["reason"], str) or data["choice"] not in allowed):
        return None
    return data


def check_choice(output, shortlist) -> dict:
    """output: the call's message texts. Exactly one must validate (H4), naming a shortlist sense
    or "none". Else invalid, with the raw texts recorded. Never repaired."""
    texts = [output] if isinstance(output, str) else list(output)
    allowed = set(choice_enum(shortlist))
    valid = [d for d in (_valid(t, allowed) for t in texts) if d is not None]
    if len(valid) != 1:
        return {"status": "invalid", "sense_id": None, "reason": None, "raw": texts}
    data = valid[0]
    if data["choice"] == NONE:
        return {"status": "none", "sense_id": None, "reason": data["reason"], "raw": texts}
    return {"status": "chose", "sense_id": data["choice"], "reason": data["reason"], "raw": texts}


def place(sense_id, compiled):
    """beyond if the sense is in its lineage's beyond, unreached if in unreached, else his.
    None in, None out."""
    if sense_id is None:
        return None
    for lineage in compiled["lineages"]:
        if not sense_id.startswith(f"{lineage['lineage_id']}."):
            continue
        if any(s["sense_id"] == sense_id for s in lineage["beyond"]):
            return "beyond"
        if any(s["sense_id"] == sense_id for s in lineage["unreached"]):
            return "unreached"
    return "his"


# ---- stage 3: the confirmer ----------------------------------------------------------------------

def load_confirm_prompt(path: Path | None = None,
                        expected_sha256: str = CONFIRM_PROMPT_SHA256) -> str:
    """The confirmer prompt's text, after asserting its SHA-256 (the bytes as stored)."""
    path = Path(path) if path is not None else REPO_ROOT / NORMALISE.confirm_prompt_path
    return load_prompt(path, expected_sha256)


def confirm_input(item, record) -> dict:
    """The one input item the confirmer sees: the item, and one sense's label and summary. No
    sense id, and no other candidate."""
    payload = {"item": {"text": item["text"], "gloss": item.get("gloss")},
               "sense": {"label": record["label"], "summary": record["summary"]}}
    return {"role": "user", "content": json.dumps(payload, ensure_ascii=False, indent=2)}


def confirm_format() -> dict:
    """Strict JSON: reason (string), then same (yes or no)."""
    return {"type": "json_schema", "name": "normaliser_confirm", "strict": True,
            "schema": {"type": "object",
                       "properties": {"reason": {"type": "string"},
                                      "same": {"type": "string", "enum": [YES, NO]}},
                       "required": ["reason", "same"], "additionalProperties": False}}


def _valid_confirm(text):
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return None
    if (not isinstance(data, dict) or set(data) != {"reason", "same"}
            or not isinstance(data["reason"], str) or data["same"] not in (YES, NO)):
        return None
    return data


def check_confirm(output) -> dict:
    """output: the call's message texts. Exactly one must validate (H4): {status: yes | no |
    invalid, reason, raw}. Never repaired."""
    texts = [output] if isinstance(output, str) else list(output)
    valid = [d for d in (_valid_confirm(t) for t in texts) if d is not None]
    if len(valid) != 1:
        return {"status": "invalid", "reason": None, "raw": texts}
    return {"status": valid[0]["same"], "reason": valid[0]["reason"], "raw": texts}


def decide(choice, confirm) -> dict:
    """The item's final outcome. A chooser none or invalid stands (no confirmer call is made); a
    pick stands only on yes; no makes it none; an invalid confirmer output makes it invalid."""
    if choice["status"] != "chose":
        return {"status": choice["status"], "sense_id": None}
    if confirm is None:
        raise NormaliseError("a pick needs the confirmer's answer")
    if confirm["status"] == YES:
        return {"status": "chose", "sense_id": choice["sense_id"]}
    if confirm["status"] == NO:
        return {"status": "none", "sense_id": None}
    return {"status": "invalid", "sense_id": None}
