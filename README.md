# LOL Dashboard

A dashboard for a group of friends who play League of Legends together. A Python script pulls everyone's games, rank, profile and champion mastery from the Riot Games API, and `dashboard.html` turns them into player cards, stat leaders, a game mode breakdown, a calendar with weekday and time-of-day breakdowns, charts over time, a head-to-head matchup, duo and party-size win rates, a recent games list, and a full profile page for each player.

## What you need

- Python 3.10 or newer. Nothing to install; the script uses only the standard library.
- A Riot API key (free).
- Each player's Riot ID, written as `Name#TAG`.

## Setup

1. **Get a key.** Sign in at <https://developer.riotgames.com> with your Riot account. The dashboard page shows a development key that starts with `RGAPI-`. It expires every 24 hours, so you make a new one on that page whenever you want to refresh. For a key that does not expire, use "Register Product" on the same site and ask for a Personal API Key; Riot reviews those, which can take a few days.
2. **Save the key.** In this folder, create a text file named `.env` with one line: `RIOT_API_KEY=` followed by your key. Keep this file to yourself; git ignores it.
3. **List the players.** Open `config.json` and replace the placeholder names with your group's Riot IDs. The order here is the order (and color) used on the dashboard. Set `platform` to your server: `na1`, `euw1`, `eun1`, `kr`, `br1`, `la1`, `la2`, `oc1`, `jp1`, `tr1`, `ru`, `me1`, `sg2`, `tw2`, `vn2`, `ph2` or `th2`.
4. **Pull the data.**

   ```
   python fetch_data.py
   ```

5. **Open `dashboard.html`** in a browser.

To see the layout before any of that, run `python fetch_data.py --demo`. It fills the dashboard with made-up players and games.

## Adding players

Type a Riot ID and the script checks it with Riot before touching the list:

```
python add_player.py "Name#TAG"
```

- Found: the player is added to the end of the list in `config.json`.
- Not found: it says so, the list stays as it was, and the command ends with an error.
- Several at once: `python add_player.py "One#TAG" "Two#TAG"`.
- No arguments: it shows the current list and asks for names to add.
- `python add_player.py --remove "Name#TAG"` takes a player off the list.

Then run `python fetch_data.py` to pull their games.

## Refreshing

Run `python fetch_data.py` again whenever you want new games. Downloaded games are kept in `data/cache`, so only new ones are fetched and your history keeps growing past what one request returns. `matches_per_player` in `config.json` (default 200, up to 1000) is how far back each run looks for each player. Riot keeps roughly two years of match history.

The first run is the slow one. A development key allows 100 requests every two minutes, so a new player with 200 games takes about five minutes. A daily refresh after that only downloads the day's games. The script waits on its own and says so.

Riot reports only a player's current rank, not past ranks. Each run saves the rank it sees, and the "Ranked climb" chart is drawn from those saved points. Refresh every day or two if you want that line to mean something.

## Sharing with the group

Every run also writes `share/LOL Dashboard.html`, a single file with the data built in. Send that file to the group and it opens in any browser. It contains display names, ranks and game stats only; the API key never leaves `.env`.

Riot's rules for development and personal keys cover private use by you and a small group. Do not put the key in a public place or host this as a public site with it.

## Running it on GitHub

`.github/workflows/refresh.yml` runs the fetch on GitHub once a day (13:17 UTC) and publishes the page at the repository's GitHub Pages address, so nobody has to run anything by hand. It also runs when `dashboard.html` or a script changes, and from the Actions tab with Run workflow.

It needs three things in the repository settings:

- A secret named `RIOT_API_KEY` holding the key. From this folder, `gh secret set -f .env` copies it from `.env` without showing it.
- A variable named `LOL_CONFIG` holding the contents of `config.json`. Set it again after adding or removing a player: `Get-Content config.json -Raw | gh variable set LOL_CONFIG` in PowerShell.
- Pages set to deploy from GitHub Actions (Settings, Pages, Source).

A development key stops working after 24 hours, so the scheduled run fails until the secret is replaced. A failed run leaves the last published page in place and GitHub emails the repository owner. Downloaded games and the rank history are kept between runs in the Actions cache; GitHub drops a cache that goes unused for 7 days, after which the next run downloads the games again and the rank chart starts over.

The published page is public: anyone with the address can see every listed player's games.

## What is counted

- Every game mode Riot returns is included and named (ranked, normals, ARAM, Arena, Clash, URF, rotating modes). Use the Mode filter or the Game modes table to compare like with like; CS and vision mean little in ARAM and Arena.
- Champion mastery is lifetime mastery on the account, so the filters do not change it.
- Dates, weekdays and times of day use the time zone of the computer showing the page.
- Remakes and games under five minutes are left out.
- Win rate, KDA and the rest cover only the games in the current filter (queue, period, games together).
- "Games together" means two or more listed players on the same team.
- Share of team damage and deaths are measured against the player's whole team, including teammates who are not in the group.
- Pings count every ping type Riot records for the player.

## Files

| File | Purpose |
|---|---|
| `fetch_data.py` | Run this. Downloads, caches, and rebuilds the dashboard data. |
| `add_player.py` | Adds or removes players after checking the Riot ID with Riot. |
| `riot_client.py` | Riot API calls, rate limiting, error messages. |
| `stats.py` | Turns raw match data into the rows the page reads. |
| `demo_data.py` | Made-up data for `--demo`. |
| `dashboard.html` | The dashboard. All colors are in one block at the top. |
| `config.json` | Players, server, how many games to look back. |
| `tests/` | `python -m unittest discover -s tests` |

## If something goes wrong

- **"Riot rejected the API key"**: the development key expired. Make a new one and update `.env`.
- **"Riot has no account named ..."**: check the spelling and the tag after the `#`. The tag is not always the server name.
- **Champion pictures missing**: they load from Riot's image server, so they need an internet connection.

This project is not endorsed by Riot Games and does not reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties.
