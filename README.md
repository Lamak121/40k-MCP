# 40k MCP

A local `stdio` MCP server for Warhammer 40,000 rules.

## MCP Configuration (`mcp.json`)

Add the following entry to your MCP client configuration, replacing `/path/to/40k-mcp` with the absolute path to your local clone:

```json
{
  "mcpServers": {
    "40k-mcp": {
      "command": "uv",
      "args": [
        "run",
        "--directory",
        "/path/to/40k-mcp",
        "40k-mcp"
      ]
    }
  }
}
```
