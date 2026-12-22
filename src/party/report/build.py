"""Turn a Log into a Markdown report using deterministic text templates."""

from __future__ import annotations

from datetime import datetime

from party.report.episodes import Chat, Log, mmss

START_BAR_WINDOW = 25.0  # first bar arrival within this many seconds counts as "straight to the bar"
NEAR_AT_START = 6.0  # diameters
CHAT_WINDOW = 6.0  # seconds either side when looking for what ended a chat
MAX_BUMPS_LISTED = 6


def _names(names: list[str]) -> str:
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def _signed(n: int) -> str:
    return f"+{n}" if n > 0 else str(n)


def duration_text(seconds: float) -> str:
    """e.g. "1 minute 30 seconds"."""
    total = int(round(seconds))
    m, s = divmod(total, 60)
    parts = []
    if m:
        parts.append(f"{m} minute{'s' if m != 1 else ''}")
    if s or not m:
        parts.append(f"{s} second{'s' if s != 1 else ''}")
    return " ".join(parts)


def _liked(log: Log, who: str, sign: int, count: int = 2) -> str:
    """The `count` strongest feelings in one direction (sign +1 = highest, -1 = lowest).

    Every other person has a number (missing in the config = 0), so this is never blank
    unless there is nobody else at the party. Ties are broken by name.
    """
    p = log.people[who]
    feelings = [(n, p.likes.get(n, 0)) for n in log.people if n != who]
    feelings.sort(key=lambda nv: (-nv[1] * sign, nv[0]))
    return ", ".join(f"{n} ({_signed(v)})" for n, v in feelings[:count]) or "-"


def table(log: Log) -> list[str]:
    rows = ["| Person | Drink need | Wee need | Most attracted to | Most repelled by |",
            "|---|---|---|---|---|"]
    for name in sorted(log.people):
        p = log.people[name]
        rows.append(f"| {name} | {p.bar} | {p.toilet} | "
                    f"{_liked(log, name, 1)} | {_liked(log, name, -1)} |")
    return rows


# --- what ended a chat ------------------------------------------------------------------------
def _leaver_action(log: Log, who: str, t: float, partner: str) -> str | None:
    for it in log.intents:
        if it.who == who and t - 2 <= it.start <= t + 4:
            if it.why == "bar":
                return "left for the bar"
            if it.why == "toilet":
                return "left for the toilet"
            if it.why == "enemy":
                return f"moved away from {it.target}"
            if it.why == "friend" and it.target != partner:
                return f"went off towards {it.target}"
    return None


def _intruder(log: Log, c: Chat) -> str | None:
    pos = log.positions_at(c.end)
    best, best_d = None, 4.5
    for n, p in pos.items():
        if n in (c.a, c.b):
            continue
        for member in (c.a, c.b):
            if member in pos:
                d = log.dist_diam(p, pos[member])
                if d < best_d:
                    best, best_d = n, d
    return best


def chat_ending(log: Log, c: Chat) -> dict:
    """What we can say about how a chat ended: who came over, who left and where to."""
    info: dict = {"intruder": None, "actions": {}, "toilet": None}
    if c.still_going:
        return info
    for who in (c.a, c.b):
        if log.trip_exits_near(who, c.end, 1.5, 1.5):
            info["toilet"] = who
    info["intruder"] = _intruder(log, c)
    for who in (c.a, c.b):
        act = _leaver_action(log, who, c.end, c.other(who))
        if act:
            info["actions"][who] = act
    return info


