from workshop_agent.tools.transcribe import format_timestamp


def test_format_timestamp():
    assert format_timestamp(0) == "00:00"
    assert format_timestamp(75.4) == "01:15"
    assert format_timestamp(3725) == "1:02:05"