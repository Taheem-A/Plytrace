import datetime as dt
import io
import re

import chess
import chess.pgn

from .db import digest, dump, insert, now

LINK = r"https://(?:www\.)?chess\.com/game/(?:live|daily)/\d+"
RESULTS = ("1-0", "0-1", "1/2-1/2")
HEADER = re.compile(r'^\[([A-Za-z][A-Za-z0-9_]*)\s+"((?:[^"\\]|\\.)*)"\s*\]$')
TOKEN = re.compile(r"\{[^}]*\}|;[^\n]*|\$\d+|\d+\.(?:\.\.)?|\.\.\.|[!?]{1,2}|\(|\)|[^\s(){};!?$]+")


def split(text):
    # Keep separators and CRLF in the raw records.
    start = pos = 0
    moves = comment = False
    for line in text.splitlines(True):
        clean = line.strip().lstrip("\ufeff")
        if clean.startswith("[") and not comment:
            if moves:
                yield text[start:pos]
                start = pos
                moves = False
        elif clean:
            if not comment and not clean.startswith(("{", ";", "%")):
                moves = True
            for ch in line:
                if ch == ";" and not comment:
                    break
                if ch == "{":
                    comment = True
                if ch == "}":
                    comment = False
        pos += len(line)
    if text[start:].strip():
        yield text[start:]


class Strict(chess.pgn.GameBuilder):
    def handle_error(self, error):
        raise ValueError("Illegal move or malformed PGN") from error


def parse(raw):
    if len(raw) > 300000 or "\0" in raw:
        raise ValueError("Record too large or contains binary data")
    h: dict[str, str] = {}
    lines = raw.lstrip("\ufeff").strip().splitlines()
    while lines and (not lines[0].strip() or lines[0].strip().startswith("[")):
        line = lines.pop(0).strip()
        if not line:
            continue
        match = HEADER.fullmatch(line)
        if not match or match[1] in h or len(line) > 2048 or len(h) > 128:
            raise ValueError("Malformed or duplicate PGN header")
        h[match[1]] = match[2]
    if h.get("Variant", "Standard").lower() not in ("standard", "chess", "normal"):
        raise ValueError("Unsupported variant")
    if ("FEN" in h) != (h.get("SetUp") == "1") or h.get("SetUp", "0") not in ("0", "1"):
        raise ValueError("Use SetUp 1 with a legal starting FEN")
    board = chess.Board(h.get("FEN", chess.STARTING_FEN))
    if not board.is_valid():
        raise ValueError("Invalid starting position")
    body = "\n".join(lines)
    depth = last = variations = 0
    tokens = []
    for i, m in enumerate(TOKEN.finditer(body)):
        if i > 12000 or body[last : m.start()].strip():
            raise ValueError("Malformed or excessive movetext")
        last = m.end()
        t = m[0]
        if t.startswith(("{", ";", "$", "!", "?", ".")) or re.fullmatch(r"\d+\.+", t):
            continue
        if t == "(":
            depth += 1
        elif t == ")":
            depth -= 1
        elif depth == 0:
            tokens.append(t)
        else:
            if "*" in t or t in RESULTS:
                raise ValueError("Unexpected result in variation")
            variations += 1
        if not 0 <= depth <= 24:
            raise ValueError("Bad variation structure")
    if depth or body[last:].strip():
        raise ValueError("Incomplete PGN comment or variation")
    result = tokens.pop() if tokens and tokens[-1] in RESULTS else None
    if not result or h.get("Result", result) != result or any(t in RESULTS or "*" in t for t in tokens):
        raise ValueError("Require matching finished result in movetext and any Result tag")
    if variations > 3000:
        raise ValueError("Too many variation moves")
    if not 1 <= len(tokens) <= 1000:
        raise ValueError("Require 1–1000 completed plies")
    g = chess.pgn.read_game(io.StringIO(raw.lstrip("\ufeff")), Visitor=Strict)
    if not g or g.errors or len(list(g.mainline())) != len(tokens):
        raise ValueError("Unrecognized move text")
    stack = [g]
    count = 0
    while stack:
        parent = stack.pop()
        for child in parent.variations:
            if not child.move:
                raise ValueError("Null move in game")
            stack.append(child)
            count += 1
    if count != len(tokens) + variations:
        raise ValueError("Unrecognized variation token")
    return board, g, h, result, tokens


