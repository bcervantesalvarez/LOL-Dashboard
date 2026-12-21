# LOL Dashboard

A dashboard for a group of friends who play League of Legends together. A Python script pulls everyone's recent games and current rank from the Riot Games API, and `dashboard.html` turns them into a scoreboard, awards, charts over time, a head-to-head table, duo and party-size win rates, and a recent games list.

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

## Refreshing

Run `python fetch_data.py` again whenever you want new games. Downloaded games are kept in `data/cache`, so only new ones are fetched and your history keeps growing past what one request returns. `matches_per_player` in `config.json` (default 40) is how far back each run looks for each player.

The first run is the slow one. A development key allows 100 requests every two minutes, so 200 new games takes about five minutes. The script waits on its own and says so.

Riot reports only a player's current rank, not past ranks. Each run saves the rank it sees, and the "Ranked climb" chart is drawn from those saved points. Refresh every day or two if you want that line to mean something.

## Sharing with the group

Every run also writes `share/LOL Dashboard.html`, a single file with the data built in. Send that file to the group and it opens in any browser. It contains display names, ranks and game stats only; the API key never leaves `.env`.

Riot's rules for development and personal keys cover private use by you and a small group. Do not put the key in a public place or host this as a public site with it.

## What is counted

- Remakes and games under five minutes are left out.
- Win rate, KDA and the rest cover only the games in the current filter (queue, period, games together).
- "Games together" means two or more listed players on the same team.
- Share of team damage and deaths are measured against the player's whole team, including teammates who are not in the group.
- Pings count every ping type Riot records for the player.

## Files

| File | Purpose |
|---|---|
| `fetch_data.py` | Run this. Downloads, caches, and rebuilds the dashboard data. |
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
