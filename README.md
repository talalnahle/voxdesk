# VoxDesk

**An AI voice assistant that answers and places your phone calls from a Windows PC, using your own ElevenLabs voice agent.**

VoxDesk sits in the Windows tray. When a WhatsApp call (or a cellular call through Microsoft Phone Link) comes in, it picks up, and an [ElevenLabs](https://elevenlabs.io) conversational agent talks to the caller: it greets them, takes a message, follows the language they speak, says goodbye and hangs up. You get the summary and the full transcript afterwards. You can also ask it to call someone with a task ("confirm tomorrow's 1 pm meeting"), from the app or from an AI assistant such as Claude, Gemini, Antigravity or ChatGPT through MCP.

<p align="center">
  <img src="docs/screenshots/dashboard.png" width="270" alt="Dashboard: the service is listening, both lines are running, and there is a form for a new call">
  <img src="docs/screenshots/transcript.png" width="270" alt="A call transcript: the assistant takes a message from a caller">
  <img src="docs/screenshots/settings.png" width="270" alt="Settings: name, voice and the languages the assistant speaks">
</p>
<p align="center"><sub>Dashboard · a call transcript · settings (demo data)</sub></p>

It is an open-source experiment that shows what can be built by joining a voice agent, desktop automation and a virtual audio cable. **Read the [disclaimer](#disclaimer) before you use it.**

---

## What it does

- **Answers incoming calls** on WhatsApp Desktop and on Phone Link (your phone's SIM line), for everyone, only your contacts, or nobody.
- **Places calls** with a task you type, on WhatsApp. Cellular outbound is experimental (see [Known limitations](#known-limitations)).
- **Speaks in any voice in your ElevenLabs account**, including your own cloned voice, and switches language with the caller.
- **Neutral, honest default prompt.** The assistant says it is an AI assistant when asked, and never invents facts or promises.
- **Short calls that end themselves.** There is a time limit (60 s by default), and the assistant hangs up after its goodbye.
- **Transcripts** for every call in the app, optionally sent to your own WhatsApp.
- **Skips WhatsApp group calls** (you can change this).
- **MCP server** so AI assistants can check the status, place calls and read transcripts.
- Starts with Windows, lives in the tray, and keeps your API key in Windows Credential Manager.

## How it works

```mermaid
flowchart LR
    Caller((Caller)) <-->|WhatsApp / cellular| App[WhatsApp Desktop<br/>or Phone Link]
    App -->|call audio| Spk[Your speakers]
    Spk -->|WASAPI loopback| VD[VoxDesk]
    VD <-->|"16 kHz audio (WebSocket)"| EL[ElevenLabs agent]
    VD -->|agent voice| Cable[VB-Cable<br/>CABLE Input]
    Cable -->|CABLE Output = microphone| App
    AI[Claude · Gemini · Antigravity · ChatGPT] -->|MCP| VD
```

1. **Detect and answer.** VoxDesk watches WhatsApp Desktop and the Windows call notification of Phone Link with Windows UI Automation, the accessibility API that screen readers use. When a call rings, it waits a few rings and presses *Accept*.
2. **Hear the caller.** Call audio is played on your speakers. VoxDesk captures it with WASAPI loopback and streams it to your ElevenLabs agent.
3. **Speak.** The agent's voice is played into [VB-Audio Virtual Cable](https://vb-audio.com/Cable/). The cable's output is the call's microphone, so the caller hears the agent.
4. **Hang up and report.** When the agent ends the conversation (or the time limit is reached), VoxDesk presses *End call*, saves the transcript and fetches the summary from ElevenLabs.

Each call runs in its own child process, so a problem in the audio stack can never stop the app.

## Requirements

| | |
|---|---|
| OS | Windows 10/11 (64-bit) |
| ElevenLabs | An account and an API key with **Agents: Write**, **Voices: Read**, **Text to Speech** ([how to get one](docs/SETUP.md#1-elevenlabs-api-key)). Calls use your ElevenLabs agent minutes. |
| Audio | [VB-Audio Virtual Cable](https://vb-audio.com/Cable/) (free, donationware) |
| WhatsApp | [WhatsApp Desktop](https://apps.microsoft.com/detail/9NKSQGP7F2NH) from the Microsoft Store, linked to your phone, **in English** |
| Cellular (optional) | Microsoft Phone Link with calls enabled and the phone paired over Bluetooth |

## Install

**Option A: download.** Get `VoxDesk-x.y.z-win64.zip` from [Releases](../../releases), unzip it anywhere, and run `VoxDesk.exe`.

**Option B: from source** (Python 3.11+):

```powershell
git clone https://github.com/talalnahle/voxdesk.git
cd voxdesk
python -m pip install -r requirements.txt
pythonw VoxDesk.pyw
```

Then follow the **Setup** tab: it walks you through the [four steps](docs/SETUP.md) (API key, audio, create your assistant, turn it on).

<p align="center"><img src="docs/screenshots/setup.png" width="320" alt="The Setup tab: step-by-step guide to add the ElevenLabs API key and route the audio"></p>

## Using it

- **Tray icon:** green means listening, grey means off. Double-click opens the window. Closing the window keeps VoxDesk running in the tray. Use *Quit* in the tray menu to exit.
- **Dashboard:** turn the service on or off, choose who gets answered, and start a new call with a task.
- **Calls:** every call with its transcript.
- **Settings:** your name, voice, languages, greeting, the prompt, call length, group calls, transcript to WhatsApp, autostart, and the MCP config snippet.

Your data (settings, transcripts, logs) lives in `%APPDATA%\VoxDesk`. The API key is in Windows Credential Manager under `VoxDesk`.

### The prompt

The built-in prompt is neutral. It introduces the assistant as *"{your name}'s assistant"*, keeps replies short, follows the caller's language, is honest about being an AI, never invents commitments, and ends the call politely. You can replace it in **Settings › Instructions**. `{owner_name}` and `{task}` are filled in for you. Rules for ending the call are always added, so calls cannot run on.

## Connect an AI assistant (MCP)

VoxDesk ships an MCP server with six tools: `get_status`, `place_call`, `list_calls`, `get_transcript`, `set_service` and `set_mode`. With it you can say *"Call +46 70 174 06 50 on WhatsApp and confirm Friday's delivery window"* to Claude, and then *"What did they say?"*.

Quick start for Claude Desktop (`%APPDATA%\Claude\claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "voxdesk": { "command": "C:\\path\\to\\VoxDesk\\voxdesk-mcp.exe" }
  }
}
```

Setup for **Claude Code, Gemini CLI, Antigravity and ChatGPT** is in [docs/MCP.md](docs/MCP.md). The app must be running. The MCP server only talks to it through a local, token-protected API on `127.0.0.1`.

## Known limitations

- **Outbound cellular calls are experimental.** On calls you place from the PC, Phone Link moves the audio back to the phone a few seconds after *Transfer to PC*, so the other side may not hear the assistant. Incoming Phone Link calls work. Use WhatsApp for outbound calls.
- **English UI only for WhatsApp/Phone Link.** VoxDesk finds buttons by their names ("Accept call", "End call"). Other UI languages or a big redesign of those apps will need updated names in `voxdesk/engine/`.
- **WhatsApp outbound needs the chat to open.** Before dialing or sending a transcript, VoxDesk checks that WhatsApp opened the chat for that number. If the same chat was already open and the contact is saved under a name VoxDesk doesn't know, the call is refused; add the person in contacts or open another chat first.
- **One call at a time.** A second call while one is in progress is left ringing for you.
- **Your PC must be on and unlocked**, with WhatsApp Desktop running.
- Call audio quality depends on your speakers being the default output device (VoxDesk listens to the default speakers).

## Privacy and security

- Your ElevenLabs key is stored with the Windows Credential Manager (via `keyring`), never in a file, a log or this repository.
- Audio and transcripts go only to **your** ElevenLabs account. Transcripts are kept locally in `%APPDATA%\VoxDesk\calls`.
- The control API listens on `127.0.0.1` only and needs a random token that is regenerated at every start.
- The optional MCP HTTP mode (for ChatGPT) is off by default and needs a bearer token.

## Disclaimer

VoxDesk is an **educational, open-source project** that explores what is technically possible with voice agents and desktop automation. It is provided "as is", without warranty of any kind (see [LICENSE](LICENSE)).

- VoxDesk is **not affiliated with, endorsed by, or connected to** WhatsApp, Meta, Microsoft, ElevenLabs, VB-Audio or any other company named here. All trademarks belong to their owners.
- Automating WhatsApp Desktop or Phone Link may be against their terms of service. **You** are responsible for how you use VoxDesk, including complying with the terms of every service involved and with the laws where you and the people you call are.
- Many countries require that people are **told when they are talking to an AI**, and limit **recording** and **automated calls**. The default prompt tells callers it is an AI assistant when asked. Do not change it to deceive people.
- Do not use VoxDesk for spam, harassment, fraud, impersonating someone without their consent, or any unlawful purpose. Only clone a voice you have the right to use.
- The authors accept **no responsibility or liability** for any damage, account restriction, cost or legal consequence that results from using this software.

## Contributing

Issues and pull requests are welcome. Run the tests with `python -m pip install -r requirements-dev.txt` and then `python -m pytest`. Before you push, run `python scripts/scan_secrets.py`: it refuses API keys, real phone numbers and anything in your private `scan_blocklist.txt`.

## License

[MIT](LICENSE)