# --- party summary ----------------------------------------------------------------------------
def summary(log: Log) -> list[str]:
    items: list[tuple[float, str]] = []
    first_bar: dict[str, float] = {}
    for v in log.visits:
        if v.real:
            first_bar.setdefault(v.who, v.start)
    early = sorted((t, n) for n, t in first_bar.items() if t <= START_BAR_WINDOW)
    if early:
        items.append((0.0, f"At the start {_names([n for _, n in early])} went straight to the bar."))

    for c in log.chats:
        who = f"{c.a} and {c.b}"
        if c.friendly:
            items.append((c.start, f"{who} got chatting."))
        else:
            hater = c.a if c.like_ab < 0 else c.b
            items.append((c.start, f"{who} ended up close together, though {hater} dislikes "
                                   f"{c.other(hater)}."))
        if c.still_going:
            continue
        end = chat_ending(log, c)
        text = f"{who}'s " + ("chat" if c.friendly else "time together") + " broke up"
        if end["toilet"]:
            text = f"{end['toilet']} left for the toilet, ending {who}'s chat."
        else:
            if end["intruder"]:
                text += f" when {end['intruder']} came over"
            if end["actions"]:
                acts = " and ".join(f"{w} {a}" for w, a in sorted(end["actions"].items()))
                text += f", at which point {acts}" if end["intruder"] else f" as {acts}"
            elif not end["intruder"]:
                text += " as they drifted apart"
            text += "."
        items.append((c.end, text))

    for t, who, n in log.drinks:
        items.append((t, f"{who} finished a drink at the bar."))
    for tr in log.trips:
        back = f", back at {mmss(tr.end)}" if tr.end is not None else ", and was still out at the end"
        items.append((tr.start, f"{tr.who} went to the toilet{back}."))
    items.sort(key=lambda it: it[0])

    out = []
    if items:
        out += ["| Time | What happened |", "|---|---|"]
        out += [f"| {mmss(t)} | {text} |" for t, text in items]
        out.append("")
    if log.bumps:
        counts: dict[str, int] = {}
        for b in log.bumps:
            for n in (b.a, b.b):
                counts[n] = counts.get(n, 0) + 1
        top = max(counts.values())
        most = sorted(n for n, c in counts.items() if c == top)
        out.append(f"There were {len(log.bumps)} bumps between people in total; "
                   f"{_names(most)} had the most ({top}).")
    if not items:
        out.append("Nothing much happened: nobody chatted, drank or visited the toilet.")
    return out


# --- per-person review ------------------------------------------------------------------------
def _bump_text(log: Log, who: str, other: str, t: float) -> str:
    if log.returns_near(other, t, 3, 1):
        ctx = f" as {other} came back in from the toilet"
    elif log.trip_exits_near(other, t, 1, 3):
        ctx = f" as {other} headed for the toilet"
    elif log.returns_near(who, t, 3, 1):
        ctx = " as I came back in from the toilet"
    elif log.trip_exits_near(who, t, 1, 3):
        ctx = " as I headed for the toilet"
    else:
        ctx = ""
    return f"I bumped into {other}{ctx}."


