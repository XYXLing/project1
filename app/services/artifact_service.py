import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.content import Artifact, Citation, DraftVersion
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument
from app.providers.base import AIProvider
from app.schemas.artifact import ArtifactType, CitationResponse, DraftVersionResponse
from app.services.content_service import ContentService

CHANNEL_ARTIFACT_TYPES = {
    ArtifactType.XIAOHONGSHU,
    ArtifactType.WECHAT,
    ArtifactType.CARD_PLAN,
}
EXPORT_FILE_NAMES = [
    "xiaohongshu.txt",
    "wechat.html",
    "card-plan.json",
    "citations.json",
    "manifest.json",
]


class ArtifactServiceError(ValueError):
    """Raised when approved content cannot produce or export artifacts."""


class ArtifactService:
    def __init__(
        self,
        provider: AIProvider,
        *,
        generated_dir: Path,
        export_dir: Path,
        template_dir: Path,
    ) -> None:
        self.provider = provider
        self.generated_dir = generated_dir
        self.export_dir = export_dir
        self.template_env = Environment(
            loader=FileSystemLoader(template_dir),
            autoescape=select_autoescape(enabled_extensions=("html", "xml")),
        )

    async def generate_for_draft(
        self,
        db: Session,
        *,
        project_id: str,
        draft_version_id: str,
    ) -> list[Artifact]:
        draft_version = db.get(DraftVersion, draft_version_id)
        if draft_version is None or draft_version.project_id != project_id:
            raise ArtifactServiceError("Draft version not found")
        if draft_version.status != "approved":
            raise ArtifactServiceError("Only approved drafts can generate artifacts")

        existing = list(
            db.scalars(
                select(Artifact).where(
                    Artifact.draft_version_id == draft_version_id,
                    Artifact.artifact_type.in_(
                        artifact_type.value for artifact_type in CHANNEL_ARTIFACT_TYPES
                    ),
                )
            )
        )
        if len(existing) == 3 and all(
            Path(artifact.file_path).is_file() for artifact in existing
        ):
            return existing

        draft = ContentService.parse_draft(draft_version)
        citations = load_citations(db, draft_version_id)
        if not citations:
            raise ArtifactServiceError("Draft has no citations")

        output_dir = self.generated_dir / project_id / draft_version_id
        output_dir.mkdir(parents=True, exist_ok=True)
        paths = {
            ArtifactType.XIAOHONGSHU: output_dir / "xiaohongshu.txt",
            ArtifactType.WECHAT: output_dir / "wechat.html",
            ArtifactType.CARD_PLAN: output_dir / "card-plan.json",
        }

        xhs_copy = await self.provider.generate_xhs_copy(draft)
        hashtags = (
            "#猫咪健康 #宠物科普 #科学养宠"
            if draft.target_species.value == "cat"
            else "#狗狗健康 #宠物科普 #科学养宠"
        )
        paths[ArtifactType.XIAOHONGSHU].write_text(
            f"{xhs_copy}\n\n{hashtags}\n",
            encoding="utf-8",
        )

        card_plan = await self.provider.generate_card_plan(draft)
        if len(card_plan.cards) != 3:
            raise ArtifactServiceError("Card plan must contain exactly three cards")
        paths[ArtifactType.CARD_PLAN].write_text(
            card_plan.model_dump_json(indent=2),
            encoding="utf-8",
        )

        template = self.template_env.get_template("wechat.html")
        paths[ArtifactType.WECHAT].write_text(
            template.render(draft=draft, citations=citations),
            encoding="utf-8",
        )

        existing_by_type = {artifact.artifact_type: artifact for artifact in existing}
        artifacts: list[Artifact] = []
        for artifact_type, file_path in paths.items():
            artifact = existing_by_type.get(artifact_type.value)
            if artifact is None:
                artifact = Artifact(
                    project_id=project_id,
                    draft_version_id=draft_version_id,
                    artifact_type=artifact_type.value,
                    file_path=file_path.as_posix(),
                )
                db.add(artifact)
            else:
                artifact.file_path = file_path.as_posix()
            artifacts.append(artifact)

        db.commit()
        for artifact in artifacts:
            db.refresh(artifact)
        return artifacts

    def export_project(self, db: Session, project_id: str) -> Path:
        draft_version = db.scalar(
            select(DraftVersion)
            .where(
                DraftVersion.project_id == project_id,
                DraftVersion.status == "approved",
            )
            .order_by(DraftVersion.version_number.desc())
        )
        if draft_version is None:
            raise ArtifactServiceError("Project has no approved draft")

        artifacts = list(
            db.scalars(
                select(Artifact).where(
                    Artifact.draft_version_id == draft_version.id,
                    Artifact.artifact_type.in_(
                        artifact_type.value for artifact_type in CHANNEL_ARTIFACT_TYPES
                    ),
                )
            )
        )
        artifacts_by_type = {artifact.artifact_type: artifact for artifact in artifacts}
        if set(artifacts_by_type) != {
            artifact_type.value for artifact_type in CHANNEL_ARTIFACT_TYPES
        }:
            raise ArtifactServiceError("Channel artifacts have not been generated")
        if not all(Path(artifact.file_path).is_file() for artifact in artifacts):
            raise ArtifactServiceError("An artifact file is missing")

        citations = load_citations(db, draft_version.id)
        generated_at = datetime.now(UTC).isoformat()
        manifest = {
            "project_id": project_id,
            "draft_version_id": draft_version.id,
            "version_number": draft_version.version_number,
            "generated_at": generated_at,
            "files": EXPORT_FILE_NAMES,
        }
        citations_json = json.dumps(
            [citation.model_dump(mode="json") for citation in citations],
            ensure_ascii=False,
            indent=2,
        )

        output_dir = self.export_dir / draft_version.id
        output_dir.mkdir(parents=True, exist_ok=True)
        export_path = output_dir / f"export-{project_id}.zip"
        with zipfile.ZipFile(export_path, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.write(
                artifacts_by_type[ArtifactType.XIAOHONGSHU.value].file_path,
                "xiaohongshu.txt",
            )
            archive.write(
                artifacts_by_type[ArtifactType.WECHAT.value].file_path,
                "wechat.html",
            )
            archive.write(
                artifacts_by_type[ArtifactType.CARD_PLAN.value].file_path,
                "card-plan.json",
            )
            archive.writestr("citations.json", citations_json)
            archive.writestr(
                "manifest.json",
                json.dumps(manifest, ensure_ascii=False, indent=2),
            )

        export_artifact = db.scalar(
            select(Artifact).where(
                Artifact.draft_version_id == draft_version.id,
                Artifact.artifact_type == ArtifactType.EXPORT_ZIP.value,
            )
        )
        if export_artifact is None:
            export_artifact = Artifact(
                project_id=project_id,
                draft_version_id=draft_version.id,
                artifact_type=ArtifactType.EXPORT_ZIP.value,
                file_path=export_path.as_posix(),
            )
            db.add(export_artifact)
        else:
            export_artifact.file_path = export_path.as_posix()
        db.commit()
        return export_path


def load_citations(db: Session, draft_version_id: str) -> list[CitationResponse]:
    statement = (
        select(Citation, KnowledgeChunk, KnowledgeDocument)
        .join(KnowledgeChunk, Citation.chunk_id == KnowledgeChunk.id)
        .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id)
        .where(Citation.draft_version_id == draft_version_id)
        .order_by(Citation.claim_index, Citation.id)
    )
    return [
        CitationResponse(
            chunk_id=citation.chunk_id,
            claim_text=citation.claim_text,
            document_title=document.title,
            source_name=document.source_name,
            source_location=chunk.source_location,
            excerpt=chunk.content,
        )
        for citation, chunk, document in db.execute(statement)
    ]


def build_draft_response(
    db: Session,
    draft_version: DraftVersion,
) -> DraftVersionResponse:
    return DraftVersionResponse(
        id=draft_version.id,
        project_id=draft_version.project_id,
        version_number=draft_version.version_number,
        risk_level=draft_version.risk_level,
        status=draft_version.status,
        created_at=draft_version.created_at,
        draft=ContentService.parse_draft(draft_version),
        citations=load_citations(db, draft_version.id),
    )
