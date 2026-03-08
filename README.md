# cshflw

Personal cash flow tracker for the command line. Log expenses and income as they happen, see where your money goes.

No accounts to set up. No schema to plan. Categories emerge from use.

---

## Install

```
pip install git+https://github.com/spinchange/cshflw
```

To update:

```
pip install --upgrade git+https://github.com/spinchange/cshflw
```

Requires Python 3.10+.

---

## Usage

### Logging

```
spend AMOUNT CATEGORY[/subcategory] [note]
earn  AMOUNT CATEGORY[/subcategory] [note]
```

```
spend 4.50 food/coffee morning stop
spend 1800 housing/rent
spend 85 grocery
spend 45 gas reimbursable
earn 3200 paycheck biweekly
earn 500 freelance logo project
```

Categories are freeform — just type what makes sense. The `/subcategory` is optional and can be added whenever you want the detail.

### Viewing

```
spend today                  snapshot of today's entries
spend month                  this month, broken down by category
spend month 2026-02          any past month
spend summary                spending by category, last 30 days
spend summary 7              last 7 days
spend cat FOOD               all food entries, last 30 days
spend cat FOOD 60            last 60 days
spend log                    last 20 entries
spend log 50                 last 50 entries
spend help                   command reference
```

### Correcting mistakes

```
spend undo    remove the last expense entry
earn undo     remove the last income entry
```

---

## Data

Everything is stored in `~/.cshflw/`:

```
~/.cshflw/
  cshflw.db     SQLite database (all entries)
  config.txt    settings
```

The database is a plain SQLite file — open it with any SQLite browser if you need to inspect or edit data directly.

---

## Config

`~/.cshflw/config.txt` is created automatically on first run:

```
# cshflw config
# Set track_sync=true to mirror every entry to track.ps1
track_sync=false
track_path=C:\Users\user\Documents\track.ps1
```

### track_sync

If you use [track.ps1](https://github.com/spinchange/track) for habit and trigger logging, enabling `track_sync` will silently mirror every `spend` and `earn` entry into track as a `CATEGORY:AMOUNT` trigger. Set and forget — no extra commands needed.

```
track_sync=true
```

With sync enabled:

```
spend 4.50 food/coffee   ->   track logs  FOOD:4.50
earn 3200 paycheck       ->   track logs  PAYCHECK:3200
```

This lets you use track's stats, charts, and correlation features on your spending data:

```
track stats FOOD 30
track chart HOUSING 90
track correlate FOOD MOOD
```

---

## Examples

```
# morning
spend 4.50 food/coffee

# groceries
spend 127 food/grocery weekly shop

# bills
spend 1800 housing/rent
spend 120 utilities/electric
spend 65 subscriptions

# payday
earn 3200 paycheck

# end of month review
spend month
spend summary
spend cat food 30
```

---

## License

MIT
