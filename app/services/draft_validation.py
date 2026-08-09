from collections.abc import Mapping

from app.schemas.ai import EvidenceItem, RiskLevel, StructuredDraft

REQUIRED_DISCLAIMER = "仅供科普，不能替代兽医诊疗"
PROHIBITED_PHRASES = ("确定患有", "保证治愈")
HIGH_RISK_TERMS = (
    "药物",
    "剂量",
    "抽搐",
    "中毒",
    "呼吸困难",
    "medication",
    "dosage",
    "seizure",
    "poisoning",
    "difficulty breathing",
)


class DraftValidationError(ValueError):
    """Raised when a generated draft violates grounding or safety rules."""


def validate_draft(
    draft: StructuredDraft,
    evidence_by_id: Mapping[str, EvidenceItem],
) -> StructuredDraft:
    if REQUIRED_DISCLAIMER not in draft.disclaimer:
        raise DraftValidationError("Draft is missing the required medical disclaimer")

    all_text = _collect_text(draft.model_dump()).casefold()
    for phrase in PROHIBITED_PHRASES:
        if phrase.casefold() in all_text:
            raise DraftValidationError(f"Draft contains prohibited phrase: {phrase}")

    if not draft.claims:
        raise DraftValidationError("Draft must contain at least one grounded claim")

    for claim in draft.claims:
        if not claim.chunk_ids:
            raise DraftValidationError("Every claim must cite at least one chunk")
        for chunk_id in claim.chunk_ids:
            evidence = evidence_by_id.get(chunk_id)
            if evidence is None:
                raise DraftValidationError(f"Claim cites unknown chunk: {chunk_id}")
            if evidence.species != draft.target_species:
                raise DraftValidationError(
                    "Claim evidence species does not match the draft target species"
                )

    risk_level = (
        RiskLevel.HIGH
        if any(term.casefold() in all_text for term in HIGH_RISK_TERMS)
        else RiskLevel.LOW
    )
    return draft.model_copy(update={"risk_level": risk_level})


def _collect_text(value: object) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return " ".join(_collect_text(item) for item in value.values())
    if isinstance(value, list):
        return " ".join(_collect_text(item) for item in value)
    return ""
