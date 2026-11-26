import json

import pytest


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("VOXDESK_DATA", str(tmp_path))
    return tmp_path


def test_load_creates_defaults(data_dir):
    from voxdesk import config
    cfg = config.load()
    assert cfg == config.DEFAULTS
    assert (data_dir / "config.json").exists()


def test_broken_config_backed_up(data_dir):
    from voxdesk import config
    (data_dir / "config.json").write_text("{not json", encoding="utf-8")
    cfg = config.load()
    assert cfg == config.DEFAULTS
    assert (data_dir / "config.bad.json").exists()


def test_merge_new_keys(data_dir):
    from voxdesk import config
    saved = json.loads(json.dumps(config.DEFAULTS))
    del saved["inbound"]["answer_groups"]
    saved["owner_name"] = "Alex"
    (data_dir / "config.json").write_text(json.dumps(saved), encoding="utf-8")
    cfg = config.load()
    assert cfg["inbound"]["answer_groups"] is False
    assert cfg["owner_name"] == "Alex"


def test_defaults_values():
    from voxdesk import config
    d = config.DEFAULTS
    assert d["service_on_at_launch"] is True and d["autostart"] is True
    assert d["max_call_seconds"] == 60 and d["hold_music"] is False
    assert d["inbound"]["mode"] == "all" and d["inbound"]["ring_seconds_before_answer"] == 4
    assert d["inbound"]["answer_groups"] is False


def test_masked_key(monkeypatch):
    from voxdesk import secrets
    monkeypatch.setattr(secrets, "get_key", lambda: "sk_test_fake_1234")
    assert secrets.masked() == "sk_…1234"
    monkeypatch.setattr(secrets, "get_key", lambda: None)
    assert secrets.masked() == ""


def test_concurrent_load_save_never_loses_settings(data_dir):
    import threading
    from voxdesk import config
    cfg = config.load()
    cfg["owner_name"] = "Alex"
    cfg["inbound"]["mode"] = "listed"
    config.save(cfg)
    errors, stop = [], threading.Event()

    def reader():
        while not stop.is_set():
            try:
                c = config.load()
                if c["owner_name"] != "Alex" or c["inbound"]["mode"] != "listed":
                    errors.append("lost settings")
            except Exception as e:
                errors.append(repr(e))

    readers = [threading.Thread(target=reader) for _ in range(3)]
    for t in readers:
        t.start()
    try:
        for _ in range(200):
            config.save(cfg)
    except Exception as e:
        errors.append(repr(e))
    stop.set()
    for t in readers:
        t.join()
    assert errors == []
    assert not (data_dir / "config.bad.json").exists()