def minutes(tc):
    m = re.fullmatch(r"(\d{1,7})(?:\+(\d{1,4}))?", tc)
    if m:
        return int(m[1]), int(m[2] or 0)
    return None


def pool_for(tc):
    t = minutes(tc)
    if not t:
        return "daily" if re.fullmatch(r"1/\d+", tc) else "unknown"
    seconds = t[0] + 40 * t[1]
    return "bullet" if seconds < 180 else "blitz" if seconds < 600 else "rapid"


def replay(board, g, tokens, tc):
    plies: list[dict] = []
    clocks: dict[str, float | None] = {}
    limit = minutes(tc)
    history = digest(board.fen())
    for token, node in zip(tokens, g.mainline(), strict=True):
        move = node.move
        if (
            board.is_game_over()
            or not move
            or not board.is_legal(move)
            or board.parse_san(token) != move
        ):
            raise ValueError(f"Illegal move at ply {len(plies) + 1}")
        san = board.san(move)
        if token.endswith(("+", "#")) and not san.endswith(token[-1]):
            raise ValueError("Incorrect check or mate")
        side = "white" if board.turn else "black"
        pre = board.fen()
        clock = node.clock()
        if clock is not None and (clock < 0 or clock > 31536000):
            clock = None
        spent = None
        if limit and clock is not None and clocks.get(side) is not None and limit[0] > 0:
            delta = clocks[side] + limit[1] - clock
            if delta >= 0:
                spent = round(delta, 3)
        if (
            limit
            and clocks.get(side) is not None
            and clock is not None
            and clock > clocks[side] + limit[1]
        ):
            clock = None
        clocks[side] = clock
        material = sum(
            len(board.pieces(p, c)) * v
            for p, v in [(2, 3), (3, 3), (4, 5), (5, 9)]
            for c in [True, False]
        )
        phase = "Endgame" if material <= 20 else "Opening" if board.ply() < 20 else "Middlegame"
        num = str(board.fullmove_number) + ("." if board.turn else "...")
        board.push(move)
        outcome = board.outcome()
        plies.append(
            {
                "uci": move.uci(),
                "san": san,
                "side": side,
                "num": num,
                "pre": pre,
                "post": board.fen(),
                "history": history,
                "clock": clock,
                "spent": spent,
                "phase": phase,
                "comment": " ".join(node.comments),
                "terminal": outcome.termination.name if outcome else None,
            }
        )
        history = digest([history, move.uci()])
    return plies


