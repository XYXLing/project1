from app.schemas.ai import TopicContext


def build_topic_prompt(context: TopicContext) -> str:
    seed_terms = "、".join(context.seed_terms) or "常见健康问题"
    return f"""你是宠物健康内容编辑，请生成 3 个候选科普主题。

目标物种：{context.species.value}
生命阶段：{context.life_stage.value}
用户关键词：{seed_terms}

要求：
- 每个主题必须与目标物种、生命阶段和关键词一致。
- 每个标题必须原样包含至少一个用户关键词，不要发散到其他症状或营养话题。
- 标题应具体，适合后续从本地知识库检索证据。
- reason 只说明选题价值，不得声称已经完成医学诊断。
- 不要生成 ID，系统会在本地创建稳定 ID。"""
