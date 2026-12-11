from mcp.server import MCPServer

from _40k_mcp.core_rules import (
    DEFAULT_PAGE_SIZE,
    get_core_rules_index,
    get_core_rules_page,
)

mcp = MCPServer("40K Rules Exposer")


@mcp.resource("core://{page}{?page_size}", mime_type="text/plain")
def core_rules(page: str, page_size: int = DEFAULT_PAGE_SIZE) -> str:
    """Read paginated Warhammer 40k Core Rules (1-based page number)."""
    return get_core_rules_page(page=page, page_size=page_size)


@mcp.resource("core://index{?page_size}", mime_type="text/plain")
def core_rules_sections(page_size: int = DEFAULT_PAGE_SIZE) -> str:
    """List Core Rules section names and their starting page."""
    return get_core_rules_index(page_size)
