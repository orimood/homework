"""
Advanced analytics for WhatsApp chat data.

All functions take a pandas DataFrame (output of parser.parse_chat)
and return JSON-serializable dicts.
"""

import math
import re
from collections import Counter

import numpy as np
import pandas as pd


# Reuse stop words and word-cleaning logic
STOP_WORDS = {
    "the", "a", "an", "is", "it", "to", "in", "of", "and", "or", "for",
    "on", "at", "by", "no", "so", "up", "if", "my", "me", "we", "he",
    "do", "be", "am", "as", "but", "not", "you", "all", "can", "had",
    "her", "was", "one", "our", "out", "are", "his", "has", "how",
    "its", "let", "may", "say", "she", "too", "use", "did", "get",
    "got", "him", "hat", "just", "like", "will", "with", "this",
    "that", "from", "they", "been", "have", "what", "when", "your",
    "them", "than", "each", "make", "want", "does", "into", "also",
    "some", "could", "there", "their", "about", "would", "these",
    "other", "more", "very", "then", "here", "know", "even", "yeah",
    "yes", "dont", "don't", "i'm", "i'll", "it's", "im", "ill",
    "u", "ur", "ya", "lol", "ok", "okay", "omg", "idk",
    "i", "את", "של", "על", "זה", "לא", "אני", "גם", "מה", "יש",
    "הוא", "היא", "אם", "כי", "אבל", "עם", "או", "רק", "כל",
    "היה", "אז", "לי", "הם", "בו", "טוב", "אחד", "פה",
    "image", "omitted", "video", "audio", "sticker", "gif", "media",
    "message", "deleted", "null",
}

EMOJI_RE = re.compile(
    "["
    "\U0001F600-\U0001F64F\U0001F300-\U0001F5FF\U0001F680-\U0001F6FF"
    "\U0001F1E0-\U0001F1FF\U0001F900-\U0001F9FF\U0001FA00-\U0001FA6F"
    "\U0001FA70-\U0001FAFF\U00002702-\U000027B0\U0000FE00-\U0000FE0F"
    "\U0000200D\U00002600-\U000026FF\U0000231A-\U0000231B"
    "\U00002934-\U00002935\U000025AA-\U000025FE\U00002B05-\U00002B55"
    "\U00003030\U0000303D\U00003297\U00003299"
    "]+",
    re.UNICODE,
)


def _clean_word(w: str) -> str:
    return re.sub(r"[^\w\u0590-\u05FF]", "", w.lower())


# ---------------------------------------------------------------------------
# Section 10: Reply Matrix
# ---------------------------------------------------------------------------

def reply_matrix(df: pd.DataFrame, window_minutes: int = 2) -> dict:
    """
    Build an N×N reply matrix.

    Cell (row=A, col=B) = % of A's replies that are directed at B.
    A "reply" is defined as: A sends a message within `window_minutes` of
    B's most recent message, where A ≠ B.
    """
    user_msgs = df[~df["is_system"]].sort_values("timestamp").reset_index(drop=True)
    senders = sorted(user_msgs["sender"].unique())
    n = len(senders)
    if n < 2:
        return {"senders": senders, "matrix": [], "tightest": None, "weakest": None}

    sender_idx = {s: i for i, s in enumerate(senders)}
    window = pd.Timedelta(minutes=window_minutes)

    # replies[i][j] = count of sender_i's messages that are replies to sender_j
    replies = np.zeros((n, n), dtype=int)

    ts = user_msgs["timestamp"].values
    snd = user_msgs["sender"].values

    for k in range(1, len(user_msgs)):
        a = snd[k]
        prev = snd[k - 1]
        if a == prev:
            continue
        delta = pd.Timedelta(ts[k] - ts[k - 1])
        if delta <= window:
            replies[sender_idx[a], sender_idx[prev]] += 1

    # Normalize each row to percentages
    matrix = []
    for i in range(n):
        row_total = replies[i].sum()
        if row_total == 0:
            matrix.append([0] * n)
        else:
            matrix.append([round(int(replies[i][j]) / row_total * 100) for j in range(n)])

    # Find tightest and weakest (off-diagonal only)
    tightest = {"from_name": "", "to_name": "", "pct": 0}
    weakest = {"from_name": "", "to_name": "", "pct": 100}
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            pct = matrix[i][j]
            if pct > tightest["pct"]:
                tightest = {"from_name": senders[i], "to_name": senders[j], "pct": pct}
            if pct < weakest["pct"]:
                weakest = {"from_name": senders[i], "to_name": senders[j], "pct": pct}

    return {
        "senders": senders,
        "matrix": matrix,
        "tightest": tightest,
        "weakest": weakest,
    }


# ---------------------------------------------------------------------------
# Section 11: Day-of-Week × Hour Heatmap
# ---------------------------------------------------------------------------

