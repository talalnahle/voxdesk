# Connecting AI assistants (MCP)

VoxDesk includes an [MCP](https://modelcontextprotocol.io) server. With it an AI assistant can:

| Tool | What it does |
|---|---|
| `get_status` | Is the service on? Is a call in progress? Which lines are available? |
| `place_call(number, task, channel="whatsapp")` | Calls a number and lets the voice assistant do the task |
| `list_calls(limit=10)` | Recent calls with their ids |
| `get_transcript(call_id)` | The full transcript of a call |
| `set_service(on)` | Turns answering calls on or off |
| `set_mode(mode)` | `all`, `listed` (contacts only) or `off` |

**The VoxDesk app must be running.** The MCP server is a thin client of the app's local API (`127.0.0.1`, random token in `%APPDATA%\VoxDesk\control.json`).

Below, `VOXDESK_MCP` means:

- packaged app: the full path of `voxdesk-mcp.exe` (next to `VoxDesk.exe`), with no arguments;
- from source: `python` with the argument `C:\path\to\voxdesk\voxdesk_mcp.py`.

**Settings › Connect an AI assistant** in the app shows the exact snippet for your install.

> Placing calls costs ElevenLabs minutes and reaches real people. Most clients ask you to approve each tool call. Keep that on.

## Claude Desktop

Edit `%APPDATA%\Claude\claude_desktop_config.json` (Settings › Developer › Edit config):

```json
{
  "mcpServers": {
    "voxdesk": { "command": "C:\\Tools\\VoxDesk\\voxdesk-mcp.exe" }
  }
}
```

Restart Claude Desktop. From source:

```json
{ "mcpServers": { "voxdesk": { "command": "python", "args": ["C:\\code\\voxdesk\\voxdesk_mcp.py"] } } }
```

## Claude Code

```powershell
claude mcp add voxdesk -- "C:\Tools\VoxDesk\voxdesk-mcp.exe"
```

## Gemini CLI

Add to `%USERPROFILE%\.gemini\settings.json`:

```json
{
  "mcpServers": {
    "voxdesk": { "command": "C:\\Tools\\VoxDesk\\voxdesk-mcp.exe" }
  }
}
```

## Antigravity

Open the agent panel menu › **MCP Servers** › **Manage MCP Servers** › **View raw config**, and add the same entry to `mcp_config.json`:

```json
{
  "mcpServers": {
    "voxdesk": { "command": "C:\\Tools\\VoxDesk\\voxdesk-mcp.exe", "args": [] }
  }
}
```

## ChatGPT (remote MCP over HTTPS)

ChatGPT only connects to MCP servers on the internet, so you need the HTTP mode and a tunnel. Only do this if you understand the risk: anyone with the URL **and** the token could place calls.

1. Start the HTTP server (it creates a random token in `%APPDATA%\VoxDesk\config.json` under `mcp.http_token`):

   ```powershell
   voxdesk-mcp.exe --http --port 8765
   ```

2. Expose it with a tunnel you trust, for example `cloudflared tunnel --url http://127.0.0.1:8765`.
3. In ChatGPT: **Settings › Apps & Connectors › Advanced › Developer mode**, then **Create** a connector with the URL `https://<your-tunnel>/mcp` and the header `Authorization: Bearer <mcp.http_token>`, if your plan lets you set it. If it doesn't, put an authenticating proxy in front of the tunnel instead.
4. Stop the tunnel when you're done.

## Example prompts

- *"Is VoxDesk listening?"*
- *"Call +46 70 174 06 50 on WhatsApp. Tell them the parcel arrives Friday between 10 and 12 and ask if someone will be home."*
- *"Show me the last three calls and summarise what each caller wanted."*
- *"Stop answering calls for the next hour."* (`set_service(false)`; the assistant can't schedule, so turn it back on yourself)
