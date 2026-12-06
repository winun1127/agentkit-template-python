# agentkit-mcp

AgentKit local MCP (stdio) server backed by `agentkit-core`.

```json
{
  "mcpServers": {
    "agentkit": {
      "command": "uvx",
      "args": ["agentkit-mcp"],
      "env": { "AGENTKIT_API_KEY": "<api-key>" }
    }
  }
}
```
