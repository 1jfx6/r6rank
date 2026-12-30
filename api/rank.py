import os
from itertools import chain

import statscc
from flask import Flask
from werkzeug.exceptions import HTTPException
from statscc import StatsCC, SiegeConfig

app = Flask(__name__)

FRIENDLY = os.environ.get("ERROR_MESSAGE", "Rank info is unavailable right now, try again in a few minutes!")
SHOW_ERRORS = os.environ.get("SHOW_ERRORS") == "1"


def friendly(e):
    print("rank error:", repr(e))  # actual error in vercel runtime
    if SHOW_ERRORS:
        return f"Error: {e!r}", 200, {"Cache-Control": "no-store"}
    return FRIENDLY, 200, {"Content-Type": "text/plain; charset=utf-8",
                           "Cache-Control": "no-store"}


@app.errorhandler(Exception)
def on_error(e):
    if isinstance(e, HTTPException):
        return e
    return friendly(e)

def pick(obj, *names):
    for n in names:
        v = getattr(obj, n, None)
        if v is not None:
            return v
    return None


def rank_text(config, slug):
    if slug is None:
        return None
    info = config.rank(slug)
    return getattr(info, "display", None) or str(slug)


def current_text(config, records, season):
    rec = (records or {}).get(season)
    if rec is None:
        return "Unranked"
    slug = pick(rec, "rank")
    rp = pick(rec, "rank_points")
    if slug is None or rp is None or int(rp) <= 0:
        return "Unranked"
    return f"{rank_text(config, slug)} ({int(rp):,} RP)"


@app.route("/")
@app.route("/api/rank")
def rank():
    name = os.environ.get("PLAYER_NAME", "Player")
    display = os.environ.get("DISPLAY_NAME", "Player")
    secs = int(os.environ.get("CACHE_SECONDS", "60"))
    ok_cache = f"public, s-maxage={secs}" if secs > 0 else "no-store"
    try:
        with StatsCC() as client:  # reads STATSCC_API_KEY
            config = SiegeConfig.from_entity(client.config.get())
            profile = client.profiles.get(os.environ["PROFILE_ID"])

        season = config.data.constants.slugs.current_season
        flex = profile.ranked_season_records or {}
        solo = profile.ranked_solo_season_records or {}

        solo_now = current_text(config, solo, season)
        flex_now = current_text(config, flex, season)

        best_rp, best_slug = 0, None
        for rec in chain(flex.values(), solo.values()):
            rp = pick(rec, "max_rank_points") or 0
            if rp > best_rp:
                best_rp, best_slug = rp, pick(rec, "max_rank")
        peak = rank_text(config, best_slug) or "Unranked"

        text = (f"{display}'s S/D rank: {solo_now}, "
                f"{display}'s Flex rank: {flex_now}, "
                f"{display}'s Peak rank: {peak}, (Tracker: {name} | stats.cc)")
        return text, 200, {"Content-Type": "text/plain; charset=utf-8",
                           "Cache-Control": ok_cache}
    except statscc.APIError as e:
        if getattr(e, "status", None) == 429:
            print("rank error:", repr(e))
            return "Rank lookups are maxed out for now, try again later!", 200, {"Cache-Control": "no-store"}
        return friendly(e)
    except Exception as e:
        return friendly(e)
