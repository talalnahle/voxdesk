# VoxDesk: design

## Intent
Turn the personal "callbridge" prototype (an ElevenLabs voice agent that answers and places WhatsApp Desktop and Phone Link calls on a Windows PC) into a public, open-source Windows app on the author's GitHub. It shows what can be built. It is not a product for sale, and it is not meant to get around WhatsApp's terms or any law.

## Goals
- An English Windows app named **VoxDesk**: a tray icon plus a modern window (Dashboard, Calls, Settings, Setup).
- The user enters their own ElevenLabs API key, which is stored in Windows Credential Manager (keyring) and never in a file. The app has a step-by-step guide for getting a key and the permissions it needs.
- A setup wizard creates the user's own ElevenLabs agent with a **neutral English prompt** ("Hi, this is {owner}'s assistant…"), a voice picked from the user's ElevenLabs voices, and the languages to follow.
- Autostart with Windows, with the service on at launch (both can be changed in Settings).
- Lines:
  - WhatsApp Desktop: inbound and outbound.
  - Phone Link: inbound. Outbound is labelled *experimental*, because Phone Link moves the audio back to the phone a few seconds after "Transfer to PC".
- Everything the prototype does is kept:
  - Calls are capped at max_call_seconds.
  - The call closes by itself after the goodbye (WhatsApp: medium-size window, one click, then End call; Phone Link: End).
  - Group calls are skipped.
  - The transcript and summary are sent to a WhatsApp number after each call.
  - Hold music is optional.
  - The mode is all, listed or off.
  - Each call runs in its own child process.
- An MCP server with the tools place_call, list_calls, get_transcript, get_status, set_service and set_mode.
  - stdio for Claude Desktop/Code, Gemini CLI and Antigravity.
  - An optional streamable-HTTP mode with a bearer token for ChatGPT through the user's own tunnel. It is off by default.
- A README covering how it works (with a diagram), VB-Cable setup (a link only, not bundled, because of its license), the API key guide, MCP config snippets and a strong **Disclaimer**. MIT license. A PyInstaller .exe on GitHub Releases.

## Non-goals and anti-goals
- No WhatsApp Business/Meta API and no cloud telephony in v1.
- Never commit secrets, phone numbers, names or call logs. No personal defaults in the repo.
- No bundled third-party drivers.

## Architecture
- `voxdesk/engine/`: the audio, the session and the line drivers (whatsapp.py, phonelink.py), ported from callbridge.
- `voxdesk/service.py`: the listener loop in a background thread, plus a local control API (HTTP on 127.0.0.1 with a random token kept in the user's app data folder).
- `voxdesk/app.py`: the pywebview window (an HTML/CSS/JS UI in `voxdesk/ui/`) and the pystray tray icon.
- `voxdesk/mcp_server.py`: talks to the running app through the control API.
- `voxdesk/agent_setup.py`: creates or updates the ElevenLabs agent through the API.
- User data lives in %APPDATA%\VoxDesk (config.json, calls/, logs/). The repo holds only code and docs.

## Approaches considered
- **UI: pywebview + HTML (chosen).** It gives the best design freedom at a small size and uses WebView2, which is already on Windows 11.
- PySide6: heavy, about 100 MB.
- CustomTkinter: limited design.

## Left to the builder
The visual style, icon art, exact wording of the README and error handling details.
