"""cshflw - personal cash flow tracker"""

import sqlite3
import subprocess
import click
from pathlib import Path
from datetime import datetime, date, timedelta
from collections import defaultdict

# --- DB / Config -------------------------------------------------------------

DB_DIR      = Path.home() / ".cshflw"
DB_PATH     = DB_DIR / "cshflw.db"
CONFIG_PATH = DB_DIR / "config.txt"

DEFAULTS = {
    "track_sync": "false",
    "track_path": str(Path.home() / "Documents" / "track.ps1"),
}


def load_config() -> dict:
    config = dict(DEFAULTS)
    if CONFIG_PATH.exists():
        for line in CONFIG_PATH.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                config[k.strip()] = v.strip()
    return config


def ensure_config():
    if not CONFIG_PATH.exists():
        DB_DIR.mkdir(exist_ok=True)
        CONFIG_PATH.write_text(
            "# cshflw config\n"
            "# Set track_sync=true to mirror every entry to track.ps1\n"
            f"track_sync={DEFAULTS['track_sync']}\n"
            f"track_path={DEFAULTS['track_path']}\n"
        )


def get_db() -> sqlite3.Connection:
    DB_DIR.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS entries (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            ts          TEXT NOT NULL,
            date        TEXT NOT NULL,
            direction   TEXT NOT NULL,
            category    TEXT NOT NULL,
            subcategory TEXT,
            amount      REAL NOT NULL,
            note        TEXT
        )
    """)
    conn.commit()
    return conn


# --- Helpers -----------------------------------------------------------------

def parse_category(raw: str) -> tuple[str, str | None]:
    parts = raw.split("/", 1)
    return parts[0].upper(), (parts[1].upper() if len(parts) > 1 else None)


def fmt(n: float) -> str:
    return f"${n:,.2f}"


def hr(n: int = 46) -> str:
    return "  " + "-" * n


def sync_to_track(category: str, amount: float, config: dict):
    if config.get("track_sync", "false").lower() != "true":
        return
    track = Path(config["track_path"])
    if not track.exists():
        return
    trigger = f"{category}:{amount:g}"
    subprocess.Popen(
        ["powershell", "-ExecutionPolicy", "Bypass", "-File", str(track), trigger],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def log_entry(direction: str, amount: float, category: str, subcategory: str | None, note: str | None):
    config = load_config()
    now    = datetime.now()
    ts     = now.strftime("%Y-%m-%dT%H:%M:%S")
    d      = now.strftime("%Y-%m-%d")
    with get_db() as conn:
        conn.execute(
            "INSERT INTO entries (ts, date, direction, category, subcategory, amount, note) VALUES (?,?,?,?,?,?,?)",
            (ts, d, direction, category, subcategory, amount, note or None),
        )
    sync_to_track(category, amount, config)
    label  = f"{category}/{subcategory}" if subcategory else category
    arrow  = "+" if direction == "in" else "-"
    n_str  = f"  {note}" if note else ""
    click.echo(f"  {arrow} {fmt(amount)}  {label}{n_str}")


# --- spend -------------------------------------------------------------------

@click.command(context_settings=dict(ignore_unknown_options=True, allow_extra_args=True))
@click.argument("args", nargs=-1, type=click.UNPROCESSED)
def spend(args):
    """Log expenses and view spending.\n
    spend 4.50 food/coffee [note]   log expense\n
    spend today                     today's entries\n
    spend month [YYYY-MM]           monthly breakdown\n
    spend summary [days]            30-day category summary\n
    spend cat CATEGORY [days]       drill into a category\n
    spend log [n]                   last n entries\n
    spend undo                      remove last expense\n
    spend help                      full command reference
    """
    ensure_config()
    if not args:
        _today()
        return

    subcmd = args[0].lower()

    if subcmd == "today":
        _today()
    elif subcmd == "month":
        _month(args[1] if len(args) > 1 else None)
    elif subcmd == "summary":
        days = int(args[1]) if len(args) > 1 and args[1].isdigit() else 30
        _summary(days)
    elif subcmd == "cat":
        if len(args) < 2:
            click.echo("  Usage: spend cat CATEGORY [days]")
            return
        days = int(args[2]) if len(args) > 2 and args[2].isdigit() else 30
        _cat(args[1].upper(), days)
    elif subcmd == "log":
        n = int(args[1]) if len(args) > 1 and args[1].isdigit() else 20
        _log(n)
    elif subcmd == "undo":
        _undo("out")
    elif subcmd == "help":
        _help()
    else:
        try:
            amount = float(args[0])
        except ValueError:
            click.echo(f"  Unknown command: {args[0]}")
            click.echo("  Try: spend 4.50 food/coffee")
            return
        if len(args) < 2:
            click.echo("  Usage: spend AMOUNT CATEGORY[/sub] [note]")
            return
        cat, sub = parse_category(args[1])
        note = " ".join(args[2:]) or None
        log_entry("out", amount, cat, sub, note)


# --- earn --------------------------------------------------------------------

@click.command(context_settings=dict(ignore_unknown_options=True, allow_extra_args=True))
@click.argument("args", nargs=-1, type=click.UNPROCESSED)
def earn(args):
    """Log income.\n
    earn 3200 paycheck [note]   log income\n
    earn undo                   remove last income entry
    """
    ensure_config()
    if not args:
        click.echo("  Usage: earn AMOUNT CATEGORY[/sub] [note]")
        return
    if args[0].lower() == "undo":
        _undo("in")
        return
    try:
        amount = float(args[0])
    except ValueError:
        click.echo(f"  Invalid amount: {args[0]}")
        return
    if len(args) < 2:
        click.echo("  Usage: earn AMOUNT CATEGORY[/sub] [note]")
        return
    cat, sub = parse_category(args[1])
    note = " ".join(args[2:]) or None
    log_entry("in", amount, cat, sub, note)


# --- Views -------------------------------------------------------------------

def _today():
    today = date.today().isoformat()
    with get_db() as conn:
        rows = conn.execute(
            "SELECT direction, category, subcategory, amount, note, ts FROM entries WHERE date=? ORDER BY ts",
            (today,),
        ).fetchall()

    if not rows:
        click.echo(f"\n  No entries today ({today}).\n")
        return

    out_rows = [r for r in rows if r[0] == "out"]
    in_rows  = [r for r in rows if r[0] == "in"]
    total_out = sum(r[3] for r in out_rows)
    total_in  = sum(r[3] for r in in_rows)

    click.echo(f"\n  Today - {today}")
    click.echo(hr())

    if out_rows:
        for _, cat, sub, amt, note, ts in out_rows:
            label = f"{cat}/{sub}" if sub else cat
            n_str = f"  {note}" if note else ""
            click.echo(f"  {ts[11:16]}  {label:<22} {fmt(amt)}{n_str}")
        click.echo(f"  {'SPENT':<29} {fmt(total_out)}")

    if in_rows:
        click.echo()
        for _, cat, sub, amt, note, ts in in_rows:
            label = f"{cat}/{sub}" if sub else cat
            n_str = f"  {note}" if note else ""
            click.echo(f"  {ts[11:16]}  {label:<22} {fmt(amt)}{n_str}")
        click.echo(f"  {'EARNED':<29} {fmt(total_in)}")

    if in_rows and out_rows:
        net  = total_in - total_out
        sign = "+" if net >= 0 else ""
        click.echo(f"  {'NET':<29} {sign}{fmt(net)}")

    click.echo()


def _month(month_str: str | None = None):
    if month_str:
        try:
            datetime.strptime(month_str, "%Y-%m")
            prefix = month_str
        except ValueError:
            click.echo("  Usage: spend month [YYYY-MM]")
            return
    else:
        prefix = date.today().strftime("%Y-%m")

    with get_db() as conn:
        rows = conn.execute(
            "SELECT direction, category, subcategory, amount FROM entries WHERE date LIKE ? ORDER BY category",
            (f"{prefix}%",),
        ).fetchall()

    if not rows:
        click.echo(f"\n  No entries for {prefix}.\n")
        return

    out_rows  = [r for r in rows if r[0] == "out"]
    in_rows   = [r for r in rows if r[0] == "in"]
    total_out = sum(r[3] for r in out_rows)
    total_in  = sum(r[3] for r in in_rows)

    # build category totals + subcategory breakdown
    cat_totals: dict[str, float] = defaultdict(float)
    cat_subs:   dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for _, cat, sub, amt in out_rows:
        cat_totals[cat] += amt
        if sub:
            cat_subs[cat][sub] += amt

    bar_w  = 20
    max_amt = max(cat_totals.values(), default=1)

    click.echo(f"\n  {prefix}")
    click.echo(hr())

    for cat in sorted(cat_totals, key=lambda c: -cat_totals[c]):
        total = cat_totals[cat]
        bar   = "#" * int(total / max_amt * bar_w)
        click.echo(f"  {cat:<16} {bar:<{bar_w}}  {fmt(total)}")
        for sub, amt in sorted(cat_subs[cat].items(), key=lambda x: -x[1]):
            click.echo(f"    {sub:<14} {'':<{bar_w}}  {fmt(amt)}")

    click.echo(hr())
    click.echo(f"  {'SPENT':<38} {fmt(total_out)}")

    if in_rows:
        click.echo()
        in_by_cat: dict[str, float] = defaultdict(float)
        for _, cat, sub, amt in in_rows:
            in_by_cat[cat] += amt
        for cat, total in sorted(in_by_cat.items(), key=lambda x: -x[1]):
            click.echo(f"  {cat:<38} {fmt(total)}")
        click.echo(f"  {'EARNED':<38} {fmt(total_in)}")
        net  = total_in - total_out
        sign = "+" if net >= 0 else ""
        click.echo(f"  {'NET':<38} {sign}{fmt(net)}")

    click.echo()


def _summary(days: int = 30):
    cutoff = (date.today() - timedelta(days=days)).isoformat()
    with get_db() as conn:
        rows = conn.execute(
            "SELECT direction, category, amount FROM entries WHERE date>=? ORDER BY category",
            (cutoff,),
        ).fetchall()

    if not rows:
        click.echo(f"\n  No entries in last {days} days.\n")
        return

    out_by_cat: dict[str, float] = defaultdict(float)
    in_by_cat:  dict[str, float] = defaultdict(float)
    for direction, cat, amt in rows:
        (out_by_cat if direction == "out" else in_by_cat)[cat] += amt

    total_out = sum(out_by_cat.values())
    total_in  = sum(in_by_cat.values())

    click.echo(f"\n  Summary - last {days} days")
    click.echo(hr())

    if out_by_cat:
        click.echo("  SPENDING")
        max_amt = max(out_by_cat.values())
        for cat, amt in sorted(out_by_cat.items(), key=lambda x: -x[1]):
            pct = int(amt / total_out * 100)
            bar = "#" * int(amt / max_amt * 20)
            click.echo(f"    {cat:<14} {bar:<20}  {fmt(amt)} ({pct}%)")
        click.echo(f"  {'TOTAL':<36} {fmt(total_out)}")

    if in_by_cat:
        click.echo()
        click.echo("  INCOME")
        for cat, amt in sorted(in_by_cat.items(), key=lambda x: -x[1]):
            click.echo(f"    {cat:<34} {fmt(amt)}")
        click.echo(f"  {'TOTAL':<36} {fmt(total_in)}")

    if out_by_cat and in_by_cat:
        net  = total_in - total_out
        sign = "+" if net >= 0 else ""
        click.echo(f"\n  NET  {sign}{fmt(net)}")

    click.echo()


def _cat(category: str, days: int = 30):
    cutoff = (date.today() - timedelta(days=days)).isoformat()
    with get_db() as conn:
        rows = conn.execute(
            "SELECT date, subcategory, amount, note FROM entries "
            "WHERE direction='out' AND category=? AND date>=? ORDER BY date",
            (category, cutoff),
        ).fetchall()

    if not rows:
        click.echo(f"\n  No entries for {category} in last {days} days.\n")
        return

    total = sum(r[2] for r in rows)
    click.echo(f"\n  {category} - last {days} days")
    click.echo(hr())

    for d, sub, amt, note in rows:
        label = f"/{sub}" if sub else ""
        n_str = f"  {note}" if note else ""
        click.echo(f"  {d}  {label:<14} {fmt(amt)}{n_str}")

    click.echo(hr())
    click.echo(f"  Total  {fmt(total)}  ({len(rows)} entries)\n")


def _log(n: int = 20):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT ts, direction, category, subcategory, amount, note FROM entries ORDER BY ts DESC LIMIT ?",
            (n,),
        ).fetchall()

    if not rows:
        click.echo("\n  No entries yet.\n")
        return

    click.echo()
    for ts, direction, cat, sub, amt, note in reversed(rows):
        label = f"{cat}/{sub}" if sub else cat
        arrow = "+" if direction == "in" else "-"
        n_str = f"  {note}" if note else ""
        click.echo(f"  {ts[:16]}  {arrow} {label:<22} {fmt(amt)}{n_str}")
    click.echo()


def _undo(direction: str):
    label_dir = "expense" if direction == "out" else "income"
    with get_db() as conn:
        row = conn.execute(
            "SELECT id, ts, category, subcategory, amount FROM entries WHERE direction=? ORDER BY ts DESC LIMIT 1",
            (direction,),
        ).fetchone()
        if not row:
            click.echo(f"  No {label_dir} entries to undo.")
            return
        id_, ts, cat, sub, amt = row
        label = f"{cat}/{sub}" if sub else cat
        conn.execute("DELETE FROM entries WHERE id=?", (id_,))
    click.echo(f"  Removed: {label} {fmt(amt)} @ {ts[:16]}")


def _help():
    click.echo("""
  cshflw - personal cash flow tracker
  ------------------------------------------------
  LOGGING
    spend AMOUNT CATEGORY[/sub] [note]   log expense
    earn  AMOUNT CATEGORY[/sub] [note]   log income
    spend undo                            remove last expense
    earn  undo                            remove last income

  VIEWING
    spend today                           today's entries
    spend month [YYYY-MM]                 monthly breakdown
    spend summary [days]                  category totals (default 30d)
    spend cat CATEGORY [days]             drill into a category
    spend log [n]                         last n entries (default 20)

  EXAMPLES
    spend 4.50 food/coffee
    spend 1800 housing/rent march
    spend 85 grocery
    earn 3200 paycheck biweekly
    spend month
    spend month 2026-02
    spend cat food 60
    spend summary 7
""")
