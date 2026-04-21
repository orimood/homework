"""
WhatsApp iOS chat export parser.

Handles _chat.txt files with the format:
    [DD/MM/YYYY, HH:MM:SS] Sender: message
    [DD/MM/YYYY, HH:MM:SS] System event text

Produces a pandas DataFrame with columns:
    timestamp, sender, message, is_media, media_type, is_deleted, is_system
"""

import re
from datetime import datetime

import pandas as pd

LINE_RE = re.compile(
    r"^\[(\d{1,2}/\d{1,2}/\d{4}),\s(\d{1,2}:\d{2}:\d{2})\]\s(.+)$"
)

MEDIA_PATTERNS = [
    ("image", re.compile(r"image omitted", re.IGNORECASE)),
    ("video", re.compile(r"video omitted", re.IGNORECASE)),
    ("audio", re.compile(r"audio omitted", re.IGNORECASE)),
    ("sticker", re.compile(r"sticker omitted", re.IGNORECASE)),
    ("gif", re.compile(r"GIF omitted", re.IGNORECASE)),
    ("media", re.compile(r"<Media omitted>", re.IGNORECASE)),
]

DELETED_RE = re.compile(
    r"This message was deleted|You deleted this message", re.IGNORECASE
)

# Unicode markers iOS WhatsApp inserts
LTR_MARK = "\u200e"

# System message indicators — messages starting with LTR mark that contain these
SYSTEM_KEYWORDS = [
    "created this group",
    "created group",
    "added you",
    "added",
    "removed",
    "left",
    "changed the subject",
    "changed the group description",
    "changed this group",
    "Messages and calls are end-to-end encrypted",
    "changed the group",
    "turned on disappearing messages",
    "turned off disappearing messages",
    "pinned a message",
    "deleted this group",
]

EMPTY_COLUMNS = {
    "timestamp": "datetime64[ns]",
    "sender": "object",
    "message": "object",
    "is_media": "bool",
    "media_type": "object",
    "is_deleted": "bool",
    "is_system": "bool",
}


def _detect_media(message: str) -> tuple[bool, str | None]:
    for media_type, pattern in MEDIA_PATTERNS:
        if pattern.search(message):
            return True, media_type
    return False, None


def _is_system_message(message: str) -> bool:
    """Detect system messages — iOS WhatsApp prefixes them with LTR mark."""
    if not message.startswith(LTR_MARK):
        return False
    clean = message.lstrip(LTR_MARK).strip()
    return any(kw in clean for kw in SYSTEM_KEYWORDS)


def _finalize_record(
    date_str: str, time_str: str, rest: str
) -> dict:
    ts = datetime.strptime(f"{date_str} {time_str}", "%d/%m/%Y %H:%M:%S")

    if ": " in rest:
        sender, message = rest.split(": ", 1)
        # iOS system messages look like "GroupName: \u200eX created this group"
        if _is_system_message(message):
            is_system = True
        else:
            is_system = False
    else:
        sender = None
        message = rest
        is_system = True

    is_media, media_type = _detect_media(message)
    is_deleted = bool(DELETED_RE.search(message))

    return {
        "timestamp": ts,
        "sender": sender,
        "message": message,
        "is_media": is_media,
        "media_type": media_type,
        "is_deleted": is_deleted,
        "is_system": is_system,
    }


def parse_chat(file_content: str) -> pd.DataFrame:
    """Parse a WhatsApp iOS _chat.txt export into a DataFrame."""
    if not file_content or not file_content.strip():
        return pd.DataFrame(
            {col: pd.Series(dtype=dtype) for col, dtype in EMPTY_COLUMNS.items()}
        )

    # Strip BOM
    if file_content.startswith("\ufeff"):
        file_content = file_content[1:]

    lines = file_content.split("\n")
    records: list[dict] = []

    current_date = None
    current_time = None
    current_rest = None

    for line in lines:
        # Strip LTR marks that iOS WhatsApp inserts before some lines
        line = line.lstrip(LTR_MARK)
        match = LINE_RE.match(line)
        if match:
            # Finalize previous record
            if current_rest is not None:
                records.append(
                    _finalize_record(current_date, current_time, current_rest)
                )
            current_date = match.group(1)
            current_time = match.group(2)
            current_rest = match.group(3)
        else:
            # Continuation of multiline message
            if current_rest is not None and line.strip():
                current_rest += "\n" + line

    # Finalize last record
    if current_rest is not None:
        records.append(_finalize_record(current_date, current_time, current_rest))

    if not records:
        return pd.DataFrame(
            {col: pd.Series(dtype=dtype) for col, dtype in EMPTY_COLUMNS.items()}
        )

    df = pd.DataFrame(records)
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    return df
