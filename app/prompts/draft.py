import json
from collections.abc import Sequence

from app.prompts.common import PET_SAFETY_RULES
from app.schemas.ai import EvidenceItem, TopicCandidate


def build_draft_prompt(
    topic: TopicCandidate,
    evidence: Sequence[EvidenceItem],
) -> str:
    evidence_payload = [
        {
            "chunk_id": item.chunk_id,
            "content": item.content,
            "document_title": item.document_title,
            "source_name": item.source_name,
            "source_location": item.source_location,
        }
        for item in evidence
    ]
    return f"""{PET_SAFETY_RULES}

请为以下主题生成结构化宠物健康科普草稿。

主题：{topic.title}
目标物种：{topic.species.value}
生命阶段：{topic.life_stage.value}

本地 RAG 检索证据：
{json.dumps(evidence_payload, ensure_ascii=False, indent=2)}

生成要求：
- target_species 必须为 {topic.species.value}。
- life_stage 必须为 {topic.life_stage.value}。
- disclaimer 必须包含“仅供科普，不能替代兽医诊疗”。
- claims 中每条事实性陈述至少引用一个 chunk_ids。
- chunk_ids 只能使用上方证据中真实存在的 ID。
- 如果证据不足，不得编造内容；应在结论中明确建议联系兽医。
- risk_level 先按内容判断为 low 或 high，本地系统还会再次校验。"""
