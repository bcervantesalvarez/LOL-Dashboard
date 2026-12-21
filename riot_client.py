"""Small Riot Games API client. Standard library only.

Handles routing (platform vs. regional hosts), the rate limits of a
development key, and the error codes worth explaining to a person.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from typing import Any, Callable

# Match and account data live on regional hosts; rank data lives on the
# platform host. https://developer.riotgames.com/docs/lol#routing-values
MATCH_REGION = {
    "na1": "americas", "br1": "americas", "la1": "americas", "la2": "americas",
    "euw1": "europe", "eun1": "europe", "tr1": "europe", "ru": "europe", "me1": "europe",
    "kr": "asia", "jp1": "asia",
    "oc1": "sea", "sg2": "sea", "tw2": "sea", "vn2": "sea", "ph2": "sea", "th2": "sea",
}
# account-v1 only exists on these three hosts.
ACCOUNT_REGION = {"americas": "americas", "europe": "europe", "asia": "asia", "sea": "asia"}


class RiotError(Exception):
    """Any failure talking to the Riot API."""


class RiotAuthError(RiotError):
    """The key is missing, wrong, or expired."""


class RiotNotFound(RiotError):
    """The thing asked for does not exist (bad Riot ID, purged match)."""


class RateLimiter:
    """Sliding-window limiter. Defaults sit just under a development key's
    limits of 20 requests per second and 100 per two minutes."""

    def __init__(
        self,
        limits: tuple[tuple[int, float], ...] = ((18, 1.0), (95, 120.0)),
        on_wait: Callable[[float], None] | None = None,
    ) -> None:
        self.limits = limits
        self.windows = [deque() for _ in limits]
        self.on_wait = on_wait

    def wait(self) -> None:
        while True:
            now = time.monotonic()
            delay = 0.0
            for (cap, span), stamps in zip(self.limits, self.windows):
                while stamps and now - stamps[0] >= span:
                    stamps.popleft()
                if len(stamps) >= cap:
                    delay = max(delay, span - (now - stamps[0]))
            if delay <= 0:
                break
            if delay > 5 and self.on_wait:
                self.on_wait(delay)
            time.sleep(delay + 0.05)
        now = time.monotonic()
        for stamps in self.windows:
            stamps.append(now)


class RiotClient:
    def __init__(self, api_key: str, platform: str, on_wait: Callable[[float], None] | None = None) -> None:
        platform = platform.lower().strip()
        if platform not in MATCH_REGION:
            raise RiotError(
                f"Unknown platform '{platform}'. Use one of: {', '.join(sorted(MATCH_REGION))}"
            )
        self.api_key = api_key
        self.platform = platform
        self.region = MATCH_REGION[platform]
        self.account_region = ACCOUNT_REGION[self.region]
        self.limiter = RateLimiter(on_wait=on_wait)
        self.on_wait = on_wait

    # -- endpoints ---------------------------------------------------------

    def account_by_riot_id(self, game_name: str, tag_line: str) -> dict[str, Any]:
        path = "/riot/account/v1/accounts/by-riot-id/{}/{}".format(
            urllib.parse.quote(game_name, safe=""), urllib.parse.quote(tag_line, safe="")
        )
        return self._get(self.account_region, path)

    def match_ids(self, puuid: str, count: int, queue: int | None = None) -> list[str]:
        ids: list[str] = []
        start = 0
        while len(ids) < count:
            page = min(100, count - len(ids))
            params: dict[str, Any] = {"start": start, "count": page}
            if queue:
                params["queue"] = queue
            batch = self._get(self.region, f"/lol/match/v5/matches/by-puuid/{puuid}/ids", params)
            ids.extend(batch)
            if len(batch) < page:
                break
            start += page
        return ids

    def match(self, match_id: str) -> dict[str, Any]:
        return self._get(self.region, f"/lol/match/v5/matches/{match_id}")

    def summoner(self, puuid: str) -> dict[str, Any]:
        return self._get(self.platform, f"/lol/summoner/v4/summoners/by-puuid/{puuid}")

    def top_masteries(self, puuid: str, count: int = 10) -> list[dict[str, Any]]:
        return self._get(
            self.platform, f"/lol/champion-mastery/v4/champion-masteries/by-puuid/{puuid}/top", {"count": count}
        )

    def league_entries(self, puuid: str) -> list[dict[str, Any]]:
        return self._get(self.platform, f"/lol/league/v4/entries/by-puuid/{puuid}")

    # -- transport ---------------------------------------------------------

    def _get(self, host: str, path: str, params: dict[str, Any] | None = None) -> Any:
        url = f"https://{host}.api.riotgames.com{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        request = urllib.request.Request(
            url, headers={"X-Riot-Token": self.api_key, "User-Agent": "lol-dashboard/1.0"}
        )
        last_error = "no response"
        for attempt in range(6):
            self.limiter.wait()
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    return json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as err:
                code = err.code
                if code in (401, 403):
                    raise RiotAuthError(
                        "Riot rejected the API key (HTTP {}). Development keys expire after "
                        "24 hours: make a new one at https://developer.riotgames.com and put "
                        "it in the .env file.".format(code)
                    ) from None
                if code == 404:
                    raise RiotNotFound(path) from None
                if code == 429:
                    pause = float(err.headers.get("Retry-After", "10"))
                    if self.on_wait:
                        self.on_wait(pause)
                    time.sleep(pause + 0.5)
                    last_error = "rate limited"
                    continue
                if code >= 500:
                    time.sleep(2 ** attempt)
                    last_error = f"HTTP {code}"
                    continue
                raise RiotError(f"HTTP {code} for {path}") from None
            except (urllib.error.URLError, TimeoutError) as err:
                time.sleep(2 ** attempt)
                last_error = str(getattr(err, "reason", err))
        raise RiotError(f"Gave up on {path} after several tries ({last_error}).")
