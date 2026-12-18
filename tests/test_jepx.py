"""Tests du parseur JEPX (prix spot), des calculs de créneaux et de la table tarifaire."""

from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

import const
from jepx_parser import (
    JEPX_AREAS,
    JST,
    SYSTEM,
    decode_jepx,
    files_needed,
    fiscal_year,
    floor_slot,
    is_complete,
    merge_spot,
    needs_download,
    next_slot,
    parse_jepx_spot,
    slot_start,
    spot_view,
    summarize_day,
)

FIXTURE = Path(__file__).parent / "fixtures" / "jepx_spot.csv"
D17, D18, D19 = date(2026, 12, 17), date(2026, 12, 18), date(2026, 12, 19)


@pytest.fixture(scope="module")
def spot():
    return parse_jepx_spot(decode_jepx(FIXTURE.read_bytes()))


def at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=JST)


def test_decode_utf8_and_cp932():
    text = "受渡日,時刻コード\r\n"
    assert decode_jepx(text.encode("utf-8")) == text
    assert decode_jepx(text.encode("utf-8-sig")) == text
    assert decode_jepx(text.encode("cp932")) == text


def test_columns_by_name(spot):
    # 9 zones + prix système, pas d'Okinawa
    assert set(spot) == {SYSTEM, *JEPX_AREAS}
    assert "okinawa" not in spot
    # ligne 2026/12/19 code 46 de la fixture
    slot = at(D19, 22, 30)
    assert spot[SYSTEM][slot] == 20.71
    assert spot["hokkaido"][slot] == 16.50
    assert spot["tokyo"][slot] == 22.70
    assert spot["hokuriku"][slot] == 10.03


def test_time_code_to_jst_slot(spot):
    assert slot_start(D17, 1) == at(D17, 0, 0)
    assert slot_start(D17, 2) == at(D17, 0, 30)
    assert slot_start(D17, 48) == at(D17, 23, 30)
    assert len(spot["tokyo"]) == 3 * 48
    assert spot["tokyo"][at(D17, 0, 0)] == 26.19  # code 1
    assert spot["tokyo"][at(D17, 23, 30)] == 23.85  # code 48
    assert all(s.tzinfo == JST for s in spot["tokyo"])


def test_days_filter():
    text = decode_jepx(FIXTURE.read_bytes())
    only = parse_jepx_spot(text, {D18})
    assert len(only[SYSTEM]) == 48
    assert {s.date() for s in only[SYSTEM]} == {D18}


def test_header_only_and_garbage():
    assert parse_jepx_spot("") == {}
    assert parse_jepx_spot("a,b\r\n1,2\r\n") == {}
    header = "受渡日,時刻コード,システムプライス(円/kWh),エリアプライス東京(円/kWh)\r\n"
    data = parse_jepx_spot(header + "2026/12/18,1,10.0,\r\n2026/12/18,x,1,1\r\n2026/12/18,49,1,1\r\n")
    assert data[SYSTEM] == {at(D18, 0): 10.0}
    assert data["tokyo"] == {}  # cellule vide ignorée
    assert "hokkaido" not in data  # colonne absente


def test_column_order_does_not_matter():
    text = (
        "エリアプライス東京(円/kWh),時刻コード,受渡日,システムプライス(円/kWh)\r\n"
        "12.5,3,2026/12/18,9.0\r\n"
    )
    data = parse_jepx_spot(text)
    assert data["tokyo"] == {at(D18, 1, 0): 12.5}
    assert data[SYSTEM] == {at(D18, 1, 0): 9.0}


def test_floor_and_next_slot():
    assert floor_slot(at(D18, 14, 29)) == at(D18, 14, 0)
    assert floor_slot(at(D18, 14, 30)) == at(D18, 14, 30)
    assert next_slot(at(D18, 14, 30)) == at(D18, 15, 0)
    assert next_slot(at(D18, 23, 45)) == at(D19, 0, 0)
    # un instant UTC est ramené en JST (UTC 15:10 la veille = 00:10 JST)
    utc = datetime(2026, 12, 17, 15, 10, tzinfo=JST.__class__(timedelta(0)))
    assert floor_slot(utc) == at(D18, 0, 0)


def test_current_slot_view(spot):
    view = spot_view(spot, "tokyo", at(D19, 22, 45))
    assert view["price"] == 22.70
    assert view["system_price"] == 20.71
    assert view["slot_start"] == at(D19, 22, 30)
    assert view["slot_end"] == at(D19, 23, 0)
    # le créneau change sans nouvelle donnée
    assert spot_view(spot, "tokyo", at(D19, 23, 0))["slot_start"] == at(D19, 23, 0)


def test_min_max_average(spot):
    summary = summarize_day(spot["tokyo"], D18)
    values = [p for s, p in spot["tokyo"].items() if s.date() == D18]
    assert len(values) == 48
    assert summary["min"] == min(values)
    assert summary["max"] == max(values)
    assert summary["average"] == round(sum(values) / 48, 2)
    assert len(summary["slots"]) == 48
    assert summary["slots"][0] == {"start": at(D18, 0).isoformat(), "price": values_first(spot, D18)}


