"""Which Studio pages are greyed out while a project's rawdata is closed (UI state only).

What "closed" means is src.rawdata_state, the same rule the CLI uses.
"""

from __future__ import annotations

from src.rawdata_state import rawdata_state

# The pages that write rawdata: the converter page hosts every importer.
LOCKED_ENDPOINTS = {"tools.converter", "tools.file_management", "json_editor.editor_index"}


def rawdata_lock_context(project_path, endpoint) -> dict:
    if not project_path:
        return {"closed": False, "version": 1, "locked": False}
    state = rawdata_state(project_path)
    return {
        "closed": state["closed"],
        "version": state["version"],
        "locked": state["closed"] and endpoint in LOCKED_ENDPOINTS,
    }
