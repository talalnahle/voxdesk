SAMPLE = """[15:43:39] info: whatsapp outbound call with Sam | task: remind about the meeting
[15:44:05] them: Hello?
[15:44:06] agent: [happy] Hi, this is Alex's assistant. [slow] Can you hear me?
[15:44:20] them: Yes.
[15:44:35] agent: Great, see you tomorrow. Bye!
[15:44:42] info: agent ended the call
[15:44:42] info: conversation id: conv_123
"""


def test_format_message():
    from voxdesk.engine.calls import format_message
    msg = format_message(SAMPLE, "whatsapp", "outbound", "Sam", "Reminder call.")
    assert msg.splitlines()[0] == "📞 Outbound WhatsApp call — Sam"
    assert "15:43 · ⏱ 0:30" in msg
    assert "Summary: Reminder call." in msg
    assert "— Transcript —" in msg
    assert "🤖 Assistant: Hi, this is Alex's assistant. Can you hear me?" in msg
    assert "👤 Sam: Yes." in msg
    assert "[happy]" not in msg and "[slow]" not in msg


def test_format_message_empty_call():
    from voxdesk.engine.calls import format_message
    msg = format_message("[10:00:00] info: cellular inbound call with Private number | task: x\n",
                         "cellular", "inbound", "Private number", "")
    assert msg.splitlines()[0] == "📞 Inbound cellular call — Private number"
    assert "Summary:" not in msg
    assert "(nothing was said)" in msg


def test_parse_conversation_id():
    from voxdesk.engine.calls import conversation_id
    assert conversation_id(SAMPLE) == "conv_123"
    assert conversation_id("nothing") == ""