def weekly_heatmap(df: pd.DataFrame) -> dict:
    """
    7×24 heatmap: rows = Mon–Sun, columns = hours 0–23.
    Cell value = total message count for that day+hour combo.
    """
    user_msgs = df[~df["is_system"]]
    if user_msgs.empty:
        return {"matrix": [[0]*24 for _ in range(7)], "peak": None, "captions": []}

    user_msgs = user_msgs.copy()
    user_msgs["dow"] = user_msgs["timestamp"].dt.dayofweek  # 0=Mon
    user_msgs["hour"] = user_msgs["timestamp"].dt.hour

    grouped = user_msgs.groupby(["dow", "hour"]).size()

    matrix = [[0] * 24 for _ in range(7)]
    peak = {"day": 0, "hour": 0, "count": 0}
    for (d, h), count in grouped.items():
        matrix[d][h] = int(count)
        if count > peak["count"]:
            peak = {"day": int(d), "hour": int(h), "count": int(count)}

    # Generate captions by finding hottest blocks
    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    captions = []

    # Peak cell
    h = peak["hour"]
    hr_str = f"{h % 12 or 12} {'AM' if h < 12 else 'PM'}"
    captions.append(f"Hottest cell: {day_names[peak['day']]} {hr_str}: peak")

    # Weekday evenings (Mon-Fri 19-22) vs weekday mornings (Mon-Fri 6-9)
    eve_total = sum(matrix[d][h] for d in range(5) for h in range(19, 23))
    morn_total = sum(matrix[d][h] for d in range(5) for h in range(6, 10))
    if eve_total > morn_total * 1.5:
        captions.append("Weekday evenings 7\u201310 PM: peak")
    if morn_total < eve_total * 0.3:
        captions.append("Weekday mornings: quiet")

    # Weekend vs weekday
    weekend_total = sum(matrix[d][h] for d in (5, 6) for h in range(24))
    weekday_total = sum(matrix[d][h] for d in range(5) for h in range(24))
    if weekend_total > 0 and weekday_total / 5 < weekend_total / 2:
        captions.append("Weekends are livelier per day")

    # Late night
    late_total = sum(matrix[d][h] for d in range(7) for h in (0, 1, 2, 3))
    total = sum(matrix[d][h] for d in range(7) for h in range(24))
    if total > 0 and late_total / total > 0.08:
        captions.append("Sunday after midnight: oddly alive")

    return {
        "matrix": matrix,
        "peak": peak,
        "captions": captions[:3],
    }


# ---------------------------------------------------------------------------
# Section 12: Linguistic Fingerprint (Log-Odds Ratio with Dirichlet Prior)
# ---------------------------------------------------------------------------

def linguistic_fingerprint(df: pd.DataFrame) -> list[dict]:
    """
    For each member, find words they use significantly more than the rest
    of the group using weighted log-odds ratio with Dirichlet prior
    (Monroe, Colaresi, Quinn 2008).
    """
    user_msgs = df[~df["is_system"] & ~df["is_media"] & ~df["is_deleted"]]
    senders = sorted(user_msgs["sender"].dropna().unique())
    if len(senders) < 2:
        return []

    # Build per-sender word counts
    sender_counts: dict[str, Counter] = {}
    for sender in senders:
        sender_counts[sender] = Counter()

    for _, row in user_msgs.iterrows():
        clean = str(row["message"]).replace("\u200e", "")
        clean = EMOJI_RE.sub("", clean)
        sender = row["sender"]
        if sender not in sender_counts:
            continue
        for w in clean.split():
            word = _clean_word(w)
            if len(word) >= 3 and word not in STOP_WORDS:
                sender_counts[sender][word] += 1

    # Global word counts
    global_counts: Counter = Counter()
    for c in sender_counts.values():
        global_counts.update(c)

    vocabulary = set(global_counts.keys())
    V = len(vocabulary)
    if V == 0:
        return []

    alpha = 1.0  # Uniform Dirichlet prior

    results = []
    sender_order = user_msgs["sender"].value_counts().index  # order by message count

    for sender in sender_order:
        y_sender = sender_counts[sender]
        n_sender = sum(y_sender.values())

        # Rest-of-group counts
        y_rest: Counter = Counter()
        for other, counts in sender_counts.items():
            if other != sender:
                y_rest.update(counts)
        n_rest = sum(y_rest.values())

        if n_sender == 0 or n_rest == 0:
            continue

        scored_words = []
        for word in vocabulary:
            ys = y_sender.get(word, 0)
            yr = y_rest.get(word, 0)

            # Minimum frequency filter
            if ys < 5:
                continue

            # Log-odds with Dirichlet prior
            log_odds_sender = math.log((ys + alpha) / (n_sender + V * alpha - ys - alpha))
            log_odds_rest = math.log((yr + alpha) / (n_rest + V * alpha - yr - alpha))
            delta = log_odds_sender - log_odds_rest

            # Variance estimate
            variance = 1.0 / (ys + alpha) + 1.0 / (yr + alpha)
            z_score = delta / math.sqrt(variance)

            # Compute display ratio
            rate_sender = ys / n_sender
            rate_rest = yr / n_rest if yr > 0 else 1e-9
            ratio = rate_sender / rate_rest

            if z_score > 1.5 and ratio > 1.5:
                scored_words.append({
                    "word": word,
                    "ratio": round(ratio, 1),
                    "z_score": round(z_score, 1),
                })

        # Sort by z-score, take top 6
        scored_words.sort(key=lambda x: x["z_score"], reverse=True)
        top_words = scored_words[:6]

        if top_words:
            results.append({
                "name": sender,
                "initials": sender[:2].upper(),
                "words": top_words,
            })

    return results
