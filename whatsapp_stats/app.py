import re
import unicodedata
import uuid
import zipfile
import io
from collections import Counter
from datetime import datetime, timedelta

import pandas as pd
from flask import Flask, flash, redirect, render_template, request, url_for, jsonify

from parser import parse_chat
from analytics import reply_matrix, weekly_heatmap, linguistic_fingerprint

app = Flask(__name__)
app.secret_key = "whatsapp-insights-dev-key"
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50 MB

# In-memory session storage: { session_id: { df, filename, uploaded_at } }
sessions: dict[str, dict] = {}


# --- Helpers ---

@app.template_filter("commafy")
def commafy_filter(value):
    return f"{int(value):,}"


def extract_group_name(df: pd.DataFrame, filename: str) -> str:
    sys_msgs = df[df["is_system"]]["message"]
    for msg in sys_msgs:
        if "changed the subject to" in msg:
            return msg.split("changed the subject to")[-1].strip().strip('"')
        if "created group" in msg:
            return msg.split("created group")[-1].strip().strip('"')
    # Fallback: derive from filename
    name = filename.replace(".txt", "").replace(".zip", "")
    name = name.replace("WhatsApp Chat with ", "").replace("WhatsApp Chat - ", "")
    name = name.replace("_chat", "").strip()
    return name if name else "Group Chat"


def apply_filters(df: pd.DataFrame) -> pd.DataFrame:
    """Apply date range and member filters from query params."""
    date_from = request.args.get("from")
    date_to = request.args.get("to")
    members = request.args.get("members")

    if date_from:
        try:
            dt = datetime.strptime(date_from, "%Y-%m")
            df = df[df["timestamp"] >= dt]
        except ValueError:
            pass
    if date_to:
        try:
            dt = datetime.strptime(date_to, "%Y-%m")
            # End of that month
            if dt.month == 12:
                dt = dt.replace(year=dt.year + 1, month=1)
            else:
                dt = dt.replace(month=dt.month + 1)
            df = df[df["timestamp"] < dt]
        except ValueError:
            pass
    if members:
        member_list = [m.strip() for m in members.split(",") if m.strip()]
        if member_list:
            # Keep system messages + messages from selected members
            df = df[df["is_system"] | df["sender"].isin(member_list)]

    return df


def compute_kpis(df: pd.DataFrame) -> dict:
    user_msgs = df[~df["is_system"]]

    total_messages = len(user_msgs)
    if total_messages == 0:
        return {
            "total_messages": 0, "active_days": 0, "total_span_days": 0,
            "active_pct": 0, "top_sender": "N/A", "top_sender_count": 0,
            "top_sender_pct": 0, "total_words": 0, "avg_words_per_msg": 0,
        }

    all_dates = user_msgs["timestamp"].dt.date
    active_days = int(all_dates.nunique())
    total_span_days = (all_dates.max() - all_dates.min()).days + 1

    sender_counts = user_msgs["sender"].value_counts()
    top_sender = sender_counts.index[0]
    top_sender_count = int(sender_counts.iloc[0])
    top_sender_pct = round(top_sender_count / total_messages * 100)

    text_msgs = user_msgs[~user_msgs["is_media"] & ~user_msgs["is_deleted"]]
    total_words = int(text_msgs["message"].str.split().str.len().sum())
    avg_words = round(total_words / max(len(text_msgs), 1), 1)

    return {
        "total_messages": total_messages,
        "active_days": active_days,
        "total_span_days": total_span_days,
        "active_pct": round(active_days / max(total_span_days, 1) * 100),
        "top_sender": top_sender,
        "top_sender_count": top_sender_count,
        "top_sender_pct": top_sender_pct,
        "total_words": total_words,
        "avg_words_per_msg": avg_words,
    }


# --- Routes ---

@app.route("/")
def index():
    return render_template("landing.html")


