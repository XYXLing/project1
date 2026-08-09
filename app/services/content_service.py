from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.content import Citation, DraftVersion
from app.models.knowledge import KnowledgeChunk
from app.models.project import ContentProject
from app.providers.base import AIProvider
from app.schemas.ai import EvidenceItem, StructuredDraft, TopicCandidate
from app.services.draft_validation import validate_draft


class ContentServiceError(ValueError):
    """Raised when draft generation cannot use the requested project or evidence."""


class ContentService:
    def __init__(self, provider: AIProvider) -> None:
        self.provider = provider

    async def generate_draft_version(
        self,
        db: Session,
        *,
        project_id: str,
        topic: TopicCandidate,
        chunk_ids: Sequence[str],
    ) -> DraftVersion:
        project = db.get(ContentProject, project_id)
        if project is None:
            raise ContentServiceError("Project not found")
        if not chunk_ids:
            raise ContentServiceError("At least one evidence chunk is required")

        evidence = self._load_evidence(db, chunk_ids)
        draft = await self.provider.generate_draft(topic, evidence)
        validated_draft = validate_draft(
            draft,
            {item.chunk_id: item for item in evidence},
        )

        current_version = db.scalar(
            select(func.max(DraftVersion.version_number)).where(
                DraftVersion.project_id == project_id
            )
        )
        draft_version = DraftVersion(
            project_id=project_id,
            version_number=(current_version or 0) + 1,
            content_json=validated_draft.model_dump_json(),
            risk_level=validated_draft.risk_level.value,
            status="generated",
        )

        try:
            db.add(draft_version)
            db.flush()
            for claim_index, claim in enumerate(validated_draft.claims):
                for chunk_id in claim.chunk_ids:
                    db.add(
                        Citation(
                            draft_version_id=draft_version.id,
                            chunk_id=chunk_id,
                            claim_index=claim_index,
                            claim_text=claim.text,
                        )
                    )
            db.commit()
            db.refresh(draft_version)
        except Exception:
            db.rollback()
            raise

        return draft_version

    @staticmethod
    def parse_draft(draft_version: DraftVersion) -> StructuredDraft:
        return StructuredDraft.model_validate_json(draft_version.content_json)

    @staticmethod
    def _load_evidence(
        db: Session,
        chunk_ids: Sequence[str],
    ) -> list[EvidenceItem]:
        unique_ids = list(dict.fromkeys(chunk_ids))
        statement = (
            select(KnowledgeChunk)
            .options(joinedload(KnowledgeChunk.document))
            .where(KnowledgeChunk.id.in_(unique_ids))
        )
        chunks_by_id = {chunk.id: chunk for chunk in db.scalars(statement)}
        missing_ids = [
            chunk_id for chunk_id in unique_ids if chunk_id not in chunks_by_id
        ]
        if missing_ids:
            raise ContentServiceError(
                "Evidence chunks not found: " + ", ".join(missing_ids)
            )

        return [
            EvidenceItem(
                chunk_id=chunk.id,
                content=chunk.content,
                species=chunk.document.species,
                life_stage=chunk.document.life_stage,
                document_title=chunk.document.title,
                source_name=chunk.document.source_name,
                source_location=chunk.source_location,
            )
            for chunk_id in unique_ids
            for chunk in [chunks_by_id[chunk_id]]
        ]
