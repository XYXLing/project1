import json

from app.prompts.common import PET_SAFETY_RULES
from app.schemas.ai import StructuredDraft


def build_xhs_prompt(draft: StructuredDraft) -> str:
    return f"""{PET_SAFETY_RULES}

请把下面已审核的结构化草稿改写为小红书正文：
{json.dumps(draft.model_dump(mode="json"), ensure_ascii=False, indent=2)}

要求：
- 保留原有事实边界和就医提醒，不新增医学事实。
- 使用清晰短段落，适合手机阅读。
- 正文末尾必须保留完整免责声明。
- 不要输出话题标签，系统会在本地统一添加。
- 只返回正文纯文本。"""


def build_card_prompt(draft: StructuredDraft) -> str:
    return f"""{PET_SAFETY_RULES}

请把下面已审核的结构化草稿整理为恰好 3 张内容卡片：
{json.dumps(draft.model_dump(mode="json"), ensure_ascii=False, indent=2)}

要求：
- 第 1 张为封面，is_cover=true。
- 第 2 张为观察要点。
- 第 3 张为就医提醒，并包含免责声明。
- order 必须依次为 1、2、3。
- 不得新增原草稿之外的医学事实。"""
