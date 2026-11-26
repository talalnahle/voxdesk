def test_chat_matches_rules():
    from voxdesk.engine.whatsapp import chat_matches
    num = "+46 70 174 06 50"
    assert chat_matches("+46 70 174 06 50", num)                       # unsaved number
    assert chat_matches("Sam Doe", num, names=["sam doe"])              # saved contact we know
    assert chat_matches("@me (You)", num, self_chat=True)               # message to yourself
    assert not chat_matches("@me (You)", num)                           # ...only when asked
    assert not chat_matches("Someone Else", num, names=["Sam Doe"])
    assert not chat_matches("", num)


def test_opened_chat_must_change_or_match():
    from voxdesk.engine.whatsapp import chat_confirmed
    num = "+46 70 174 06 50"
    assert chat_confirmed("Old chat", "New chat", num)                  # the link opened a chat
    assert not chat_confirmed("Old chat", "Old chat", num)              # still the old one
    assert chat_confirmed("Sam", "Sam", num, names=["Sam"])             # target was already open
    assert not chat_confirmed("Old chat", None, num)                    # nothing open


def test_message_box_belongs_to_chat():
    from voxdesk.engine.whatsapp import box_belongs
    assert box_belongs("Type a message to @me", "@me (You)")          # self chat drops "(You)"
    assert box_belongs("Type a message to Sam Doe", "Sam Doe")
    assert not box_belongs("Type a message to Someone", "Sam Doe")
    assert box_belongs("Type a message", None)                         # no title to compare
