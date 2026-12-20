from pathlib import Path

from pydantic import BaseModel, Field

from app.models.tools import PermissionLevel
from app.tools.registry import ToolDefinition


class SearchFilesArgs(BaseModel):
    root_id: str = Field(min_length=1, max_length=40)
    query: str = Field(min_length=1, max_length=200)


def resolve_under_root(root: Path, relative: str) -> Path:
    # TODO(JARVIS): test symlinks, Windows UNC/drive paths and TOCTOU behavior.
    candidate = (root / relative).resolve()
    if candidate != root and root not in candidate.parents:
        raise PermissionError("Path escapes allowlisted root")
    return candidate


async def search_files(root_id: str, query: str):
    # TODO(JARVIS): resolve root_id from configured roots; never accept arbitrary paths.
    raise NotImplementedError


def register_file_tools(registry):
    registry.register(
        ToolDefinition(
            "search_files",
            "Search names in an approved directory.",
            SearchFilesArgs,
            PermissionLevel.AUTO,
            search_files,
        )
    )