@app.route("/upload", methods=["POST"])
def upload():
    file = request.files.get("chatfile")
    if not file or not file.filename:
        flash("No file selected.")
        return redirect(url_for("index"))

    filename = file.filename

    # Handle zip files
    if filename.lower().endswith(".zip"):
        try:
            z = zipfile.ZipFile(io.BytesIO(file.read()))
            txt_files = [n for n in z.namelist() if n.endswith(".txt")]
            if not txt_files:
                flash("No .txt file found inside the zip.")
                return redirect(url_for("index"))
            content = z.read(txt_files[0]).decode("utf-8", errors="replace")
        except zipfile.BadZipFile:
            flash("Invalid zip file.")
            return redirect(url_for("index"))
    else:
        content = file.read().decode("utf-8", errors="replace")

    df = parse_chat(content)

    if df.empty:
        flash("Could not parse any messages from this file.")
        return redirect(url_for("index"))

    session_id = uuid.uuid4().hex
    sessions[session_id] = {
        "df": df,
        "filename": filename,
        "uploaded_at": datetime.now(),
    }
    return redirect(url_for("dashboard", session_id=session_id))


@app.route("/dashboard/<session_id>")
def dashboard(session_id):
    session_data = sessions.get(session_id)
    if not session_data:
        flash("Session expired or not found.")
        return redirect(url_for("index"))

    df = session_data["df"]
    kpis = compute_kpis(df)
    group_name = extract_group_name(df, session_data["filename"])

    ts_min = df["timestamp"].min()
    ts_max = df["timestamp"].max()
    date_range_start = ts_min.strftime("%b %Y")
    date_range_end = ts_max.strftime("%b %Y")

    senders = sorted(df[~df["is_system"]]["sender"].unique())

    return render_template(
        "dashboard.html",
        session_id=session_id,
        kpis=kpis,
        group_name=group_name,
        date_range_start=date_range_start,
        date_range_end=date_range_end,
        date_range_from_val=ts_min.strftime("%Y-%m"),
        date_range_to_val=ts_max.strftime("%Y-%m"),
        senders=senders,
        member_count=len(senders),
    )


@app.route("/api/<session_id>/kpis")
def api_kpis(session_id):
    session_data = sessions.get(session_id)
    if not session_data:
        return jsonify({"error": "Session not found"}), 404
    df = apply_filters(session_data["df"])
    return jsonify(compute_kpis(df))


@app.route("/api/<session_id>/heatmap")
def api_heatmap(session_id):
    session_data = sessions.get(session_id)
    if not session_data:
        return jsonify({"error": "Session not found"}), 404

    df = apply_filters(session_data["df"])
    user_msgs = df[~df["is_system"]]
    daily = user_msgs.groupby(user_msgs["timestamp"].dt.date).size()

    # Build day-level data: date string + count
    data = []
    if not daily.empty:
        date_range = pd.date_range(daily.index.min(), daily.index.max(), freq="D")
        for d in date_range:
            day = d.date()
            data.append({"date": day.isoformat(), "count": int(daily.get(day, 0))})

    peak_day = daily.idxmax() if not daily.empty else None
    peak_count = int(daily.max()) if not daily.empty else 0

    return jsonify({
        "data": data,
        "peak_date": peak_day.isoformat() if peak_day else None,
        "peak_count": peak_count,
    })


@app.route("/api/<session_id>/leaderboard")
def api_leaderboard(session_id):
    session_data = sessions.get(session_id)
    if not session_data:
        return jsonify({"error": "Session not found"}), 404

    df = apply_filters(session_data["df"])
    user_msgs = df[~df["is_system"]]
    sender_counts = user_msgs["sender"].value_counts()

    # Monthly counts per sender for sparklines
    user_msgs_copy = user_msgs.copy()
    user_msgs_copy["month"] = user_msgs_copy["timestamp"].dt.to_period("M")
    monthly = user_msgs_copy.groupby(["sender", "month"]).size().unstack(fill_value=0)

    # Peak month per sender
    peak_months = {}
    for sender in sender_counts.index:
        if sender in monthly.index:
            row = monthly.loc[sender]
            peak_period = row.idxmax()
            peak_months[sender] = peak_period.strftime("%b %Y")

    results = []
    for rank, (sender, count) in enumerate(sender_counts.items(), 1):
        spark = []
        if sender in monthly.index:
            spark = monthly.loc[sender].tolist()
        results.append({
            "rank": rank,
            "name": sender,
            "initials": sender[:2].upper(),
            "count": int(count),
            "peak_month": peak_months.get(sender, ""),
            "sparkline": spark,
        })

    return jsonify(results)


