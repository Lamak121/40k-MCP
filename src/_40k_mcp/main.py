from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from _40k_mcp.core_rules import (
    get_core_rules_index,
    get_core_rules_page,
    search_for_substring,
)

DEFAULT_PAGE_SIZE = 2000
DEFAULT_SEARCH_OCCUR = 5
mcp = MCPServer("40K Rules Exposer")


@mcp.tool()
def core_rules(
    page: Annotated[int, Field(ge=0)],
    page_size: Annotated[int, Field(gt=0)] = DEFAULT_PAGE_SIZE,
) -> str:
    """Read paginated Warhammer 40k Core Rules."""
    try:
        return get_core_rules_page(page=page, page_size=page_size)
    except ValueError as e:
        raise ToolError(e) from e


@mcp.tool()
def core_rules_index(page_size: Annotated[int, Field(gt=0)] = DEFAULT_PAGE_SIZE) -> str:
    """List Core Rules section names and their starting page."""
    return get_core_rules_index(page_size)


@mcp.tool()
def core_rules_search(
    sub: Annotated[str, Field(min_length=3)],
    page_size: Annotated[int, Field(gt=0)] = DEFAULT_PAGE_SIZE,
    max_occur: Annotated[int, Field(gt=0, lt=10)] = DEFAULT_SEARCH_OCCUR,
) -> str:
    """**Exact** case-insensitive search for substring ``sub`` in the Core Rules.

    Returns at most ``max_occur`` occurences and a bit of context for each."""
    return search_for_substring(sub, page_size, max_occur)


def main() -> None:
    mcp.run("stdio")
