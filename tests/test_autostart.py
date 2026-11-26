def test_enable_disable_roundtrip():
    from voxdesk import autostart
    name = "VoxDeskTest_pytest"
    try:
        autostart.enable('"C:\\fake\\VoxDesk.exe"', name=name)
        assert autostart.is_enabled(name=name) is True
        assert autostart.command(name=name) == '"C:\\fake\\VoxDesk.exe"'
    finally:
        autostart.disable(name=name)
    assert autostart.is_enabled(name=name) is False
    autostart.disable(name=name)            # disabling twice is fine
