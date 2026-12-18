"""DataUpdateCoordinator partagé des prix spot JEPX (エリアプライス).

Un seul coordinateur pour toutes les entrées japonaises : le fichier annuel
(~1,6 Mo) contient les 9 zones, il n'est donc téléchargé qu'une fois. Il est
créé à la première entrée japonaise et libéré avec la dernière.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import logging
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    DOMAIN,
    JEPX_DATA_KEY,
    JEPX_REFERER,
    JEPX_SCAN_INTERVAL,
    JEPX_URL,
    JP_REQUEST_TIMEOUT,
    JP_USER_AGENT,
)
from .jepx_parser import (
    JST,
    SpotData,
    decode_jepx,
    files_needed,
    merge_spot,
    needs_download,
    parse_jepx_spot,
)

_LOGGER = logging.getLogger(__name__)


class JepxDataUpdateCoordinator(DataUpdateCoordinator[SpotData]):
    """Télécharge les prix spot d'aujourd'hui et de demain (JST)."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialise le coordinateur."""
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_jepx",
            update_interval=timedelta(minutes=JEPX_SCAN_INTERVAL),
        )
        # Évite deux téléchargements simultanés au démarrage (une entrée par zone).
        self._lock = asyncio.Lock()

    async def _fetch(self, year: int) -> bytes:
        session = async_get_clientsession(self.hass)
        async with session.get(
            JEPX_URL.format(year=year),
            headers={"User-Agent": JP_USER_AGENT, "Referer": JEPX_REFERER},
            timeout=aiohttp.ClientTimeout(total=JP_REQUEST_TIMEOUT),
        ) as response:
            response.raise_for_status()
            return await response.read()

    async def _async_update_data(self) -> SpotData:
        """Retourne le cache s'il suffit, sinon télécharge puis analyse."""
        async with self._lock:
            now = datetime.now(JST)
            if not needs_download(self.data, now):
                return self.data

            today = now.date()
            tomorrow = today + timedelta(days=1)
            years = files_needed(today, tomorrow)
            parts: list[SpotData] = []
            for index, year in enumerate(years):
                try:
                    raw = await self._fetch(year)
                except (aiohttp.ClientError, TimeoutError) as err:
                    if index == 0:
                        raise UpdateFailed(
                            f"Erreur de récupération JEPX spot_summary_{year}: {err}"
                        ) from err
                    # Passage d'année fiscale : le 2e fichier peut manquer, on garde le 1er.
                    _LOGGER.debug("JEPX spot_summary_%s indisponible: %s", year, err)
                    continue
                parts.append(
                    await self.hass.async_add_executor_job(
                        _parse, raw, {today, tomorrow}
                    )
                )

            data = merge_spot(*parts)
            if not data.get("system"):
                raise UpdateFailed("CSV JEPX sans prix pour aujourd'hui ni demain")
            return data


def _parse(raw: bytes, days: set) -> SpotData:
    return parse_jepx_spot(decode_jepx(raw), days)


def get_jepx(hass: HomeAssistant) -> JepxDataUpdateCoordinator | None:
    """Coordinateur JEPX partagé, s'il existe."""
    entry: dict[str, Any] | None = hass.data.get(DOMAIN, {}).get(JEPX_DATA_KEY)
    return entry["coordinator"] if entry else None


async def async_acquire_jepx(
    hass: HomeAssistant, config_entry: ConfigEntry
) -> JepxDataUpdateCoordinator:
    """Rattache `config_entry` au coordinateur partagé (créé et rafraîchi au besoin)."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    shared = domain_data.get(JEPX_DATA_KEY)
    if shared is None:
        shared = domain_data[JEPX_DATA_KEY] = {
            "coordinator": JepxDataUpdateCoordinator(hass),
            "entries": set(),
        }
    shared["entries"].add(config_entry.entry_id)
    coordinator: JepxDataUpdateCoordinator = shared["coordinator"]
    if coordinator.data is None:
        # Un échec JEPX ne doit pas empêcher l'entrée de démarrer (capteur
        # spot « indisponible » seulement) : async_refresh ne lève pas.
        await coordinator.async_refresh()
    return coordinator


async def async_release_jepx(hass: HomeAssistant, config_entry: ConfigEntry) -> None:
    """Détache `config_entry` ; libère le coordinateur quand il n'y a plus d'entrée."""
    domain_data = hass.data.get(DOMAIN, {})
    shared = domain_data.get(JEPX_DATA_KEY)
    if shared is None:
        return
    shared["entries"].discard(config_entry.entry_id)
    if not shared["entries"]:
        domain_data.pop(JEPX_DATA_KEY, None)
        await shared["coordinator"].async_shutdown()
