"""The ElevenLabs API key lives in Windows Credential Manager, never in a file or a log."""
import keyring

SERVICE = "VoxDesk"
USER = "elevenlabs_api_key"


def get_key():
    try:
        return keyring.get_password(SERVICE, USER)
    except Exception:
        return None


def set_key(k: str) -> None:
    keyring.set_password(SERVICE, USER, k.strip())


def clear_key() -> None:
    try:
        keyring.delete_password(SERVICE, USER)
    except Exception:
        pass


def masked() -> str:
    k = get_key()
    return f"{k[:3]}…{k[-4:]}" if k else ""
