"""Ask the scouting agent a question in Arabic (or English).

Examples:
    python scripts/run_agent.py "مين أحسن مهاجم في الرجالة؟"
    python scripts/run_agent.py --offline "مين أحسن مهاجم في الرجالة؟"
    python scripts/run_agent.py --model gemini-3.8-flash "رشحلي DM في الرجالة"

Set GEMINI_API_KEY in .env (free tier: https://aistudio.google.com/apikey).
"""

from __future__ import annotations

import argparse
import json
import sys

from scoutai.agent import AgentConfigError, AgentWorkflow, GeminiClient, load_agent_config
from scoutai.tools import ToolContext


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", help="scouting question in Arabic or English")
    parser.add_argument("--offline", action="store_true", help="return tool data only, no LLM call")
    parser.add_argument("--model", help="override GEMINI_MODEL from .env")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        context = ToolContext.from_paths()
        config = load_agent_config()
        if args.model:
            config = type(config)(**{**vars(config), "model": args.model})
        generator = None if args.offline else GeminiClient(config)
        result = AgentWorkflow(context, generator=generator, config=config).ask(args.question, offline=args.offline)
    except AgentConfigError as error:
        print(json.dumps({"error": {"code": "agent_config", "message": str(error)}}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2

    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    return 0 if result.status == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
