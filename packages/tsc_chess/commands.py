import os
import re
import sys

try:
    from .tools import handle_action, tsc_chess_stats
except Exception:
    _dir = os.path.dirname(os.path.abspath(__file__))
    if _dir and _dir not in sys.path:
        sys.path.insert(0, _dir)
    from tools import handle_action, tsc_chess_stats  # type: ignore


def _dual(msg: str, hi: str = "") -> str:
    clean = (msg or "").strip()
    return f"{clean} ||| {(hi or clean).strip()}"


def _pick_diff(low: str) -> str:
    for d in ("Beginner", "Easy", "Medium", "Hard", "Expert", "Master"):
        if d.lower() in low:
            return d
    return "Medium"


def handle_command(user_text: str, norm_text: str = "", low: str = "") -> str | None:
    text = (norm_text or user_text or "").strip()
    l = (low or text.lower()).strip()
    if not l or "chess" not in l:
        return None

    if any(p in l for p in ("new chess", "naya chess", "chess start", "start chess", "chess reset")):
        color = "black" if "black" in l else "white"
        diff = _pick_diff(l)
        res = handle_action("new_game", {"mode": "computer", "player_color": color, "difficulty": diff})
        return _dual(
            res.get("message", "New TSC Chess game started."),
            f"टीएससी चेस का नया गेम {diff} लेवल पर शुरू हो गया है।",
        )

    if any(p in l for p in ("tsc chess kholo", "open tsc chess", "chess kholo", "open chess")):
        st = handle_action("state")
        return _dual(
            f"TSC Chess ready hai ({st.get('move_count', 0)} moves, {st.get('turn', 'white')} to move). Store → Installed → Open App se board kholein ya yahin voice mein 'chess move e2e4' bolein!",
            "टीएससी चेस तैयार है... स्टोर में इंस्टॉल्ड से बोर्ड खोल लें या सीधे यहीं चाल बोलें।",
        )

    if any(p in l for p in ("chess undo", "undo chess", "chess wapas")):
        res = handle_action("undo")
        return _dual(res.get("message", "Undone."), "पिछली चाल वापस ले ली है।")

    if any(p in l for p in ("chess hint", "chess suggestion", "chess best move")):
        res = handle_action("hint", {"level": 2})
        return _dual(res.get("message", "Hint ready."), res.get("message", "Hint ready."))

    if any(p in l for p in ("chess resign", "resign chess")):
        res = handle_action("resign")
        return _dual(res.get("message", "Resigned."), "आपने चेस गेम रिज़ाइन कर दिया है।")

    if any(p in l for p in ("chess stats", "chess profile", "chess status")):
        msg = tsc_chess_stats()
        return _dual(msg, msg)

    m_move = re.search(r"\b([a-h][1-8])\s*(?:to|se|-|\s)?\s*([a-h][1-8])\s*([qrbn])?\b", l)
    if m_move and any(w in l for w in ("move", "chal", "khel", "play", "to", "tsc")):
        uci = f"{m_move.group(1)}{m_move.group(2)}{m_move.group(3) or ''}"
        res = handle_action("move", {"move": uci})
        msg = res.get("message", f"Move {uci}")
        if res.get("ok"):
            ai_s = res.get("ai_san") or ""
            hi = f"आपने {res.get('player_san', uci)} चला... मैंने {ai_s} चला है।" if ai_s else f"आपने {uci} चल दिया है।"
            return _dual(msg, hi)
        return _dual(msg, f"{uci} लीगल चाल नहीं है।")

    return None