def values_first(spot, day):
    return spot["tokyo"][at(day, 0)]


def test_tomorrow_missing(spot):
    # 2026/12/20 absent de la fixture : « demain » est vide quand on est le 19
    view = spot_view(spot, "tokyo", at(D19, 12))
    assert view["today"]["min"] is not None
    assert view["tomorrow"] == {"min": None, "max": None, "average": None, "slots": []}
    # le 18 : demain (19) est publié
    assert spot_view(spot, "tokyo", at(D18, 12))["tomorrow"]["min"] is not None


def test_no_price_when_slot_missing(spot):
    view = spot_view(spot, "tokyo", at(date(2027, 1, 1), 0))
    assert view["price"] is None and view["system_price"] is None


def test_okinawa_has_no_spot_and_view_is_empty(spot):
    assert "okinawa" not in JEPX_AREAS
    assert spot_view(spot, "okinawa", at(D18, 12))["price"] is None


def test_jepx_areas_match_jp_areas():
    for key, name_ja in JEPX_AREAS.items():
        assert const.JP_AREAS[key]["name_ja"] == name_ja
    assert set(const.JP_AREAS) - set(JEPX_AREAS) == {"okinawa"}


# --- cache / téléchargement ---

def test_needs_download(spot):
    assert needs_download(None, at(D18, 12))
    assert needs_download({}, at(D18, 12))
    # le 18 à 12 h, la fixture a le 18 et le 19 : pas de retéléchargement
    assert not needs_download(spot, at(D18, 12))
    # le 19 à 12 h il manque le 20 : on retélécharge
    assert needs_download(spot, at(D19, 12))
    # le 19 avant 10 h, demain n'est pas encore publié : le cache suffit
    assert not needs_download(spot, at(D19, 9, 59))
    # jour absent du cache
    assert needs_download(spot, at(date(2026, 12, 25), 0))


def test_is_complete_requires_48_slots():
    data = {SYSTEM: {at(D18, 0): 1.0}}
    assert not is_complete(data, [D18])
    assert is_complete({SYSTEM: {slot_start(D18, c): 1.0 for c in range(1, 49)}}, [D18])


# --- passage d'année (fichier = année fiscale avril -> mars) ---

def test_fiscal_year():
    assert fiscal_year(date(2026, 4, 1)) == 2026
    assert fiscal_year(date(2026, 12, 31)) == 2026
    assert fiscal_year(date(2027, 1, 1)) == 2026
    assert fiscal_year(date(2027, 3, 31)) == 2026


def test_files_needed():
    # passage d'année civile : même fichier (année fiscale)
    assert files_needed(date(2026, 12, 31), date(2027, 1, 1)) == [2026]
    assert files_needed(date(2026, 12, 18), D19) == [2026]
    # passage d'année fiscale : deux fichiers
    assert files_needed(date(2027, 3, 31), date(2027, 4, 1)) == [2026, 2027]


def test_merge_two_files_year_change():
    first = parse_jepx_spot(
        "受渡日,時刻コード,システムプライス(円/kWh),エリアプライス東京(円/kWh)\r\n"
        "2027/03/31,48,10.0,11.0\r\n"
    )
    second = parse_jepx_spot(
        "受渡日,時刻コード,システムプライス(円/kWh),エリアプライス東京(円/kWh)\r\n"
        "2027/04/01,1,12.0,13.0\r\n"
    )
    merged = merge_spot(first, second)
    assert merged["tokyo"] == {at(date(2027, 3, 31), 23, 30): 11.0, at(date(2027, 4, 1), 0): 13.0}
    # second fichier en 404 : on garde les données d'aujourd'hui
    only_first = merge_spot(first)
    view = spot_view(only_first, "tokyo", at(date(2027, 3, 31), 23, 45))
    assert view["price"] == 11.0
    assert view["tomorrow"]["min"] is None


# --- table des tarifs réglementés ---

def test_regulated_tariffs_table():
    tariffs = const.JP_REGULATED_TARIFFS
    assert set(tariffs) == set(const.JP_AREAS)
    assert len(tariffs) == 10
    for area, tariff in tariffs.items():
        tiers = tariff["tiers"]
        assert len(tiers) == 3, area
        limits = [limit for limit, _ in tiers]
        prices = [price for _, price in tiers]
        assert limits[-1] is None, area
        assert limits[:-1] == sorted(limits[:-1]) and len(set(limits[:-1])) == len(limits) - 1, area
        assert prices == sorted(prices) and len(set(prices)) == len(prices), area
        if area != "okinawa":  # 沖縄電力 est à la fois vendeur et gestionnaire de réseau
            assert tariff["retailer"] != const.JP_AREAS[area]["utility"], area
        assert tariff["plan"] and tariff["source"].startswith("https://"), area
        assert (tariff["minimum_charge"] is None) == (tariff["minimum_kwh"] is None), area
        has_minimum = tariff["plan"].endswith("A") or area == "okinawa"
        assert (tariff["minimum_charge"] is not None) == has_minimum, area
    assert tariffs["okinawa"]["effective"] is None
    assert tariffs["tokyo"]["tiers"][0] == (120, 29.85)
