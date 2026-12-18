"""Constants for the éCO2mix integration."""

from datetime import timedelta
from typing import Any

DOMAIN = "eco2mix"
DEFAULT_SCAN_INTERVAL = 5  # minutes
SCAN_INTERVAL = timedelta(minutes=DEFAULT_SCAN_INTERVAL)

POWER_MEGA_WATT = "MW"

# Sources definition for aggregates
RENEWABLE_SOURCES = ["wind", "solar", "hydraulic", "bioenergy"]
LOW_CARBON_SOURCES = [*RENEWABLE_SOURCES, "nuclear"]
ALL_PRODUCTION_SOURCES = [*LOW_CARBON_SOURCES, "gas", "coal", "fuel"]

STORAGE_VERSION = 1
STORAGE_KEY = "eco2mix_cache"

# --- Sources de données ---
CONF_SOURCE = "source"
CONF_AREA = "area"
SOURCE_FRANCE = "france"
SOURCE_JAPAN = "japan"
FRANCE_UNIQUE_ID = "france"

JP_USER_AGENT = "Mozilla/5.0 (compatible; HomeAssistant ha-eco2mix)"
JP_REQUEST_TIMEOUT = 20  # secondes

# Prix spot JEPX (エリアプライス) : un fichier par année fiscale (avril -> mars).
JEPX_URL = "https://www.jepx.jp/js/csv_read.php?dir=spot_summary&file=spot_summary_{year}.csv"
JEPX_REFERER = "https://www.jepx.jp/electricpower/market-data/spot/"
JEPX_SCAN_INTERVAL = 60  # minutes
JEPX_DATA_KEY = "jepx"  # clé de hass.data[DOMAIN]

# 10 zones japonaises (でんき予報). `url` : {date} = AAAAMMJJ en heure japonaise (JST)
# pour les compagnies qui publient un fichier par jour ; sinon URL fixe.
JP_AREAS: dict[str, dict[str, str]] = {
    "hokkaido": {
        "name_ja": "北海道",
        "name_en": "Hokkaido",
        "utility": "北海道電力ネットワーク",
        "url": "https://denkiyoho.hepco.co.jp/area/data/juyo_01_{date}.csv",
        "page": "https://denkiyoho.hepco.co.jp/",
    },
    "tohoku": {
        "name_ja": "東北",
        "name_en": "Tohoku",
        "utility": "東北電力ネットワーク",
        "url": "https://setsuden.nw.tohoku-epco.co.jp/common/demand/juyo_02_{date}.csv",
        "page": "https://setsuden.nw.tohoku-epco.co.jp/graph.html",
    },
    "tokyo": {
        "name_ja": "東京",
        "name_en": "Tokyo",
        "utility": "東京電力パワーグリッド",
        "url": "https://www.tepco.co.jp/forecast/html/images/juyo-d1-j.csv",
        "page": "https://www.tepco.co.jp/forecast/",
    },
    "chubu": {
        "name_ja": "中部",
        "name_en": "Chubu",
        "utility": "中部電力パワーグリッド",
        "url": "https://powergrid.chuden.co.jp/denki_yoho_content_data/juyo_cepco003.csv",
        "page": "https://powergrid.chuden.co.jp/denkiyoho/",
    },
    "hokuriku": {
        "name_ja": "北陸",
        "name_en": "Hokuriku",
        "utility": "北陸電力送配電",
        "url": "https://www.rikuden.co.jp/nw/denki-yoho/csv/juyo_05_{date}.csv",
        "page": "https://www.rikuden.co.jp/nw/denki-yoho/",
    },
    "kansai": {
        "name_ja": "関西",
        "name_en": "Kansai",
        "utility": "関西電力送配電",
        "url": "https://www.kansai-td.co.jp/yamasou/juyo_06_{date}.csv",
        "page": "https://www.kansai-td.co.jp/denkiyoho/",
    },
    "chugoku": {
        "name_ja": "中国",
        "name_en": "Chugoku",
        "utility": "中国電力ネットワーク",
        "url": "https://www.energia.co.jp/nw/jukyuu/sys/juyo_07_{date}.csv",
        "page": "https://www.energia.co.jp/nw/jukyuu/",
    },
    "shikoku": {
        "name_ja": "四国",
        "name_en": "Shikoku",
        "utility": "四国電力送配電",
        "url": "https://www.yonden.co.jp/nw/denkiyoho/juyo_08_{date}.csv",
        "page": "https://www.yonden.co.jp/nw/denkiyoho/",
    },
    "kyushu": {
        "name_ja": "九州",
        "name_en": "Kyushu",
        "utility": "九州電力送配電",
        "url": "https://www.kyuden.co.jp/td_power_usages/csv/juyo-hourly-{date}.csv",
        "page": "https://www.kyuden.co.jp/td_power_usages/pc.html",
    },
    "okinawa": {
        "name_ja": "沖縄",
        "name_en": "Okinawa",
        "utility": "沖縄電力",
        "url": "https://www.okiden.co.jp/denki2/juyo_10_{date}.csv",
        "page": "https://www.okiden.co.jp/denki2/",
    },
}


