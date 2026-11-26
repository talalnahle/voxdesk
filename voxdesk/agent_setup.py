"""Create / update the user's own ElevenLabs agent through the REST API."""
import httpx

from . import config, prompts

API = "https://api.elevenlabs.io/v1"
TTS_MODEL = "eleven_v4_turbo"
LLM = "gemini-3.5-flash"


def _client(key):
    return httpx.Client(base_url=API, headers={"xi-api-key": key}, timeout=30)


def _error(r) -> str:
    try:
        d = r.json().get("detail")
        if isinstance(d, dict):
            return d.get("message") or str(d)
        return str(d or r.text)[:300]
    except Exception:
        return r.text[:300]


def check_key(key):
    """(ok, message). Needs the convai and voices read permissions."""
    if not key or not key.strip():
        return False, "Enter an API key."
    with _client(key.strip()) as c:
        r = c.get("/convai/agents", params={"page_size": 1})
        if r.status_code == 401:
            return False, f"Key rejected: {_error(r)}"
        if r.status_code >= 400:
            return False, f"ElevenLabs agents API: {_error(r)}"
        r = c.get("/voices")
        if r.status_code >= 400:
            return False, f"Voices API: {_error(r)} (give the key 'Voices: read')"
    return True, "Key works."


def list_voices(key):
    with _client(key) as c:
        r = c.get("/voices")
        r.raise_for_status()
        voices = r.json().get("voices", [])
    order = {"cloned": 0, "professional": 0, "generated": 1}
    voices.sort(key=lambda v: (order.get(v.get("category"), 2), v.get("name", "").lower()))
    return [{"id": v["voice_id"], "name": v.get("name", ""), "category": v.get("category", "")}
            for v in voices]


def _tool(name, **params):
    return {"type": "system", "name": name, "params": {"system_tool_type": name, **params}}


def agent_body(cfg) -> dict:
    langs = [l for l in (cfg.get("languages") or ["en"]) if l] or ["en"]
    tools = {"end_call": _tool("end_call")}
    if len(langs) > 1:
        tools["language_detection"] = _tool("language_detection", only_at_conversation_start=False)
    owner = (cfg.get("owner_name") or "").strip() or "Owner"
    return {
        "name": f"VoxDesk - {owner}",
        "tags": ["voxdesk"],
        "conversation_config": {
            "asr": {"quality": "high", "user_input_audio_format": "pcm_16000"},
            "tts": {"model_id": TTS_MODEL, "voice_id": cfg.get("voice_id") or None,
                    "agent_output_audio_format": "pcm_16000", "optimize_streaming_latency": 3},
            "conversation": {"max_duration_seconds": int(cfg.get("max_call_seconds", 60))},
            "agent": {
                "first_message": "{{greeting}}",
                "language": langs[0],
                "prompt": {"prompt": prompts.render(cfg), "llm": LLM, "temperature": 0.4,
                           "built_in_tools": tools},
            },
            "language_presets": {l: {"overrides": {"agent": {"language": l}}} for l in langs[1:]},
        },
        "platform_settings": {"auth": {"enable_auth": True}},
    }


def create_or_update_agent(cfg, key) -> str:
    """Creates the agent on first run, updates it afterwards. Saves agent_id to the config."""
    body = agent_body(cfg)
    with _client(key) as c:
        if cfg.get("agent_id"):
            r = c.patch(f"/convai/agents/{cfg['agent_id']}", json=body)
            if r.status_code == 404:            # deleted on the website: make a new one
                cfg["agent_id"] = ""
            elif r.status_code >= 400:
                raise RuntimeError(f"Could not update the agent: {_error(r)}")
        if not cfg.get("agent_id"):
            r = c.post("/convai/agents/create", json=body)
            if r.status_code >= 400:
                raise RuntimeError(f"Could not create the agent: {_error(r)}")
            cfg["agent_id"] = r.json()["agent_id"]
    config.save(cfg)
    return cfg["agent_id"]
