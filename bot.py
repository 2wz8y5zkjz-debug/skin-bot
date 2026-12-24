import json, math, os, time
import requests

MIN_RABATT = 50  # Prozent unter Marktwert

WEBHOOK = os.environ["DISCORD_WEBHOOK"]
UA = {"User-Agent": "skin-bot"}


def holen(url, **kwargs):
    for _ in range(5):
        r = requests.get(url, timeout=60, **kwargs)
        if r.status_code != 429:  # 429 = zu viele Anfragen
            break
        time.sleep(30)
    r.raise_for_status()
    return r.json()


def dmarket_preis(name, vergleich):
    """Günstigstes DMarket-Angebot in USD, sonst None."""
    try:
        r = requests.post(
            "https://api.dmarket.com/marketplace-api/v1/aggregated-prices",
            json={"limit": "100", "filter": {"game": "a8db", "titles": [name]}},
            headers=UA, timeout=30)
        time.sleep(0.5)
        r.raise_for_status()
        for eintrag in r.json()["aggregatedPrices"]:
            if eintrag["title"] == name:
                wert = float(eintrag["offerBestPrice"]["Amount"])
                if wert > 0:
                    # Dollar oder Cent? Nimm, was näher am CSFloat-Preis liegt
                    return min((wert, wert / 100),
                               key=lambda w: abs(math.log(w / vergleich)))
    except Exception as fehler:  # DMarket-Ausfall soll den Bot nicht stoppen
        print(f"DMarket-Fehler bei {name}: {fehler}")
    return None


# Angebote von Skinport, Vergleichspreise von CSFloat (alles in USD)
angebote = holen("https://api.skinport.com/v1/items",
                 params={"app_id": 730, "currency": "USD", "tradable": 0},
                 headers={**UA, "Accept-Encoding": "br"})
csfloat = {i["market_hash_name"]: i["min_price"] / 100 for i in
           holen("https://csfloat.com/api/v1/listings/price-list", headers=UA)}

try:
    with open("seen.json") as f:
        seen = json.load(f)
except FileNotFoundError:
    seen = {}


def speichern():
    with open("seen.json", "w") as f:
        json.dump(seen, f)


anzahl = 0
for item in angebote:
    name, preis = item["market_hash_name"], item.get("min_price")
    float_preis = csfloat.get(name)
    grenze = 1 - MIN_RABATT / 100
    if not preis or not float_preis or preis > float_preis * grenze:
        seen.pop(name, None)
        continue
    if preis >= seen.get(name, float("inf")):
        continue  # schon gemeldet

    dm = dmarket_preis(name, float_preis)
    marktwert = min(float_preis, dm) if dm else float_preis  # vorsichtig rechnen
    if preis > marktwert * grenze:
        continue

    dm_text = f"${dm:.2f}" if dm else "nicht verfügbar"
    text = (f"**{name}**\nSkinport: ${preis:.2f} "
            f"(-{(1 - preis / marktwert) * 100:.0f} %)\n"
            f"CSFloat: ${float_preis:.2f} | DMarket: {dm_text}\n{item['item_page']}")
    while True:
        antwort = requests.post(WEBHOOK, json={"content": text}, timeout=30)
        if antwort.status_code != 429:
            break
        time.sleep(antwort.json().get("retry_after", 5))
    antwort.raise_for_status()
    seen[name] = preis
    anzahl += 1
    speichern()
    time.sleep(2)

speichern()
print(f"{anzahl} neue Deals gemeldet")
