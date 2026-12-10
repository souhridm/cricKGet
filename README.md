# cricKGet

**A cricket knowledge graph and data explorer for the IPL.** Every player, team and season since 2008, linked by who
played with whom, with each XI checked against the 14 roles a T20 side needs and every auction, retention and trade
tied back to the gaps it was meant to fill.

**Live site: https://souhridm.github.io/cricKGet-site/** (search any player or team, explore the graphs, download the data)

- **Player networks.** One graph per franchise: players linked by games played together, grouped into teammate
  eras (Louvain), sized by performance or network centrality. Grouped, radial and free layouts, a teammate path finder,
  full screen.
- **Age chart.** Every player-season by age, with the median at each year.
- **Squad completeness.** Each XI matched to 14 role slots (openers, phase bowlers, spinner, keeper and so on),
  team by season.
- **Auctions and moves.** 1,556 auction sales and 1,183 retentions, trades and signings from 2009 to 2026, and who
  held last season's weak slots afterwards.

A personal project. Data from [Cricsheet](https://cricsheet.org/), Wikidata and Wikipedia; see [Data](#data).

## Quick start

```bash
git clone https://github.com/souhridm/cricKGet.git
cd cricKGet
open dashboard/index.html        # the whole explorer in one file: data and D3 embedded, works offline
```

`dashboard/index.html#csk` opens on a team, `#csk/p=MS%20Dhoni` on a player, `#csk/tab=auc` on a tab.
To rebuild from the raw data, see [Build](#build).

## Layout

| Path | What |
|---|---|
| `dashboard/template.html` | the explorer page (D3); `scripts/render.py` fills in the data and writes `dashboard/index.html` |
| `site_src/` | website pages, shared `theme.css`, search script and images |
| `scripts/` | fetch, parse, build and analysis scripts (Python 3), site build and publish |
| `data/` | built outputs (JSON, CSV) and cached Wikipedia and Wikidata replies; raw Cricsheet files are fetched, not stored |
| `vendor/` | D3 v7.9.0 (ISC licence) |

## Questions

1. **Which ages do players do best at?** Age chart: a 2D kernel density of player-seasons (or the dots themselves),
   with seasons outside the outermost contour drawn and the furthest named, a smoothed median by age (each age pooled
   with the years either side), a least-squares trend line or quadratic curve with a 95% band, and tiles for the slope
   (with its CI), best and worst medians, best and worst seasons and the ages covered.
2. **How complete was each XI?** Every XI is checked against 14 role slots (below). Coverage = slots filled, quality =
   how good the slot holders were.
3. **Can individual performances carry a squad with gaps?** Compare quality and star power (best three players) as
   predictors of win %.
4. **Did auctions fill the gaps?** Link each sale, trade, signing and retention to the team's gaps from the season
   before, then check who held those slots afterwards and how they came to the team.

## Findings so far

- Quality of the slot holders tracks win % (r about 0.60, 0.55 to 0.62 under every threshold variant). The best three
  players alone give r about 0.42 and add almost nothing once quality is known. Slots filled gives r about 0.31; most
  XIs fill most slots (mean coverage 0.92), so it has little room to vary.
- Blank sixth bowlers went from 9% of XIs before 2023 to 24% since, in line with the impact-player rule.
- 53% of buys had an earlier IPL role. 13% of those had a role in one of the team's gap slots, against 11% when the
  same buys are compared with a random other team's gaps in that auction (95% range 9 to 13%). Teams buy for their
  gaps only a little more often than chance would give.
- 80% of gaps at least halve the next season, and it makes no difference whether the team bought a player with that
  role (79%) or not (81%). Most gaps close on their own (regression to the mean, existing players moving roles).
- Buys hold a gap slot in 16% of its matches after a regular auction and 71% after a mega auction.
- Who held a gap slot the next season, after a regular auction: players already in the squad 70% (retained 25%,
  kept on 38%, no record 7%), auction buys 15%, trades and signings 3%, still short 12%. After a mega auction: auction
  buys 71%, already in the squad 16%. Between mega auctions gaps are mostly closed by the players a team already has.
- Trades fit a gap of the team trading in about as often as auction buys do (13% of trades with an earlier role).
- Price rank tracks the buy's best earlier role score only weakly (r = 0.20). 97% of the top 10% most expensive buys
  played that season, against 52% of the cheapest half. Buys with no IPL record are 47% of buys and 24% of spend.

All of this is descriptive. Completeness uses same-season performance, so it describes the team that played rather
than predicting one.

## Open questions

- Does a gap that stays open cost wins, after allowing for quality elsewhere in the XI?
- Replacement signings are listed only for some years (2011, 2012, 2014, 2015); a fuller list would move some
  "no record" players into replacements (Phil Salt at KKR in 2024, for one).
- Which roles are cheapest to fill per unit of quality at auction?
- Extend to other T20 leagues on Cricsheet (BBL, PSL, CPL, SA20) with the same scripts.

## Data

| What | Source | Notes |
|---|---|---|
| Matches, XIs, ball-by-ball | [Cricsheet](https://cricsheet.org/downloads/) `ipl_json.zip` | 1,243 IPL matches, 2008 to 2026-05-24 |
| Player IDs | Cricsheet `register/people.csv` | maps each player to an ESPNcricinfo ID |
| Nationality | Cricsheet men's T20I/ODI/Test zips | side with most internationals; composite XIs ignored |
| Birth dates, full names | Wikidata SPARQL on ESPNcricinfo ID (P2697) | cached in `data/wikidata_cache.json` |
| Bowling style, listed role | Wikipedia cricketer infoboxes | `data/wiki_roles.csv` |
| Auction sales and prices | Wikipedia "List of YYYY Indian Premier League personnel changes" | 2009 to 2026; no page for 2008 |
| Retentions, trades, signings | same pages | retention lists for 2011, 2014, 2018-2026; trades most years |

ESPNcricinfo blocks automated access (Akamai 403), so it is not scraped.

Nationality fallbacks, in order: international caps for a Full Member; Wikidata citizenship if the caps are for an
associate (Sohal and Theron later played for the USA) or if the player is uncapped; India if uncapped and Wikidata has
nothing (every such case checked was an Indian domestic player). **Cricsheet has no Afghanistan matches**, so Afghans
come from Wikidata.

`data/overrides.csv` holds hand fixes (`cricsheet_name,dob,name,country`; blank keeps the source value, dob `unknown`
drops a known-wrong date). Wikidata had wrong countries (Russell, Narine, Gayle as Australia) and wrong birth dates
(Deepak Chahar as 1972). 36 players (mostly recent domestic ones) have no birth date and are left out of the age chart.

## Build

Raw Cricsheet files (about 1.4 GB unzipped) are not in the repo; fetch them first. Wikipedia and Wikidata replies are
cached in `data/raw/wiki_*.json`, `data/raw/wiki_auction/` and `data/wikidata_cache.json`, so a rebuild makes few
requests. Built outputs in `data/` are committed.

```bash
sh scripts/get_cricsheet.sh               # -> data/raw/ipl/, data/raw/intl/, data/raw/people.csv
python3 -I scripts/build_nationality.py   # -> data/nationality.csv
python3 -I scripts/build_ipl.py           # -> data/ipl.json (queries Wikidata for uncached players)
python3 -I scripts/fetch_wikipedia.py     # -> data/wiki_roles.csv (bowling style, listed role; cached)
python3 -I scripts/build_roles.py         # -> data/roles.json, xi_slots.csv, team_seasons.csv, completeness.json
python3 -I scripts/analyse_completeness.py   # prints win % against coverage, quality and star power
python3 -I scripts/sensitivity_roles.py      # same, with each role threshold varied
python3 -I scripts/fetch_auctions.py      # -> data/raw/wiki_auction/YYYY.html (cached)
python3 -I scripts/parse_auctions.py --resolve   # -> data/auctions.csv (--resolve follows Wikipedia redirects; cached)
python3 -I scripts/parse_moves.py         # -> data/squad_moves.csv (retentions, trades, replacement and other signings)
python3 -I scripts/build_auctions.py      # -> data/acquisitions.csv, auction_gaps.csv, auctions.json
python3 -I scripts/analyse_auctions.py    # prints targeting, gap closure and price results
python3 -I scripts/render.py              # -> dashboard/index.html
```

Python 3 with `scipy` and `beautifulsoup4` + `lxml`.

`build_ipl.py` prints players with no birth date and uncapped players not marked India; check those after a data refresh.

## Franchises

Renames are merged: Delhi Daredevils/Capitals, Kings XI Punjab/Punjab Kings, Royal Challengers Bangalore/Bengaluru,
Rising Pune Supergiants/Supergiant. Deccan Chargers and Sunrisers Hyderabad are kept apart (different owners).
Former teams: Deccan Chargers, Pune Warriors, Kochi Tuskers Kerala, Rising Pune Supergiant, Gujarat Lions.

## Website

Live at https://souhridm.github.io/cricKGet-site/, served by GitHub Pages from `souhridm/cricKGet-site` (built site
only). Pages: home with player and team search (`data/search.json`), the explorer as `explore.html`, and a data page
with sources, licences and every download plus a zip.

```bash
python3 -I scripts/render.py && python3 -I scripts/build_site.py   # -> site/ (gitignored)
scripts/publish_site.sh                                            # one fresh commit, force-pushed to cricKGet-site
```

All pages share `site_src/theme.css` (linked by the site pages, inlined into the explorer by `render.py`): green,
white and black, a muted green on white in light mode and a neon green on black in dark mode, following the system
unless the nav toggle picks one.

## Player links

Every player name in the Explore charts (auction table and gap holders, squad completeness slot holders, player
table, named age-chart outliers and the Best/Worst season tiles, network side panel) links to that player's card on
the home page, `index.html#p=<Cricsheet id>`. Clicking a dot in the age chart does the same. On the home card the
"Played most with" names open their own cards. A name shared by two players stays plain text.

## Network view

- **All teams (default).** The league-wide graph: players are added pair by pair, strongest pairs first (most
  games together across all franchises), until the player count is reached. Pick a franchise in the Team list to
  show only that team.
- **Players.** On a team, the players with most games in the selected seasons, 20 to all of them (minus and plus buttons).
  A player searched for or opened from a link is always drawn.
- **Layout.** *Grouped* (default) draws each group as a compact spiral (best-linked players in the middle), groups
  side by side in order. *Radial* puts every player on one ring, groups in order with gaps between them; inside a
  group players are re-ordered so each sits near the teammates they played most with, and links curve through the
  middle of the ring, more the further apart the two players sit. *Free* is a force layout with unlinked players on a
  ring outside. Layouts are settled before drawing; *Re-run layout* starts again from new positions.
- **Group by.** Teammate group (Louvain community detection on games played together, ordered by era and captioned
  with the middle 80% of their seasons; groups of one or two join "Few shared games"), role, first season in the
  window, country (the seven most common, then Other), or, in All teams, team (each player's franchise with most
  games in the window; former franchises such as Rising Pune Supergiant have their own colour). With a player
  selected, Team means the team each teammate played in *with that player*, so Dhoni's teammates split into CSK, RPS
  and "More than one team" (grey). Grouping sets both colour and layout.
- **Size by: network position.** Computed on the players and links drawn, so they change with the player count, the
  seasons and the threshold: teammates linked (degree); games with linked teammates (weighted degree); bridging
  between groups (betweenness, unweighted, normalised); linked to well-linked players (eigenvector centrality).
- **Selected player.** Selecting a player (click, search or a `p=` link) draws only that player, in black (white in
  dark mode), and the teammates they share at least the threshold of games with, plus the links among those teammates.
  In the radial layout the player sits in the middle. *Whole team* keeps the full graph with the player highlighted.
- **Link colour (All teams).** *Team played in together* colours each link by the franchise where the pair played
  together; a pair who played together at more than one franchise gets one line per franchise, each as thick as
  their games there; *Number of teams together* colours by how many franchises the
  pair shared (1, 2, 3 or more); *Plain* turns it off. The side panel says how many teams the player played for,
  with matches at each, and, for the selected player, how many teammates came from each shared team.
- **Display.** Curved or straight links; shaded or flat nodes; hide players with no link; zoom, fit and full screen.

## Definitions

- Stats count only games played for that franchise; in All teams they are summed across franchises. Season = calendar year of the match.
- Edge weight = games both players were in the match squad. From 2023 Cricsheet lists 12 per side, so the impact player counts.
- Runs conceded include wides and no-balls, not byes or leg byes. Bowler wickets exclude run outs and retirements.
- Player table: filter by name, team played for, country and role (batter, bowler, all-rounder, keeper = any
  stumping); Teams counts the franchises a player played for in the selected seasons (hover for matches at each).
- Network and table: rate stats need 60 balls faced or 120 balls bowled across the selected seasons.
- Age chart: one dot per player, season and team. Batting stats (runs and sixes included) need 50 balls faced in that
  season and bowling stats (wickets included) 72 balls bowled, so the medians compare batters with batters.
  The line is the median for each whole year of age with at least 15 player-seasons; the band is the middle half.
- Role is inferred per window: bowler = at least 1.5 overs a game; batter = 8+ balls a game or 15+ runs an innings.
- Impact score = runs + 20 per wicket.

## Roles and squad completeness

Roles are tagged per player, season and franchise from what the player did that season. Thresholds live in
`RULES` at the top of `scripts/build_roles.py`.

| Role | Needs (that season) | Quality components (z against league holders of the role) |
|---|---|---|
| Opener | 3+ innings at 1-2 and half their innings there, 30+ powerplay balls | runs per innings as opener, powerplay strike rate |
| Top order | 60+ balls; 3+ innings at 3-4 and 40% of innings there | runs per innings, strike rate |
| Middle order | 60+ balls; 3+ innings at 4-6 and 40% there | runs per innings, strike rate |
| (floater) | 60+ balls, 4+ innings, no band reached: top order if average position ≤ 4.5, else middle order (≤ 7) | as above |
| Finisher | 40+ balls; 3+ innings at 5-7 and 40% there; 20+ death balls making 40% of balls faced | death strike rate, runs per innings |
| Powerplay / Middle-overs / Death bowler | 36+ balls in the phase and one ball a match per over in it (6, 9, 5) | phase economy, phase wickets per over |
| Spinner | Wikipedia style is spin, 48+ balls, 12 a match | economy, wickets per over |
| Wicketkeeper | Wikipedia role says keeper, or a stumping that season | the keeper's best batting score |
| Sixth bowler | holds a batting role and bowls 36+ balls, 6 a match | mean of batting score and economy z |

Phases: powerplay overs 1-6, middle 7-15, death 16-20. Each z is shrunk by n/(n+60) balls. Bowling style comes from
Wikipedia infoboxes (`data/bowl_type_overrides.csv` fills a few blanks); 94 players have no known style, few of whom bowl.

Each XI is matched to 14 slots. Batting (Opener ×2, Top order, Middle order, Finisher) is an optimal one-to-one
assignment. Bowling has two seats per phase (powerplay, middle, death), one seat per bowler per phase, so a bowler who
covers the powerplay and the death (Bumrah, Malinga) fills both. Wicketkeeper, Spinner and Sixth bowler overlap the
rest. A slot is filled at z ≥ −0.75, weak below that, blank if nobody in the XI holds the role (scored −1.5).
Coverage = filled/14, quality = mean slot z. Star power = mean of the team's three best player-season role scores.

`scripts/sensitivity_roles.py` varies each threshold. Across all variants, quality tracks win % at r 0.55-0.62 and the
best three players add little once quality is in. These use the same season's performances, so they describe the
team that played; a predictive version (for judging auctions) should score players on their earlier seasons.

## Auctions and other moves

`parse_auctions.py` reads each year's sold-player tables (merged cells expanded, columns found by name) and links
players by Wikipedia page to ESPNcricinfo ID to Cricsheet name, with a name match as fallback. It finds 1,556 sales,
matching published yearly totals (for example 204 in 2022, 182 in 2025). Unmatched buys are mostly players who never
played an IPL match.

- Prices from 2009 to 2013 were in US dollars and are converted at approximate yearly rupee rates (`USD_INR`).
  `price_pct` is the price's percentile within that auction, which needs no exchange rate.
- A **gap** is a slot the team was short in (weak or blank) in at least 25% of last season's matches.
- A buy's roles come from his most recent earlier IPL season with any franchise, so nothing he did after the auction
  leaks in. A buy **targets** a gap when one of those roles is a gap slot.
- Outcomes: matches played for the buyer, share of the team's matches in which he held each slot, and how short the
  team was in each gap slot afterwards (`filled_by_buys` is divided by seats for two-seat slots).
- Mega auctions (2011, 2014, 2018, 2022, 2025) are flagged: squads were mostly rebuilt, so last season's gaps say less.
- The chance baseline in `analyse_auctions.py` scores each team's buys against a random other team's gaps in the same
  auction.

`parse_moves.py` reads the retention, trade (transfer, trading window), replacement and signing tables on the same
pages: 1,183 rows. Retention lists appear per team, so the team comes from the caption or the header just before
each table; 2009-2013 trades are written as "To <team> <player>" cells. Totals match published figures where known
(18 retained in 2018, 46 in 2025, 173 in 2026). Salaries are parsed when the table gives one; a bracketed dollar
conversion after a rupee figure is ignored.

`build_auctions.py` gives each player who joined or stayed with a team for a season one way they came (first match
wins): auction, trade, replacement, signing, retained (published list), **kept on** (no list entry, but played for the
team the season before: a contract carried over, which is how most squads continued between mega auctions before
2018), or **no record** (played, but none of the above). Each gap slot's next season is then split by how the holders
came, plus the share still short.

## Licences

Cricsheet data is released under the Open Data Commons Attribution License. Wikipedia text is CC BY-SA; Wikidata is
CC0. Derived tables here keep those terms.

## Licence

Code: MIT, see [LICENSE](LICENSE). Data keeps its source licence: Cricsheet data is under the
[Open Data Commons Attribution License](https://opendatacommons.org/licenses/by/1-0/), Wikidata is CC0, and text and tables
from Wikipedia (including the cached pages in `data/raw/wiki_auction/`) are CC BY-SA 4.0. D3 is ISC.
