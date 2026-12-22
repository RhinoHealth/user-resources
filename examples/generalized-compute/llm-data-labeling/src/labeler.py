"""
Task-agnostic labeling logic.

Everything specific to *what* is being labeled lives in task.yaml. This module turns
that file into:
  - the chat messages sent to the model for each record
  - a JSON schema the model's output must follow
  - a validator that checks (and parses) what the model returned

It does not know or care which model or inference engine is used; see backends/.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import jsonschema
import yaml


@dataclass
class Task:
    name: str
    id_column: str
    text_column: str
    labels: dict[str, dict]
    include_evidence: bool
    system_prompt: str
    user_template: str
    evidence_first: bool = False

    @classmethod
    def from_yaml(cls, path: str | Path) -> "Task":
        cfg = yaml.safe_load(Path(path).read_text())
        return cls(
            name=cfg["name"],
            id_column=cfg["input"]["id_column"],
            text_column=cfg["input"]["text_column"],
            labels=cfg["labels"],
            include_evidence=cfg.get("include_evidence", False),
            evidence_first=cfg.get("evidence_first", False),
            system_prompt=cfg["prompt"]["system"].strip(),
            user_template=cfg["prompt"]["user_template"],
        )

    # ------------------------------------------------------------------ schema
    def json_schema(self) -> dict:
        """JSON schema for one labeled record. Used both to constrain generation
        (guided decoding) and to validate the result."""
        props: dict[str, Any] = {name: _field_schema(spec) for name, spec in self.labels.items()}
        if self.include_evidence:
            evidence = {
                "type": "object",
                "description": "A short verbatim quote from the note supporting each field ('' if none).",
                "properties": {name: {"type": "string", "maxLength": 200} for name in self.labels},
                "required": list(self.labels),
                "additionalProperties": False,
            }
            # Constrained decoding writes fields in schema order. Putting the evidence first
            # makes the model quote the note *before* it commits to a label.
            props = {"evidence": evidence, **props} if self.evidence_first else {**props, "evidence": evidence}
        return {
            "type": "object",
            "properties": props,
            "required": list(props),
            "additionalProperties": False,
        }

    # ----------------------------------------------------------------- prompts
    def field_descriptions(self) -> str:
        lines = []
        for name, spec in self.labels.items():
            desc = " ".join(spec.get("description", "").split())
            kind = _describe_type(spec)
            lines.append(f"- {name} ({kind}): {desc}")
        if self.include_evidence:
            ev = ("- evidence: for each field, a short verbatim quote from the note that supports "
                  "your answer, or an empty string if there is none.")
            if self.evidence_first:
                lines.insert(0, ev + " Write the evidence first, then decide each field based on it.")
            else:
                lines.append(ev)
        return "\n".join(lines)

    def output_template(self) -> str:
        """A JSON skeleton showing the exact output shape, e.g. {"conditions": ["<name>", "..."]}.

        With constrained decoding the shape is enforced anyway. Without it, *showing* the
        format matters far more than describing it in prose.
        """
        def placeholder(spec: dict):
            if spec["type"] == "list":
                return ["<name>", "..."]
            return f"<{_describe_type(spec)}>"
        labels = {name: placeholder(spec) for name, spec in self.labels.items()}
        if not self.include_evidence:
            obj = labels
        else:
            evidence = {name: "<short quote from the note, or empty string>" for name in self.labels}
            obj = {"evidence": evidence, **labels} if self.evidence_first else {**labels, "evidence": evidence}
        return json.dumps(obj, indent=2)

    def messages(self, text: str) -> list[dict]:
        # field_descriptions() is identical for every record, and it comes before the
        # record text. Engines with prefix caching (vLLM does this by default) compute
        # that shared prefix once instead of once per record.
        user = self.user_template.format(field_descriptions=self.field_descriptions(), text=text)
        user += f"\nRespond with a single JSON object in exactly this format, and nothing else:\n{self.output_template()}"
        return [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": user},
        ]

    # --------------------------------------------------------------- parsing
    def parse(self, raw: str) -> tuple[dict | None, str | None]:
        """Parse and validate model output. Returns (labels, None) or (None, error)."""
        text = raw.strip()
        # Reasoning models write their thinking first; only what follows it is the answer.
        if "</think>" in text:
            text = text.split("</think>", 1)[1].strip()
        # Tolerate ```json fences, which models often add when output isn't constrained.
        if text.startswith("```"):
            text = text.strip("`")
            text = text[text.find("{"):] if "{" in text else text
        try:
            obj = json.loads(text)
        except json.JSONDecodeError as e:
            return None, f"invalid JSON: {e.msg}"
        # An over-long evidence quote shouldn't throw away otherwise valid labels.
        if isinstance(obj, dict) and isinstance(obj.get("evidence"), dict):
            obj["evidence"] = {k: v[:200] if isinstance(v, str) else v for k, v in obj["evidence"].items()}
        try:
            jsonschema.validate(obj, self.json_schema())
        except jsonschema.ValidationError as e:
            return None, f"schema violation: {e.message}"
        return obj, None


def _field_schema(spec: dict) -> dict:
    t = spec["type"]
    if t == "enum":
        s: dict[str, Any] = {"type": "string", "enum": list(spec["values"])}
    elif t in ("integer", "number", "string", "boolean"):
        s = {"type": t}
        for k in ("minimum", "maximum", "maxLength"):
            if k in spec:
                s[k] = spec[k]
    elif t == "list":
        # A list of names, e.g. every medication in a note. maxItems keeps a runaway answer short.
        s = {"type": "array", "items": {"type": "string", "maxLength": spec.get("maxLength", 150)},
             "maxItems": spec.get("maxItems", 40)}
    else:
        raise ValueError(f"unsupported label type: {t}")
    if spec.get("nullable"):
        s = {"anyOf": [s, {"type": "null"}]}
    return s


def _describe_type(spec: dict) -> str:
    t = spec["type"]
    out = ("one of: " + ", ".join(spec["values"]) if t == "enum"
           else "list of names; [] if none" if t == "list" else t)
    return out + (", or null" if spec.get("nullable") else "")
