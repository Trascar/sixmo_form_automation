"""
main.py — точка входа CLI для запуска браузерной автоматизации формы.

Примеры:
    python main.py
    python main.py --headful
    python main.py --input payload.example.json
    python main.py template --pretty
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from automation import FormInput, default_payload_template, run_form_automation


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Автоматическое прохождение формы на sixmo.ru")
    parser.add_argument(
        "command",
        nargs="?",
        choices=["run", "template"],
        default="run",
        help="run — выполнить автоматизацию, template — вывести шаблон payload.",
    )
    parser.add_argument("--input", type=Path, help="Путь до JSON payload.")
    parser.add_argument("--inline-json", help="JSON payload строкой.")
    parser.add_argument("--headful", action="store_true", help="Показать окно браузера.")
    parser.add_argument("--pretty", action="store_true", help="Красиво печатать JSON.")
    return parser


def load_payload(input_path: Path | None, inline_json: str | None) -> dict[str, Any]:
    if input_path and inline_json:
        raise ValueError("Используйте либо --input, либо --inline-json.")
    if input_path:
        return json.loads(input_path.read_text(encoding="utf-8"))
    if inline_json:
        return json.loads(inline_json)
    return {}


def print_json(data: Any, pretty: bool = True) -> None:
    if pretty:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(data, ensure_ascii=False))


def cli_main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "template":
        print_json(default_payload_template(), pretty=True)
        return

    try:
        payload = load_payload(args.input, args.inline_json)
        inp = FormInput.from_payload(payload, headless=not args.headful)
        result = run_form_automation(inp)
        print_json(result.as_dict(), pretty=True)
        sys.exit(0 if result.success else 1)
    except Exception as exc:
        print_json(
            {
                "success": False,
                "final_identifier": "",
                "completed_at": "",
                "flow_id": "",
                "error": str(exc),
            },
            pretty=True,
        )
        sys.exit(1)


if __name__ == "__main__":
    cli_main()