@app.route("/api/<session_id>/hourly")
def api_hourly(session_id):
    session_data = sessions.get(session_id)
    if not session_data:
        return jsonify({"error": "Session not found"}), 404

    df = apply_filters(session_data["df"])
    user_msgs = df[~df["is_system"]]
    hourly = user_msgs.groupby(user_msgs["timestamp"].dt.hour).size()

    # Fill all 24 hours
    data = [int(hourly.get(h, 0)) for h in range(24)]
    peak_hour = int(hourly.idxmax()) if not hourly.empty else 0

    return jsonify({"data": data, "peak_hour": peak_hour})


EMOJI_RE = re.compile(
    "["
    "\U0001F600-\U0001F64F"  # emoticons
    "\U0001F300-\U0001F5FF"  # symbols & pictographs
    "\U0001F680-\U0001F6FF"  # transport & map
    "\U0001F1E0-\U0001F1FF"  # flags
    "\U0001F900-\U0001F9FF"  # supplemental symbols
    "\U0001FA00-\U0001FA6F"  # chess symbols
    "\U0001FA70-\U0001FAFF"  # symbols extended-A
    "\U00002702-\U000027B0"  # dingbats
    "\U0000FE00-\U0000FE0F"  # variation selectors
    "\U0000200D"             # ZWJ
    "\U00002600-\U000026FF"  # misc symbols
    "\U0000231A-\U0000231B"
    "\U00002934-\U00002935"
    "\U000025AA-\U000025FE"
    "\U00002B05-\U00002B55"
    "\U00003030\U0000303D"
    "\U00003297\U00003299"
    "]+",
    re.UNICODE,
)

# Stop words for word cloud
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
    # common media/system strings
    "image", "omitted", "video", "audio", "sticker", "gif", "media",
    "message", "deleted", "null",
}


def _count_words(messages) -> Counter:
    word_counts: Counter = Counter()
    for msg in messages:
        clean = str(msg).replace("\u200e", "")
        clean = EMOJI_RE.sub("", clean)
        for word in clean.lower().split():
            word = re.sub(r"[^\w\u0590-\u05FF]", "", word)
            if len(word) >= 2 and word not in STOP_WORDS:
                word_counts[word] += 1
    return word_counts


@app.route("/api/<session_id>/wordcloud")
def api_wordcloud(session_id):
    session_data = sessions.get(session_id)
    if not session_data:
        return jsonify({"error": "Session not found"}), 404

    df = apply_filters(session_data["df"])
    text_msgs = df[~df["is_system"] & ~df["is_media"] & ~df["is_deleted"]]
    senders = sorted(text_msgs["sender"].dropna().unique())

    def top_words_list(counter, limit=40):
        top = counter.most_common(limit)
        if not top:
            return []
        mx = top[0][1]
        return [{"text": w, "count": c, "size": round(12 + 38 * (c / mx))} for w, c in top]

    # Global cloud
    global_counts = _count_words(text_msgs["message"])
    result = {"all": top_words_list(global_counts)}

    # Per-sender clouds
    for sender in senders:
        sender_msgs = text_msgs[text_msgs["sender"] == sender]["message"]
        result[sender] = top_words_list(_count_words(sender_msgs), 30)

    return jsonify(result)