# Tarifs réglementés de détail (規制料金), par zone. Valeurs relevées le
# 2026-12-18 : à revoir à chaque révision tarifaire. Montants TTC en JPY, hors
# 燃料費調整額 et 再エネ賦課金. `tiers` = (seuil maximal en kWh/mois, ou None pour
# la dernière tranche ; prix en JPY/kWh). `minimum_charge`/`minimum_kwh` : plan
# « A » (montant minimum couvrant les premiers kWh), None pour le plan « B ».
# `retailer` est la société de vente, différente du gestionnaire de réseau
# JP_AREAS[...]["utility"]. `effective` : date d'application (ISO) ou None.
JP_REGULATED_TARIFFS: dict[str, dict[str, Any]] = {
    "hokkaido": {
        "retailer": "北海道電力",
        "plan": "従量電灯B",
        "minimum_charge": None,
        "minimum_kwh": None,
        "tiers": [(120, 35.77), (280, 42.06), (None, 45.78)],
        "effective": "2026-11-01",
        "source": "https://www.hepco.co.jp/home/price/ratemenu/meterratelight.html",
    },
    "tohoku": {
        "retailer": "東北電力",
        "plan": "従量電灯B",
        "minimum_charge": None,
        "minimum_kwh": None,
        "tiers": [(120, 31.01), (300, 37.76), (None, 41.71)],
        "effective": "2026-11-01",
        "source": "https://www.tohoku-epco.co.jp/dprivate/plan/home/lightb/",
    },
    "tokyo": {
        "retailer": "東京電力エナジーパートナー",
        "plan": "従量電灯B",
        "minimum_charge": None,
        "minimum_kwh": None,
        "tiers": [(120, 29.85), (300, 36.45), (None, 40.54)],
        "effective": "2026-11-01",
        "source": "https://www.tepco.co.jp/ep/private/plan/chargelist01.html",
    },
    "chubu": {
        "retailer": "中部電力ミライズ",
        "plan": "従量電灯B",
        "minimum_charge": None,
        "minimum_kwh": None,
        "tiers": [(120, 21.25), (300, 25.73), (None, 28.68)],
        "effective": "2026-11-01",
        "source": "https://miraiz.chuden.co.jp/home/electric/menu/basic/meterrate_hba/",
    },
    "hokuriku": {
        "retailer": "北陸電力",
        "plan": "従量電灯B",
        "minimum_charge": None,
        "minimum_kwh": None,
        "tiers": [(120, 30.86), (300, 34.75), (None, 36.46)],
        "effective": "2024-04-01",
        "source": "https://www.rikuden.co.jp/ryokin/minsei.html",
    },
    "kansai": {
        "retailer": "関西電力",
        "plan": "従量電灯A",
        "minimum_charge": 763.81,
        "minimum_kwh": 15,
        "tiers": [(120, 20.89), (300, 26.29), (None, 29.27)],
        "effective": "2026-11-01",
        "source": "https://www.kepco.co.jp/corporate/pr/2026/pdf/20260929_3j.pdf",
    },
    "chugoku": {
        "retailer": "中国電力",
        "plan": "従量電灯A",
        "minimum_charge": 983.37,
        "minimum_kwh": 15,
        "tiers": [(120, 33.32), (300, 40.00), (None, 42.12)],
        "effective": "2026-11-01",
        "source": "https://www.energia.co.jp/elec/h_menu/pricelist/pricelist1.html",
    },
    "shikoku": {
        "retailer": "四国電力",
        "plan": "従量電灯A",
        "minimum_charge": 953.13,
        "minimum_kwh": 11,
        "tiers": [(120, 31.42), (300, 38.04), (None, 41.55)],
        "effective": "2026-11-01",
        "source": "https://www.yonden.co.jp/customer/price/plan/juryo_a.html",
    },
    "kyushu": {
        "retailer": "九州電力",
        "plan": "従量電灯B",
        "minimum_charge": None,
        "minimum_kwh": None,
        "tiers": [(120, 18.33), (300, 23.93), (None, 26.93)],
        "effective": "2026-11-01",
        "source": "https://customer.kyuden.co.jp/ja/electricity/home-plan/jyuryo-b.html",
    },
    "okinawa": {
        "retailer": "沖縄電力",
        "plan": "従量電灯",
        "minimum_charge": 767.82,
        "minimum_kwh": 10,
        "tiers": [(120, 42.06), (300, 47.60), (None, 49.58)],
        "effective": None,
        "source": "https://www.okiden.co.jp/individual/price-menu/specific/",
    },
}