def person_review(log: Log, name: str) -> list[str]:
    p = log.people[name]
    px, py = log.pct(p.x, p.y)
    head = f"Started at {px}, {py}."
    near = []
    for o in log.people.values():
        if o.name != name and log.dist_diam((p.x, p.y), (o.x, o.y)) <= NEAR_AT_START:
            v = p.likes.get(o.name, 0)
            feel = f"I like {o.name}" if v > 0 else f"I dislike {o.name}" if v < 0 else f"I am neutral about {o.name}"
            near.append(f"{o.name} ({feel})")
    head += f" Near {_names(near)}." if near else " Nobody was close by."
    head += f" My drink need is {p.bar} and my wee need is {p.toilet}."

    items: list[tuple[float, str]] = []
    last_goal: dict[str, float] = {}
    for it in log.intents:
        if it.who != name:
            continue
        if it.why in ("bar", "toilet"):  # don't repeat the same goal while it flickers
            if it.start - last_goal.get(it.why, -1e9) < 20:
                continue
            last_goal[it.why] = it.start
        if it.why == "bar":
            items.append((it.start, "I headed for the bar."))
        elif it.why == "toilet":
            items.append((it.start, "I headed for the toilet."))
        elif it.why == "friend":
            items.append((it.start, f"I moved towards {it.target}, who I like ({_signed(p.likes.get(it.target, 0))})."))
        elif it.why == "enemy":
            items.append((it.start, f"I moved away from {it.target}, who I dislike ({_signed(p.likes.get(it.target, 0))})."))
    for v in log.visits:
        if v.who == name and v.real:
            feel = lambda o: "like" if p.likes.get(o, 0) > 0 else "dislike" if p.likes.get(o, 0) < 0 else "am neutral about"
            where = f", beside {_names([f'{o} (I {feel(o)} {log.them(o)})' for o in v.beside])}" if v.beside else ""
            items.append((v.start, f"I reached the bar{where}."))
            if v.end < log.duration:
                items.append((v.end, "I left the bar."))
    for t, who, n in log.drinks:
        if who == name:
            items.append((t, "I finished a drink."))
    for tr in log.trips:
        if tr.who == name:
            items.append((tr.start, "I went to the toilet."))
            if tr.end is not None:
                items.append((tr.end, "I came back from the toilet."))
    for c in log.chats:
        if name not in (c.a, c.b):
            continue
        other = c.other(name)
        started_by = _chat_initiator(log, c)
        if c.friendly:
            if started_by == name:
                how = f"I went over to {other} and we got chatting."
            elif started_by == other:
                how = f"{other} came over to me and we got chatting."
            else:
                how = f"I got chatting with {other}."
        else:
            how = f"I ended up stuck close to {other}, who I dislike." if log.like(name, other) < 0 \
                else f"{other}, who dislikes me, ended up close to me."
        items.append((c.start, how))
        if not c.still_going:
            items.append((c.end, _chat_end_text(log, c, name, other)))
    bumps = [b for b in log.bumps if name in (b.a, b.b)]
    for b in bumps[:MAX_BUMPS_LISTED]:
        items.append((b.t, _bump_text(log, name, b.b if b.a == name else b.a, b.t)))
    items.sort(key=lambda it: it[0])

    lines = [f"- **{mmss(t)}** {text}" for t, text in items]
    if len(bumps) > MAX_BUMPS_LISTED:
        lines.append(f"- I had {len(bumps) - MAX_BUMPS_LISTED} more bumps after that.")
    fx, fy = log.pct(p.final_x, p.final_y)
    lines.append(f"- At the end I was at {fx}, {fy}, with thirst {p.final_thirst:.2f} and wee need {p.final_wee:.2f}.")
    return [head, ""] + lines


def _chat_initiator(log: Log, c: Chat) -> str | None:
    """Whoever was heading towards the other (a 'friend' intent) just before they got close."""
    for who in (c.a, c.b):
        for it in log.intents:
            if it.who == who and it.why == "friend" and it.target == c.other(who) \
                    and it.start <= c.start + 1 and it.end >= c.start - 10:
                return who
    return None


def _chat_end_text(log: Log, c: Chat, me: str, other: str) -> str:
    end = chat_ending(log, c)
    if end["toilet"] == me:
        return f"I left my chat with {other} to go to the toilet."
    if end["toilet"]:
        return f"My chat with {other} ended when {other} went to the toilet."
    text = f"My chat with {other} ended"
    if end["intruder"]:
        text += f" when {end['intruder']} came over"
    mine, theirs = end["actions"].get(me), end["actions"].get(other)
    if mine:
        text += f"; I {mine}"
    elif theirs:
        text += f"; {other} {theirs}"
    elif not end["intruder"]:
        text += " as we drifted apart"
    return text + "."


# --- whole report -----------------------------------------------------------------------------
def build_report(log: Log) -> str:
    started = datetime.fromisoformat(log.header["started"])
    n = len(log.people)
    out = [
        "# Party report", "",
        f"- **Started:** {started.strftime('%A %d %B %Y, %H:%M:%S')}",
        f"- **Duration:** {duration_text(log.duration)}",
        f"- **People:** {n}",
        f"- **Random seed:** {log.header.get('seed')}", "",
        "## The people", "",
        *table(log), "",
        "## Summary of the party", "",
        *summary(log), "",
        "## The party from each person's point of view", "",
        "Start positions are percentages: across from the left, then down from the top.", "",
    ]
    for name in sorted(log.people):
        out += [f"### {name}", "", *person_review(log, name), ""]
    return "\n".join(out).rstrip() + "\n"