@app.route("/api/<session_id>/emojis")
def api_emojis(session_id):
    session_data = sessions.get(session_id)
    if not session_data:
        return jsonify({"error": "Session not found"}), 404

    df = apply_filters(session_data["df"])
    user_msgs = df[~df["is_system"]]
    senders = sorted(user_msgs["sender"].dropna().unique())

    def split_emojis(text):
        """Split a run of consecutive emoji chars into individual emoji graphemes."""
        result = []
        current = []
        zwj_pending = False
        for char in text:
            if char == "\u200d":  # ZWJ — next char joins with current
                current.append(char)
                zwj_pending = True
            elif char in "\ufe0e\ufe0f" or unicodedata.category(char) in ("Mn", "Me", "Mc"):
                current.append(char)
            elif zwj_pending:
                # This char is joined to previous via ZWJ
                current.append(char)
                zwj_pending = False
            else:
                if current:
                    result.append("".join(current))
                current = [char]
                zwj_pending = False
        if current:
            result.append("".join(current))
        return result

    def normalize_emoji(e):
        """Strip variation selectors so 🥁︎ and 🥁️ count as the same emoji."""
        return "".join(c for c in e if unicodedata.category(c) != "Mn" and c not in "\ufe0e\ufe0f")

    # Count emojis per sender
    emoji_by_sender: dict[str, Counter] = {}
    for _, row in user_msgs.iterrows():
        matches = EMOJI_RE.findall(str(row["message"]))
        sender = row["sender"]
        if sender not in emoji_by_sender:
            emoji_by_sender[sender] = Counter()
        for match in matches:
            for e in split_emojis(match):
                normed = normalize_emoji(e)
                if not normed:
                    continue
                cp = ord(normed[0])
                # Skip: skin tone modifiers (U+1F3FB–1F3FF), geometric shapes, dingbats below U+2700
                if 0x1F3FB <= cp <= 0x1F3FF:
                    continue
                if cp <= 0x2700:
                    continue
                emoji_by_sender[sender][normed] += 1

    # Top 5 per user, ordered by total message count
    sender_counts = user_msgs["sender"].value_counts()
    results = []
    for sender in sender_counts.index:
        if sender not in emoji_by_sender:
            continue
        top5 = emoji_by_sender[sender].most_common(5)
        if not top5:
            continue
        results.append({
            "name": sender,
            "initials": sender[:2].upper(),
            "emojis": [{"emoji": e, "count": c} for e, c in top5],
        })

    return jsonify(results)


@app.route("/api/<session_id>/media")
def api_media(session_id):
    session_data = sessions.get(session_id)
    if not session_data:
        return jsonify({"error": "Session not found"}), 404

    df = apply_filters(session_data["df"])
    user_msgs = df[~df["is_system"]]
    media_msgs = user_msgs[user_msgs["is_media"]]

    # Count by media type
    type_counts = media_msgs["media_type"].value_counts()

    images = int(type_counts.get("image", 0))
    videos = int(type_counts.get("video", 0))
    audio = int(type_counts.get("audio", 0))
    stickers = int(type_counts.get("sticker", 0))
    gifs = int(type_counts.get("gif", 0))
    generic = int(type_counts.get("media", 0))
    deleted = int(user_msgs["is_deleted"].sum())

    # Top image sender
    image_senders = media_msgs[media_msgs["media_type"] == "image"]["sender"].value_counts()
    top_image_sender = ""
    top_image_pct = 0
    if not image_senders.empty:
        top_image_sender = image_senders.index[0]
        top_image_pct = round(int(image_senders.iloc[0]) / max(images, 1) * 100)

    # Top deleter
    deleted_msgs = user_msgs[user_msgs["is_deleted"]]
    del_senders = deleted_msgs["sender"].value_counts()
    top_deleter = ""
    if not del_senders.empty:
        top_deleter = del_senders.index[0]

    return jsonify({
        "images": images,
        "videos": videos,
        "audio": audio,
        "stickers": stickers,
        "gifs": gifs,
        "generic_media": generic,
        "deleted": deleted,
        "top_image_sender": top_image_sender,
        "top_image_pct": top_image_pct,
        "top_deleter": top_deleter,
    })


