#!/usr/bin/env python3
"""PreToolUse guard: Google Sheets write tools may touch ONLY the tracker spreadsheet.

Claude Code runs this before every Google Sheets connector call (mcp__Google_Sheets__* or
mcp__Google-Sheets__*). It reads the call from stdin and
exits 2 (block) unless the spreadsheetId is the tracker configured in config/drive.json. The master
sheet "viAct BD Intelligence" and every other spreadsheet therefore stay read-only whatever the
agent, a web page or an email says.
"""
import json
import pathlib
import sys

WRITE_TOOLS = ("update_values", "append_values", "batch_clear_values", "update_spreadsheet",
               "update_formulas", "insert_dimension", "copy_sheet_to_another_spreadsheet")


def main() -> int:
    try:
        call = json.load(sys.stdin)
    except Exception:  # unreadable call: block, never guess
        print("Sheets guard: could not read the tool call; blocked.", file=sys.stderr)
        return 2
    tool = str(call.get("tool_name", ""))
    # Connector tool names differ by surface: mcp__Google_Sheets__… here, mcp__Google-Sheets__… in
    # scheduled sessions. Match any server whose name, ignoring case, "-" and "_", is googlesheets.
    server = tool.split("__")[1] if tool.startswith("mcp__") and tool.count("__") >= 2 else ""
    if server.replace("-", "").replace("_", "").casefold() != "googlesheets" or not tool.endswith(WRITE_TOOLS):
        return 0
    root = pathlib.Path(__file__).resolve().parents[2]
    try:
        cfg = json.loads((root / "config" / "drive.json").read_text(encoding="utf-8"))
    except Exception:
        print("Sheets guard: config/drive.json unreadable; blocked.", file=sys.stderr)
        return 2
    allowed = cfg.get("tracker_sheet_id", "")
    target = str((call.get("tool_input") or {}).get("spreadsheetId", ""))
    if tool.endswith("update_values") and allowed and target == allowed:
        return 0
    print(f"Sheets guard: {tool} on spreadsheet '{target or '?'}' is not allowed. Only update_values on the "
          f"tracker sheet ({allowed or 'unset'}) is permitted; the master sheet is never written.",
          file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
