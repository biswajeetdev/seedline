# Seedline

**Live roles at startups that just raised.** Every listing comes straight from the company's own job board and is refreshed every 6 hours.

**Live site:** https://biswajeetdev.github.io/seedline/

Seedline reads YC's public directory, 13 funding-news feeds, the Hacker News "Who is hiring" thread and a curated list of funded startups in the US, Europe and India. It finds each company's job board and pulls the open roles. Then it tags every role with what job seekers actually filter on: years of experience asked, whether someone in India can take it, how remote the role really is, track, level and salary.

**First sync (2026-11-30):** 10,346 open roles at 562 companies, read from 377 job boards, with 555 open to candidates in India and 48 funding rounds parsed from 13 feeds. The original global radar listed 1,743 roles at 466 startups.

## What it does better than the radar it started from

Seedline began as a reverse-engineering of [Freshly Funded Startups Radar](https://github.com/hemant2ai/Freshly-Funded-Startups-Hiring) and its [India edition](https://github.com/hemant2ai/India-Startups-Hiring) (both MIT). The changes:

| | Original radars | Seedline |
|---|---|---|
| Sites | Two separate sites (global, India) | One site with an "Open to India" switch |
| Job-board types | Ashby, Greenhouse, Lever, Workable (+ Keka in India) | Ashby, Greenhouse, Lever, Workable, Recruitee, SmartRecruiters, Keka |
| Companies | 18 hand-picked boards + up to 350 YC probes | Merged curated boards, a 166-startup watchlist, every hiring YC company from 2022 on, and companies parsed from funding news |
| Funding feeds | 5 | 13, covering US, Europe, India, Southeast Asia, Latin America and Africa |
| Funding news | Shown as headlines only | Each round is matched to the company's job board, so you see its open roles |
| Remote roles | Singapore or UK roles could show up as "Worldwide / Anywhere" | Remote scope is parsed (worldwide, region, or country) and tested |
| Experience | Not captured | Minimum years parsed from each listing, with a slider filter |
| Team size | Hardcoded guesses for curated companies | Only YC-reported sizes; blank when unknown |
| Freshness | Posted date only | A "first seen" date kept across syncs, plus "New" badges and an RSS feed of new roles |
| Deploys | Data commit and Pages deploy in separate workflows | One workflow syncs, tests and deploys, so the site never goes stale |
| UI | Single long table | Instant search, counted filters, quick presets, saved roles, shareable filter URLs, role detail view, CSV export, dark mode and mobile layout |

## How it works

```
config/sources.json        curated boards, watchlist, funding feeds, HN + YC settings
sync/sources.py            YC directory, funding-news RSS, HN Who is hiring
sync/ats.py                job-board adapters + board discovery
sync/enrich.py             track, level, years, geography, India eligibility, salary
sync/build.py              orchestration -> site/data/{radar.json, funding.json, jobs.csv, feed.xml}
state/ats_map.json         which board each company uses (re-probed every 10 days)
state/first_seen.json      when each role first appeared
site/                      static front end (vanilla JS modules, no build step)
```

The sync runs on GitHub Actions every 6 hours. It uses only the Python standard library and stops itself before a time budget runs out. Board discovery is cached, so later runs only probe new companies. A company found through funding news is linked to a board only when the board's name matches, which keeps generic slugs from pointing at the wrong company.

## Run it locally

```bash
python -m unittest discover -s tests   # parser tests
python -m sync.build                   # full sync (first run takes ~10-20 min while it discovers boards)
python -m sync.build --quick           # curated + cached boards only
python -m http.server -d site 8000     # open http://localhost:8000
```

## Add a company

Add its board to `boards` in `config/sources.json` (`ats` is one of `ashby`, `greenhouse`, `lever`, `workable`, `recruitee`, `smartrecruiters`, `keka`), or add its name and website to `watchlist` and let discovery find the board. Then open a pull request.

## Caveats

Experience, location and salary are parsed from listing text, so they can be wrong. Always read the posting before applying. HN entries link back to the original comment, and email addresses in them are never copied.

## License

MIT. See `LICENSE`, and `NOTICE` for the original projects this builds on.
