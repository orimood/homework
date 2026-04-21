import pandas as pd
import pytest
from parser import parse_chat


SIMPLE_CHAT = (
    "[01/01/2024, 10:00:00] Alice: Hello everyone\n"
    "[01/01/2024, 10:01:30] Bob: Hey Alice!\n"
    "[01/01/2024, 10:02:15] Charlie: Morning\n"
)

MULTILINE_CHAT = (
    "[01/01/2024, 10:00:00] Alice: Hey everyone\n"
    "this is a continuation\n"
    "and another line\n"
    "[01/01/2024, 10:01:00] Bob: Hi\n"
)

MEDIA_CHAT = (
    "[01/01/2024, 10:00:00] Alice: image omitted\n"
    "[01/01/2024, 10:01:00] Bob: video omitted\n"
    "[01/01/2024, 10:02:00] Alice: audio omitted\n"
    "[01/01/2024, 10:03:00] Bob: sticker omitted\n"
    "[01/01/2024, 10:04:00] Alice: GIF omitted\n"
    "[01/01/2024, 10:05:00] Bob: <Media omitted>\n"
)

DELETED_CHAT = (
    "[01/01/2024, 10:00:00] Alice: This message was deleted\n"
    "[01/01/2024, 10:01:00] Bob: You deleted this message\n"
    "[01/01/2024, 10:02:00] Charlie: Just a normal message\n"
)

SYSTEM_CHAT = (
    '[01/01/2024, 10:00:00] ono: \u200eAlice created group "Hikers"\n'
    "[01/01/2024, 10:01:00] ono: \u200eAlice added Bob\n"
    "[01/01/2024, 10:02:00] ono: \u200eMessages and calls are end-to-end encrypted. "
    "No one outside of this chat can read or listen to them.\n"
    "[01/01/2024, 10:03:00] Alice: First real message\n"
)

# Also test the old-style (no sender) system messages
SYSTEM_NOSENDER_CHAT = (
    '[01/01/2024, 10:00:00] Alice created group "Hikers"\n'
    "[01/01/2024, 10:01:00] Alice: Hello!\n"
)


class TestSimpleMessages:
    def test_row_count(self):
        df = parse_chat(SIMPLE_CHAT)
        assert len(df) == 3

    def test_senders(self):
        df = parse_chat(SIMPLE_CHAT)
        assert list(df["sender"]) == ["Alice", "Bob", "Charlie"]

    def test_messages(self):
        df = parse_chat(SIMPLE_CHAT)
        assert df.iloc[0]["message"] == "Hello everyone"

    def test_timestamps(self):
        df = parse_chat(SIMPLE_CHAT)
        assert df.iloc[0]["timestamp"] == pd.Timestamp("2024-01-01 10:00:00")
        assert df.iloc[1]["timestamp"] == pd.Timestamp("2024-01-01 10:01:30")

    def test_no_media_or_system(self):
        df = parse_chat(SIMPLE_CHAT)
        assert not df["is_media"].any()
        assert not df["is_deleted"].any()
        assert not df["is_system"].any()


class TestMultiline:
    def test_row_count(self):
        df = parse_chat(MULTILINE_CHAT)
        assert len(df) == 2

    def test_multiline_content(self):
        df = parse_chat(MULTILINE_CHAT)
        assert df.iloc[0]["message"] == "Hey everyone\nthis is a continuation\nand another line"

    def test_second_message(self):
        df = parse_chat(MULTILINE_CHAT)
        assert df.iloc[1]["message"] == "Hi"


class TestMediaDetection:
    def test_all_media_detected(self):
        df = parse_chat(MEDIA_CHAT)
        assert df["is_media"].all()

    def test_media_types(self):
        df = parse_chat(MEDIA_CHAT)
        expected = ["image", "video", "audio", "sticker", "gif", "media"]
        assert list(df["media_type"]) == expected


class TestDeleted:
    def test_deleted_detected(self):
        df = parse_chat(DELETED_CHAT)
        assert df.iloc[0]["is_deleted"] == True
        assert df.iloc[1]["is_deleted"] == True

    def test_normal_not_deleted(self):
        df = parse_chat(DELETED_CHAT)
        assert df.iloc[2]["is_deleted"] == False


class TestSystemMessages:
    def test_system_flagged(self):
        df = parse_chat(SYSTEM_CHAT)
        assert df.iloc[0]["is_system"] == True
        assert df.iloc[1]["is_system"] == True
        assert df.iloc[2]["is_system"] == True

    def test_system_has_group_sender(self):
        """iOS system msgs have the group name as sender."""
        df = parse_chat(SYSTEM_CHAT)
        for i in range(3):
            assert df.iloc[i]["sender"] == "ono"

    def test_regular_after_system(self):
        df = parse_chat(SYSTEM_CHAT)
        assert df.iloc[3]["is_system"] == False
        assert df.iloc[3]["sender"] == "Alice"

    def test_nosender_system(self):
        """System msgs without colon-space are also detected."""
        df = parse_chat(SYSTEM_NOSENDER_CHAT)
        assert df.iloc[0]["is_system"] == True
        assert df.iloc[0]["sender"] is None
        assert df.iloc[1]["is_system"] == False


class TestEmptyFile:
    def test_empty_string(self):
        df = parse_chat("")
        assert len(df) == 0
        assert list(df.columns) == [
            "timestamp", "sender", "message", "is_media",
            "media_type", "is_deleted", "is_system",
        ]

    def test_whitespace_only(self):
        df = parse_chat("   \n\n  ")
        assert len(df) == 0


class TestBOM:
    def test_bom_prefix(self):
        content = "\ufeff" + SIMPLE_CHAT
        df = parse_chat(content)
        assert len(df) == 3
        assert df.iloc[0]["sender"] == "Alice"


class TestSchema:
    def test_column_names(self):
        df = parse_chat(SIMPLE_CHAT)
        expected = ["timestamp", "sender", "message", "is_media",
                    "media_type", "is_deleted", "is_system"]
        assert list(df.columns) == expected

    def test_timestamp_dtype(self):
        df = parse_chat(SIMPLE_CHAT)
        assert pd.api.types.is_datetime64_any_dtype(df["timestamp"])

    def test_bool_dtypes(self):
        df = parse_chat(SIMPLE_CHAT)
        assert df["is_media"].dtype == bool
        assert df["is_deleted"].dtype == bool
        assert df["is_system"].dtype == bool


class TestLTRMarkLines:
    def test_ltr_prefixed_lines_parsed(self):
        content = (
            "[01/01/2024, 10:00:00] Alice: First msg\n"
            "\u200e[01/01/2024, 10:01:00] Alice: Lmao \u200eimage omitted\n"
            "[01/01/2024, 10:02:00] Bob: Normal msg\n"
        )
        df = parse_chat(content)
        assert len(df) == 3
        assert df.iloc[1]["is_media"] == True
        assert df.iloc[1]["media_type"] == "image"


class TestUnicodeSenders:
    def test_emoji_sender(self):
        content = "[01/01/2024, 10:00:00] Maya 🌟: Hey!\n"
        df = parse_chat(content)
        assert df.iloc[0]["sender"] == "Maya 🌟"

    def test_phone_number_sender(self):
        content = "[01/01/2024, 10:00:00] +972 50-123-4567: Hi there\n"
        df = parse_chat(content)
        assert df.iloc[0]["sender"] == "+972 50-123-4567"
