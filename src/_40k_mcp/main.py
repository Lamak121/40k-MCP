from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from _40k_mcp.core_rules import get_core_rules_index, get_core_rules_page

DEFAULT_PAGE_SIZE = 2000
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


if __name__ == "__main__":
    mcp.run("stdio")