@app.route("/api/<session_id>/starters")
def api_starters(session_id):
    session_data = sessions.get(session_id)
    if not session_data:
        return jsonify({"error": "Session not found"}), 404

    df = apply_filters(session_data["df"])
    user_msgs = df[~df["is_system"]].copy()
    # Day starts at 5am — a 3am message belongs to the previous day's conversation
    user_msgs["chat_day"] = (user_msgs["timestamp"] - pd.Timedelta(hours=5)).dt.date

    # First message of each chat day
    first_of_day = user_msgs.sort_values("timestamp").groupby("chat_day").first()
    starter_counts = first_of_day["sender"].value_counts()

    if starter_counts.empty:
        return jsonify([])

    max_count = int(starter_counts.iloc[0])
    results = []
    for rank, (sender, count) in enumerate(starter_counts.items(), 1):
        results.append({
            "rank": rank,
            "name": sender,
            "initials": sender[:2].upper(),
            "count": int(count),
            "pct": round(int(count) / max_count * 100),
        })

    return jsonify(results)


@app.route("/api/<session_id>/streaks")
def api_streaks(session_id):
    session_data = sessions.get(session_id)
    if not session_data:
        return jsonify({"error": "Session not found"}), 404

    df = apply_filters(session_data["df"])
    user_msgs = df[~df["is_system"]]
    active_dates = sorted(user_msgs["timestamp"].dt.date.unique())

    if len(active_dates) < 2:
        return jsonify({"longest_streak": None, "longest_silence": None})

    # Longest active streak
    best_streak_start = active_dates[0]
    best_streak_len = 1
    best_streak_end = active_dates[0]
    curr_start = active_dates[0]
    curr_len = 1

    for i in range(1, len(active_dates)):
        if active_dates[i] - active_dates[i - 1] == timedelta(days=1):
            curr_len += 1
        else:
            if curr_len > best_streak_len:
                best_streak_len = curr_len
                best_streak_start = curr_start
                best_streak_end = active_dates[i - 1]
            curr_start = active_dates[i]
            curr_len = 1

    if curr_len > best_streak_len:
        best_streak_len = curr_len
        best_streak_start = curr_start
        best_streak_end = active_dates[-1]

    # Count messages in streak
    streak_msgs = int(user_msgs[
        (user_msgs["timestamp"].dt.date >= best_streak_start)
        & (user_msgs["timestamp"].dt.date <= best_streak_end)
    ].shape[0])

    # Longest silence (gap between active days)
    best_gap_start = active_dates[0]
    best_gap_end = active_dates[1]
    best_gap_days = 0

    for i in range(1, len(active_dates)):
        gap = (active_dates[i] - active_dates[i - 1]).days - 1
        if gap > best_gap_days:
            best_gap_days = gap
            best_gap_start = active_dates[i - 1]
            best_gap_end = active_dates[i]

    return jsonify({
        "longest_streak": {
            "days": best_streak_len,
            "start": best_streak_start.isoformat(),
            "end": best_streak_end.isoformat(),
            "messages": streak_msgs,
        },
        "longest_silence": {
            "days": best_gap_days,
            "start": best_gap_start.isoformat(),
            "end": best_gap_end.isoformat(),
        },
    })


@app.route("/api/<session_id>/reply_matrix")
def api_reply_matrix(session_id):
    session_data = sessions.get(session_id)
    if not session_data:
        return jsonify({"error": "Session not found"}), 404
    df = apply_filters(session_data["df"])
    return jsonify(reply_matrix(df))


@app.route("/api/<session_id>/weekly_heatmap")
def api_weekly_heatmap(session_id):
    session_data = sessions.get(session_id)
    if not session_data:
        return jsonify({"error": "Session not found"}), 404
    df = apply_filters(session_data["df"])
    return jsonify(weekly_heatmap(df))


@app.route("/api/<session_id>/fingerprint")
def api_fingerprint(session_id):
    session_data = sessions.get(session_id)
    if not session_data:
        return jsonify({"error": "Session not found"}), 404
    df = apply_filters(session_data["df"])
    return jsonify(linguistic_fingerprint(df))


if __name__ == "__main__":
    app.run(debug=True, port=5001)
