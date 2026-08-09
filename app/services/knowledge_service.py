import re
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.knowledge import KnowledgeChunk, KnowledgeDocument

ALLOWED_EXTENSIONS = {".md", ".txt"}
MIN_CHUNK_LENGTH = 50


class KnowledgeValidationError(ValueError):
    """Raised when an uploaded knowledge document is invalid."""


@dataclass(frozen=True)
class SearchResult:
    chunk_id: str
    document_title: str
    source_name: str
    source_location: str
    content: str
    score: int


class KnowledgeService:
    def __init__(self, storage_dir: Path) -> None:
        self.storage_dir = storage_dir

    async def ingest_document(
        self,
        db: Session,
        upload_file: UploadFile,
        *,
        title: str,
        species: str,
        life_stage: str,
        source_name: str,
    ) -> KnowledgeDocument:
        suffix = Path(upload_file.filename or "").suffix.lower()
        if suffix not in ALLOWED_EXTENSIONS:
            raise KnowledgeValidationError("Only .md and .txt files are supported")

        raw_content = await upload_file.read()
        try:
            text = raw_content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise KnowledgeValidationError("The file must use UTF-8 encoding") from exc

        chunks = split_text(text)
        if not chunks:
            raise KnowledgeValidationError("The knowledge document is empty")

        document_id = str(uuid4())
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        file_path = self.storage_dir / f"{document_id}{suffix}"
        file_path.write_text(text, encoding="utf-8")

        document = KnowledgeDocument(
            id=document_id,
            title=title,
            file_path=file_path.as_posix(),
            species=species,
            life_stage=life_stage,
            source_name=source_name,
        )
        document.chunks = [
            KnowledgeChunk(
                content=chunk.content,
                chunk_index=index,
                source_location=chunk.source_location,
            )
            for index, chunk in enumerate(chunks)
        ]

        try:
            db.add(document)
            db.commit()
            db.refresh(document)
        except Exception:
            db.rollback()
            file_path.unlink(missing_ok=True)
            raise

        return document

    def search(
        self,
        db: Session,
        *,
        query: str,
        species: str,
        life_stage: str,
        limit: int = 5,
    ) -> list[SearchResult]:
        query_keywords = extract_keywords(query)
        if not query_keywords:
            return []

        statement = (
            select(KnowledgeChunk, KnowledgeDocument)
            .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id)
            .where(
                KnowledgeDocument.species == species,
                KnowledgeDocument.life_stage == life_stage,
                KnowledgeDocument.is_active.is_(True),
            )
        )

        results: list[SearchResult] = []
        for chunk, document in db.execute(statement):
            score = len(query_keywords & extract_keywords(chunk.content))
            if score == 0:
                continue
            results.append(
                SearchResult(
                    chunk_id=chunk.id,
                    document_title=document.title,
                    source_name=document.source_name,
                    source_location=chunk.source_location,
                    content=chunk.content,
                    score=score,
                )
            )

        results.sort(key=lambda result: (-result.score, result.chunk_id))
        return results[:limit]


@dataclass(frozen=True)
class TextChunk:
    content: str
    source_location: str


def split_text(text: str) -> list[TextChunk]:
    raw_paragraphs = re.split(r"\r?\n\s*\r?\n", text.strip())
    paragraphs = [
        paragraph.strip() for paragraph in raw_paragraphs if paragraph.strip()
    ]

    chunks: list[TextChunk] = []
    index = 0
    while index < len(paragraphs):
        parts = [paragraphs[index]]
        start_paragraph = index + 1
        end_paragraph = start_paragraph

        while len("\n\n".join(parts)) < MIN_CHUNK_LENGTH and index + 1 < len(
            paragraphs
        ):
            index += 1
            parts.append(paragraphs[index])
            end_paragraph = index + 1

        location = (
            f"段落 {start_paragraph}"
            if start_paragraph == end_paragraph
            else f"段落 {start_paragraph}-{end_paragraph}"
        )
        chunks.append(TextChunk(content="\n\n".join(parts), source_location=location))
        index += 1

    return chunks


def extract_keywords(text: str) -> set[str]:
    normalized = text.lower()
    keywords = set(re.findall(r"[a-z0-9]+", normalized))

    for chinese_run in re.findall(r"[\u4e00-\u9fff]+", normalized):
        if len(chinese_run) <= 2:
            keywords.add(chinese_run)
        else:
            keywords.update(
                chinese_run[index : index + 2] for index in range(len(chinese_run) - 1)
            )

    return keywords
