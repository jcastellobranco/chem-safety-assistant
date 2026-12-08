"""Fetch GHS classifications from PubChem (PUG REST + PUG-View), politely.

PubChem asks clients to stay under 5 requests per second; we wait between calls.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from urllib.parse import quote

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # imported lazily so the core runs in a browser without httpx
    import httpx

from .records import HazardRecord, RecordError, parse_pug_view

BASE = "https://pubchem.ncbi.nlm.nih.gov/rest"


class PubChemClient:
    def __init__(self, transport: httpx.BaseTransport | None = None, delay_s: float = 0.3, timeout_s: float = 20):
        import httpx

        self.client = httpx.Client(timeout=timeout_s, transport=transport,
                                   headers={"User-Agent": "chem-safety-assistant (educational)"})
        self.delay_s = delay_s

    def _get(self, url: str) -> dict:
        response = self.client.get(url)
        time.sleep(self.delay_s)
        if response.status_code == 404:
            raise RecordError(f"Not found: {url}")
        response.raise_for_status()
        return response.json()

    def cid_for(self, name: str) -> int:
        data = self._get(f"{BASE}/pug/compound/name/{quote(name)}/cids/JSON")
        cids = data.get("IdentifierList", {}).get("CID", [])
        if not cids:
            raise RecordError(f"No CID for {name!r}")
        return int(cids[0])

    def synonyms(self, cid: int, limit: int = 8) -> tuple[str, ...]:
        import httpx

        try:
            data = self._get(f"{BASE}/pug/compound/cid/{cid}/synonyms/JSON")
            names = data["InformationList"]["Information"][0].get("Synonym", [])
        except (RecordError, KeyError, IndexError, httpx.HTTPError):
            return ()
        return tuple(n for n in names[:limit] if len(n) <= 60)

    def fetch(self, name: str) -> HazardRecord:
        cid = self.cid_for(name)
        payload = self._get(f"{BASE}/pug_view/data/compound/{cid}/JSON?heading=GHS+Classification")
        retrieved = datetime.now(timezone.utc).isoformat(timespec="seconds")
        return parse_pug_view(payload, name.lower(), retrieved, self.synonyms(cid))
