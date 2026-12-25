"""Run a deterministic scouting tool against the processed tables.

Examples:
    python scripts/run_tool.py contracts
    python scripts/run_tool.py rank-role --pool men_club_2015_16 --role ST --top-n 5
    python scripts/run_tool.py search-players --pool men_club_2015_16 --name Aguero
    python scripts/run_tool.py compare-players --pool men_club_2015_16 --player-ids 3237 5203
    python scripts/run_tool.py get-player-profile --pool men_club_2015_16 --player-id 3237
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from scoutai.tools import (
    TOOL_CONTRACTS,
    ToolContext,
    ToolError,
    compare_players,
    get_player_profile,
    rank_role,
    search_players,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("contracts", help="print the JSON contracts of all four tools")

    rank = sub.add_parser("rank-role", help="top players inside one (pool, role)")
    rank.add_argument("--pool", required=True)
    rank.add_argument("--role", required=True)
    rank.add_argument("--top-n", type=int, default=10)

    search = sub.add_parser("search-players", help="find players inside one pool")
    search.add_argument("--pool", required=True)
    search.add_argument("--name")
    search.add_argument("--team")
    search.add_argument("--role")
    search.add_argument("--age-min", type=int)
    search.add_argument("--age-max", type=int)
    search.add_argument("--limit", type=int, default=25)

    compare = sub.add_parser("compare-players", help="side-by-side comparison in one (pool, role)")
    compare.add_argument("--pool", required=True)
    compare.add_argument("--player-ids", type=int, nargs="+", required=True)
    compare.add_argument("--role")

    profile = sub.add_parser("get-player-profile", help="one player's season profile")
    profile.add_argument("--pool", required=True)
    profile.add_argument("--player-id", type=int, required=True)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "contracts":
        print(json.dumps(TOOL_CONTRACTS, indent=2, ensure_ascii=False))
        return 0

    try:
        context = ToolContext.from_paths()
        if args.command == "rank-role":
            result: dict[str, Any] = rank_role(context, args.pool, args.role, top_n=args.top_n)
        elif args.command == "search-players":
            result = search_players(
                context,
                args.pool,
                name=args.name,
                team=args.team,
                role=args.role,
                age_min=args.age_min,
                age_max=args.age_max,
                limit=args.limit,
            )
        elif args.command == "compare-players":
            result = compare_players(context, args.pool, args.player_ids, role=args.role)
        elif args.command == "get-player-profile":
            result = get_player_profile(context, args.pool, args.player_id)
        else:
            raise ToolError("invalid_argument", f"unknown command {args.command!r}")
    except ToolError as error:
        print(json.dumps(error.to_dict(), indent=2, ensure_ascii=False), file=sys.stderr)
        return 2

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
