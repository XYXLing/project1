import json
from typing import Any

PET_SAFETY_RULES = """你是宠物健康科普内容助手，不是兽医。
必须遵守以下规则：
1. 只能根据用户提供的本地知识证据陈述健康事实，不得补充证据之外的诊断、药物或剂量。
2. 不得使用“确定患有”“保证治愈”等确定性医疗表达。
3. 不确定时应建议联系兽医，不得用网络内容替代兽医诊疗。
4. 所有面向用户的内容必须包含“仅供科普，不能替代兽医诊疗”。
5. 不得编造来源或知识片段 ID。"""


def append_json_schema(prompt: str, schema: dict[str, Any]) -> str:
    """Require a JSON-only response matching the supplied Pydantic schema."""
    return (
        f"{prompt}\n\n"
        "只返回一个合法 JSON 对象，不要使用 Markdown 代码块，不要添加解释。\n"
        "JSON 必须符合以下 Schema：\n"
        f"{json.dumps(schema, ensure_ascii=False)}"
    )
