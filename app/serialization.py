"""Conversion entre le JSON échangé avec le backend (camelCase) et les dataclasses internes."""
import json
from dataclasses import asdict

from .models import AnalysisResult, DocumentInput, Metadata


def _camel(name: str) -> str:
    head, *tail = name.split("_")
    return head + "".join(part.title() for part in tail)


def to_camel(obj):
    if isinstance(obj, dict):
        return {_camel(k): to_camel(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [to_camel(v) for v in obj]
    return obj


def result_to_json(result: AnalysisResult) -> dict:
    return to_camel(asdict(result))


def parse_metadata(raw: str) -> Metadata:
    data = json.loads(raw)
    documents = [
        DocumentInput(id=str(d["id"]), type=d.get("type") or "OTHER", filename=d.get("filename") or "")
        for d in data.get("documents", [])
    ]
    year = data.get("manufactureYear")
    return Metadata(
        registration_id=str(data["registrationId"]),
        registration_type=data.get("registrationType") or "FIRST_REGISTRATION",
        vin=data.get("vin") or "",
        brand=data.get("brand") or "",
        model=data.get("model") or "",
        manufacture_year=int(year) if year is not None else None,
        category=data.get("category"),
        owner_name=data.get("ownerName") or "",
        documents=documents,
    )
