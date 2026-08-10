"""Run a minimal, opt-in Doubao Responses API connectivity check."""

import argparse
import os
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--image-url",
        default=None,
        help="Optional public image URL to verify multimodal input too.",
    )
    parser.add_argument(
        "--model",
        default=os.getenv("DOUBAO_MODEL", "doubao-seed-2-0-pro-260215"),
        help=(
            "Doubao endpoint/model name (defaults to DOUBAO_MODEL or the sample model)."
        ),
    )
    args = parser.parse_args()

    api_key = os.getenv("DOUBAO_API_KEY")
    if not api_key:
        print("未找到 DOUBAO_API_KEY，请先在当前终端设置环境变量。", file=sys.stderr)
        return 2

    try:
        from openai import OpenAI
    except ImportError:
        print(
            '缺少 openai SDK，请运行：python -m pip install -e ".[llm]"',
            file=sys.stderr,
        )
        return 2

    content: list[dict[str, str]] = [
        {"type": "input_text", "text": "请只回复：豆包 API 连接成功"}
    ]
    if args.image_url:
        content.insert(0, {"type": "input_image", "image_url": args.image_url})

    client = OpenAI(
        base_url="https://ark.cn-beijing.volces.com/api/v3",
        api_key=api_key,
    )
    try:
        response = client.responses.create(
            model=args.model,
            input=[{"role": "user", "content": content}],
        )
    except Exception as exc:  # SDK errors differ across compatible providers.
        print(f"豆包 API 调用失败：{exc}", file=sys.stderr)
        return 1

    output_text = getattr(response, "output_text", "").strip()
    if not output_text:
        print("API 已返回，但没有解析到 output_text。", file=sys.stderr)
        return 1
    print(f"豆包 API 调用成功（model={args.model}）")
    print(output_text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
