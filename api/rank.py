import os
import statscc
from flask import Flask
from statscc import StatsCC, SiegeConfig

app = Flask(__name__)


def pick(obj, *names):
    for n in names:
        v = getattr(obj, n, None)
        if v is not None:
            return v
    return None


def fields(obj):
    try:
        return sorted(obj.model_dump().keys())
    except Exception:
        return sorted(vars(obj).keys())


def rank_text(config, slug):
    if slug is None:
        return None
    info = config.rank(slug)
    return getattr(info, "display", None) or str(slug)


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

        records = profile.ranked_season_records
        current = records.get(config.data.constants.slugs.current_season)
        if current is None:
            return "No ranked data this season yet", 200, {"Cache-Control": "no-store"}

        cur_rank = rank_text(config, pick(current, "rank"))
        cur_rp = pick(current, "rank_points", "rp", "points")

        best_rp, best_rank = 0, None
        for rec in records.values():
            rp = pick(rec, "max_rank_points", "max_rp") or 0
            if rp > best_rp:
                best_rp, best_rank = rp, pick(rec, "max_rank")
        peak = rank_text(config, best_rank)

        if cur_rank is None or cur_rp is None or peak is None:
            return ("Couldn't read fields. Record fields: " + ", ".join(fields(current)),
                    200, {"Cache-Control": "no-store"})

        text = (f"{display}'s current rank: {cur_rank} ({int(cur_rp):,} RP), "
                f"{display}'s Peak rank: {peak}, (Tracker: {name})")
        return text, 200, {"Content-Type": "text/plain; charset=utf-8",
                           "Cache-Control": ok_cache}
    except statscc.ValidationError as e:
        return f"Validation error: {e.issues}", 200, {"Cache-Control": "no-store"}
    except statscc.APIError as e:
        return f"Error: {e.status} {e.kind}", 200, {"Cache-Control": "no-store"}
    except Exception as e:
        return f"Error: {e!r}", 200, {"Cache-Control": "no-store"}


@app.route("/debug")
def debug():
    try:
        with StatsCC() as client:
            profile = client.profiles.get(os.environ["PROFILE_ID"])
        lines = []
        for k, v in profile.model_dump().items():
            if isinstance(v, dict):
                lines.append(f"{k}: dict, keys = {list(v.keys())[:8]}")
                first = next(iter(v.values()), None)
                if isinstance(first, dict):
                    lines.append(f"    fields of first value = {list(first.keys())}")
            elif isinstance(v, list):
                lines.append(f"{k}: list, length {len(v)}")
            else:
                lines.append(f"{k}: {type(v).__name__}")
        return "\n".join(lines), 200, {"Content-Type": "text/plain; charset=utf-8",
                                       "Cache-Control": "no-store"}
    except Exception as e:
        return f"Error: {e!r}", 200, {"Cache-Control": "no-store"}
