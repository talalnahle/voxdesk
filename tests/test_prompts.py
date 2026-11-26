import copy


def cfg(**kw):
    from voxdesk import config
    c = copy.deepcopy(config.DEFAULTS)
    c.update(kw)
    return c


def test_render_fills_owner_and_keeps_call_variables():
    from voxdesk import prompts
    out = prompts.render(cfg(owner_name="Alex"))
    assert "Alex" in out and "{owner_name}" not in out
    assert "{{task}}" in out and "{{direction}}" in out and "{{contact}}" in out
    assert "end the call" in out
    assert "AI assistant" in out


def test_render_custom_prompt_and_empty_owner():
    from voxdesk import prompts
    out = prompts.render(cfg(owner_name="", prompt="Be brief. Owner: {owner_name}. Job: {task}"))
    assert "Owner: the owner." in out
    assert "Job: {{task}}" in out
    assert "end the call" in out          # the call rules are always appended


def test_greeting():
    from voxdesk import prompts
    assert prompts.greeting(cfg(owner_name="Alex")) == "Hi, this is Alex's assistant. How can I help you?"
    c = cfg(owner_name="Alex")
    c["inbound"]["greeting"] = "Hello from {owner_name}'s desk"
    assert prompts.greeting(c) == "Hello from Alex's desk"