def ingest(c, owner, raw, study=False, archive=None):
    a = archive or {}
    if a and a.get("rules") != "chess":
        raise ValueError("Unsupported variant")
    board, g, h, result, tokens = parse(raw)
    start = board.fen()
    tc = str(a.get("time_control", h.get("TimeControl", "?")))
    ps = replay(board, g, tokens, tc)
    if board.outcome() and board.result() != result:
        raise ValueError("Result contradicts board outcome")

    def player(key):
        item = a.get(key.lower(), {})
        name = h.get(key, "?")
        if item and item["username"].lower() != name.lower():
            raise ValueError("Player mismatch")
        rate = str(item.get("rating", h.get(key + "Elo", "")))
        return name, int(rate) if re.fullmatch(r"\d{1,5}", rate) else None

    w, wr = player("White")
    b, br = player("Black")
    side = "white" if w.lower() == owner else "black" if b.lower() == owner else None
    if (not side or w.lower() == b.lower()) and (not study or a):
        raise ValueError(
            "Player missing or ambiguous. Choose study only to keep this game outside statistics."
        )
    if w.lower() == b.lower():
        side = None
    source = a.get("url", h.get("Link", h.get("Site", "")))
    if not re.fullmatch(LINK, source):
        source = None
    ended = a.get("end_time")
    if a:
        if (
            not source
            or type(ended) != int
            or not 0 < ended <= now() + 300
            or type(a.get("rated")) != bool
        ):
            raise ValueError("Incomplete archive metadata")
        pair = [a[s]["result"] for s in ("white", "black")]
        drawn = {
            "agreed",
            "repetition",
            "stalemate",
            "insufficient",
            "50move",
            "timevsinsufficient",
            "winvsinsufficient",
            "draw",
        }
        lost = {
            "checkmated",
            "timeout",
            "resigned",
            "lose",
            "abandoned",
        }
        if not (
            (result == "1/2-1/2" and set(pair) <= drawn)
            or (
                result in RESULTS[:2]
                and pair[RESULTS.index(result)] == "win"
                and pair[1 - RESULTS.index(result)] in lost
            )
        ):
            raise ValueError("Unknown or contradictory archive result")
    date = None
    stamp = h.get("UTCDate", h.get("Date", ""))
    reliable = False
    try:
        date = dt.date.fromisoformat(stamp.replace(".", "-")).isoformat()
        if h.get("UTCDate") and h.get("UTCTime"):
            dt.datetime.fromisoformat(date + "T" + h["UTCTime"] + "+00:00")
            reliable = True
        if not ended and h.get("EndDate") and h.get("EndTime"):
            ended = dt.datetime.fromisoformat(
                h["EndDate"].replace(".", "-") + "T" + h["EndTime"] + "+00:00"
            ).timestamp()
    except ValueError:
        pass
    if a:
        assert ended is not None
        date = dt.datetime.fromtimestamp(ended, dt.UTC).date().isoformat()
    rev = digest([start, [p["uci"] for p in ps], result, w.lower(), b.lower()])
    identity = (
        digest([rev, stamp, h["UTCTime"]])
        if date
        and reliable
        and re.fullmatch(r"\d\d:\d\d:\d\d", h.get("UTCTime", ""))
        and "?" not in (w, b)
        else None
    )
    existing = c.execute(
        "select * from games where owner=? and (source=? or identity=? and (source is null or ? is null)) order by source is null limit 1",
        (owner, source, identity, source),
    ).fetchone()
    if (
        not existing
        and identity
        and c.execute("select 1 from games where owner=? and identity=?", (owner, identity)).fetchone()
    ):
        identity = None
    potential = c.execute("select 1 from games where owner=? and fingerprint=?", (owner, rev)).fetchone()
    opening = h.get("Opening", "")
    if not opening and h.get("ECOUrl", "").startswith("https://www.chess.com/openings/"):
        opening = h["ECOUrl"].split("/")[-1].replace("-", " ")
    opening = " ".join(filter(None, [h.get("ECO"), opening])) or "Unknown"
    pool = a.get("time_class", pool_for(tc))
    if pool not in ("bullet", "blitz", "rapid", "daily", "unknown"):
        pool = "unknown"
    values = {
        "owner": owner,
        "source": source,
        "identity": identity,
        "fingerprint": rev,
        "revision": rev,
        "imported": now(),
        "date": date,
        "ended": ended,
        "white": w,
        "black": b,
        "wr": wr,
        "br": br,
        "side": side,
        "opponent": (b if side == "white" else w) if side else f"{w} · {b}",
        "result": result,
        "outcome": (
            "Draw"
            if result == RESULTS[2]
            else "Win"
            if (side == "white") == (result == "1-0")
            else "Loss"
        )
        if side
        else "Study",
        "reason": h.get("Termination") or (" / ".join(pair) if a else None),
        "pool": pool,
        "control": tc,
        "rated": a.get("rated"),
        "opening": opening,
        "variant": "standard",
        "raw": raw,
        "headers": dump(h),
        "start": start,
        "plies": dump(ps),
        "total": len(ps),
    }
    if existing:
        gid = existing["id"]
        status = "Duplicate"
        if not a and existing["revision"] != rev:
            raise ValueError("This source link belongs to another game. Check the PGN headers.")
        if a and any(
            existing[k] != values[k]
            for k in ("raw", "rated", "ended", "wr", "br", "pool", "control", "reason", "source")
        ):
            if existing["revision"] != rev:
                c.execute(
                    "update jobs set stop_reason=status,status='stale',generation=generation+1 where game=?",
                    (gid,),
                )
                values.update(active=None, reviewed=0)
            c.execute(
                "update games set " + ",".join(k + "=?" for k in values) + " where id=?",
                [*values.values(), gid],
            )
            status = "Updated"
    else:
        gid = insert(c, "games", **values)
        status = "Imported • possible duplicate" if potential else "Imported"
    if status != "Duplicate" or existing["raw"] != raw:
        insert(
            c,
            "imports",
            game=gid,
            at=now(),
            raw=raw,
            metadata=dump({k: v for k, v in a.items() if k != "pgn"}),
        )
    if side:
        from .coverage import register

        register(c, gid, rev, owner, bool(a), bool(existing and existing["revision"] != rev))
    return {"id": gid, "status": status, "players": f"{w} – {b}"}
