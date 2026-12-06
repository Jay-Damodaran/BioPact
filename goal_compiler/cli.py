"""Try the goal compiler from the terminal.

    python -m goal_compiler.cli "I want to go to bed at the same time every night"
    python -m goal_compiler.cli --research "be less nervous before presentations"
    python -m goal_compiler.cli --seed          # load the pre-approved demo rules only

A goal that matches a saved rule costs nothing. A new goal makes one or two Claude API
calls (a few cents); --research adds a web-search call.
"""
import argparse
import json
import sys

from goal_compiler import service
from goal_compiler.agent.llm import AgentUnavailable


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Compile a health goal into a BioPact rule.")
    parser.add_argument("goal", nargs="?", help="the goal in plain words")
    parser.add_argument("--research", action="store_true", help="look up health sources first")
    parser.add_argument("--seed", action="store_true", help="load the demo rules and exit")
    args = parser.parse_args(argv)

    added = service.seed_saved_rules()
    if args.seed or not args.goal:
        print(f"Demo rules loaded ({added} new).")
        return 0
    try:
        result = service.compile_goal(args.goal, research=args.research)
    except AgentUnavailable as e:
        print(f"Claude API unavailable: {e}", file=sys.stderr)
        return 1
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 1
    print(json.dumps(result.model_dump(), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
