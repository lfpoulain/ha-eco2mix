"""Parseur et calculs des prix spot JEPX (エリアプライス), sans Home Assistant.

Le CSV annuel ``spot_summary_{année}.csv`` contient une ligne par créneau de
30 minutes. Le « 時刻コード » n (1..48) désigne le créneau
[(n-1)×30 min, n×30 min) en heure japonaise (JST). Les colonnes sont repérées
par leur nom (jamais par leur position).

Attention : le fichier ``spot_summary_{année}`` couvre l'année FISCALE japonaise
(1er avril -> 31 mars) : le fichier 2026 commence au 2026/04/01.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import unicodedata
from typing import Any

JST = timezone(timedelta(hours=9))
SLOT = timedelta(minutes=30)
SLOTS_PER_DAY = 48
# Heure JST à partir de laquelle les prix du lendemain sont attendus.
TOMORROW_PUBLISH_HOUR = 10

# Zone -> nom japonais de la colonne « エリアプライス<nom> ». Okinawa n'a pas de
# prix JEPX. Les clés sont celles de JP_AREAS (const.py), vérifiées par un test.
JEPX_AREAS: dict[str, str] = {
    "hokkaido": "北海道",
    "tohoku": "東北",
    "tokyo": "東京",
    "chubu": "中部",
    "hokuriku": "北陸",
    "kansai": "関西",
    "chugoku": "中国",
    "shikoku": "四国",
    "kyushu": "九州",
}

SYSTEM = "system"
_AREA_PREFIX = "エリアプライス"
_SYSTEM_PREFIX = "システムプライス"

Prices = dict[datetime, float]
SpotData = dict[str, Prices]


def _norm(text: str) -> str:
    """Normalise (pleine largeur -> ASCII) et supprime les espaces."""
    return unicodedata.normalize("NFKC", text).strip()


def decode_jepx(raw: bytes) -> str:
    """Décode le CSV JEPX : UTF-8 (constaté), sinon CP932/Shift_JIS."""
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp932", errors="replace")


def slot_start(day: date, code: int) -> datetime:
    """Début (JST) du créneau de 時刻コード `code` (1..48) du jour `day`."""
    return datetime(day.year, day.month, day.day, tzinfo=JST) + SLOT * (code - 1)


def parse_jepx_spot(text: str, days: set[date] | None = None) -> SpotData:
    """Analyse un CSV spot_summary déjà décodé.

    Retourne ``{zone: {début de créneau JST: prix en JPY/kWh}}`` avec la clé
    ``"system"`` (システムプライス) et les zones de ``JEPX_AREAS`` présentes.
    `days` limite aux jours donnés (le fichier annuel fait ~12 000 lignes).
    """
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    header: list[str] = []
    start = 0
    for start, line in enumerate(lines):
        if line.strip():
            header = [_norm(c) for c in line.split(",")]
            break
    if not header:
        return {}

    def col(prefix: str) -> int | None:
        for index, name in enumerate(header):
            if name.startswith(prefix):
                return index
        return None

    i_date, i_code = col("受渡日"), col("時刻コード")
    if i_date is None or i_code is None:
        return {}
    columns: dict[str, int] = {}
    if (i_system := col(_SYSTEM_PREFIX)) is not None:
        columns[SYSTEM] = i_system
    for area, name_ja in JEPX_AREAS.items():
        if (index := col(_AREA_PREFIX + name_ja)) is not None:
            columns[area] = index

    out: SpotData = {key: {} for key in columns}
    for line in lines[start + 1 :]:
        cells = [_norm(c) for c in line.split(",")]
        try:
            year, month, day_ = (int(p) for p in cells[i_date].split("/"))
            day = date(year, month, day_)
            code = int(cells[i_code])
        except (ValueError, IndexError):
            continue
        if not 1 <= code <= SLOTS_PER_DAY or (days is not None and day not in days):
            continue
        begin = slot_start(day, code)
        for key, index in columns.items():
            try:
                out[key][begin] = float(cells[index])
            except (ValueError, IndexError):
                continue  # cellule vide ou non numérique
    return out


def merge_spot(*parts: SpotData) -> SpotData:
    """Fusionne plusieurs résultats de `parse_jepx_spot` (ex. deux fichiers)."""
    merged: SpotData = {}
    for part in parts:
        for key, prices in part.items():
            merged.setdefault(key, {}).update(prices)
    return merged


def fiscal_year(day: date) -> int:
    """Année du fichier ``spot_summary_{année}`` qui contient `day` (avril -> mars)."""
    return day.year if day.month >= 4 else day.year - 1


def files_needed(today: date, tomorrow: date) -> list[int]:
    """Années de fichiers à télécharger : celle d'aujourd'hui, puis celle de demain si différente."""
    years = [fiscal_year(today)]
    if fiscal_year(tomorrow) != years[0]:
        years.append(fiscal_year(tomorrow))
    return years


def floor_slot(moment: datetime) -> datetime:
    """Début (JST) du créneau de 30 minutes qui contient `moment`."""
    local = moment.astimezone(JST)
    return local.replace(minute=local.minute // 30 * 30, second=0, microsecond=0)


def next_slot(moment: datetime) -> datetime:
    """Prochaine frontière de créneau (JST) strictement après `moment`."""
    return floor_slot(moment) + SLOT


def is_complete(data: SpotData, days: list[date]) -> bool:
    """Vrai si les 48 créneaux de chaque jour de `days` sont présents (prix système)."""
    prices = data.get(SYSTEM, {})
    return all(
        all(slot_start(day, code) in prices for code in range(1, SLOTS_PER_DAY + 1))
        for day in days
    )


def needs_download(cache: SpotData | None, now: datetime) -> bool:
    """Faut-il télécharger ? Non si le cache a déjà aujourd'hui et demain (JST).

    Avant 10 h JST, demain n'est pas publié : aujourd'hui complet suffit.
    """
    if not cache:
        return True
    local = now.astimezone(JST)
    today = local.date()
    days = [today]
    if local.hour >= TOMORROW_PUBLISH_HOUR:
        days.append(today + timedelta(days=1))
    return not is_complete(cache, days)


def summarize_day(prices: Prices, day: date) -> dict[str, Any]:
    """Min, max, moyenne et créneaux d'un jour ; ``None`` si le jour est absent."""
    slots = sorted(
        (start, price)
        for start, price in prices.items()
        if start.astimezone(JST).date() == day
    )
    values = [price for _, price in slots]
    return {
        "min": min(values) if values else None,
        "max": max(values) if values else None,
        "average": round(sum(values) / len(values), 2) if values else None,
        "slots": [{"start": s.isoformat(), "price": p} for s, p in slots],
    }


def spot_view(data: SpotData, area: str, now: datetime) -> dict[str, Any]:
    """Valeurs d'un capteur spot à l'instant `now` : créneau courant, jour et lendemain."""
    prices = data.get(area, {})
    begin = floor_slot(now)
    today = begin.date()
    return {
        "price": prices.get(begin),
        "slot_start": begin,
        "slot_end": begin + SLOT,
        "system_price": data.get(SYSTEM, {}).get(begin),
        "today": summarize_day(prices, today),
        "tomorrow": summarize_day(prices, today + timedelta(days=1)),
    }
