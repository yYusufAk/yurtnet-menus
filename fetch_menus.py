#!/usr/bin/env python3
"""Updates the KYK dorm menus in <dir> (default: menus) from kykyurtmenu.com, for every city the site has.

Usage: python fetch_menus.py [dir] [--cities ankara,samsun]

For each city it reads the archive page of the current and the next month (and of the previous month, if we
already have a file for it, so its last days still arrive). The archive says which days are published but shows
only the first choice of each item; the choices ("Düğün Çorba / Mahluta Çorba") are on the day pages. A day is
fetched once, two requests a second apart, then marked "full" and never requested again. A day whose pages
cannot be read keeps its archive version and is tried again on the next run; after several failures in a row
the day pages are left alone. A file is rewritten only when its days changed.
"""

import argparse
import datetime
import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

SITE = "https://kykyurtmenu.com"
MONTHS = "ocak subat mart nisan mayis haziran temmuz agustos eylul ekim kasim aralik".split()
CITIES = set("""adana adiyaman afyonkarahisar agri aksaray amasya ankara antalya ardahan artvin aydin balikesir bartin
batman bayburt bilecik bingol bitlis bolu burdur bursa canakkale cankiri corum denizli diyarbakir duzce edirne elazig
erzincan erzurum eskisehir gaziantep giresun gumushane hakkari hatay igdir isparta istanbul izmir kahramanmaras karabuk
karaman kars kastamonu kayseri kilis kirikkale kirklareli kirsehir kocaeli konya kutahya malatya manisa mardin mersin
mugla mus nevsehir nigde ordu osmaniye rize sakarya samsun sanliurfa siirt sinop sivas sirnak tekirdag tokat trabzon
tunceli usak van yalova yozgat zonguldak""".split())
MEALS = (("breakfast", "kahvalti", 0), ("dinner", "aksam", 1))


def get(url: str) -> str:
    time.sleep(1)
    request = urllib.request.Request(url, headers={"User-Agent": "YurtNet menu fetcher"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8")


def parse_archive(page: str, month: str) -> dict:
    days = {}
    # Each day is a card that starts with its "?date=" link and holds two lists: breakfast, then dinner.
    parts = re.split(r'href="/[a-z]+\?date=(\d{4}-\d{2}-\d{2})"', page)
    for date, body in zip(parts[1::2], parts[2::2]):
        lists = re.findall(r"<ul[^>]*>(.*?)</ul>", body, flags=re.S)
        if len(lists) < 2 or not date.startswith(month + "-") or date in days:
            continue
        day = {}
        for (key, _, _), ul in zip(MEALS, lists):
            items = re.findall(r"<li[^>]*>(.*?)</li>", ul, flags=re.S)
            items = [html.unescape(re.sub(r"<[^>]+>", "", i)).strip() for i in items]
            items = [i for i in items if i]
            if items:
                day[key] = items
        if day:
            days[date] = day
    return days


def parse_meal(page: str, date: str, meal_type: int) -> list:
    """Items of one meal from a day page; an item with several choices becomes a list."""
    match = re.search(r'\\"item\\":(\{.*?\})', page)
    if not match:
        raise ValueError("no menu item in the page")
    item = json.loads(json.loads('"' + match.group(1) + '"'))
    if item.get("date") != date or item.get("mealType") != meal_type:
        raise ValueError(f"page is for {item.get('date')} / meal {item.get('mealType')}")
    meal = []
    for key in ("first", "second", "third", "fourth", "fifth", "sixth"):
        choices = [c.strip() for c in re.split(r"\s+/\s+", item.get(key) or "") if c.strip()]
        if choices:
            meal.append(choices[0] if len(choices) == 1 else choices)
    if not meal:
        raise ValueError("menu item is empty")
    return meal


def full_day(city: str, date: str, archived: dict) -> dict:
    day = {}
    for key, slug, meal_type in MEALS:
        if key in archived:
            day[key] = parse_meal(get(f"{SITE}/{city}/{slug}?date={date}"), date, meal_type)
    day["full"] = True
    return day


def months_to_check(today: datetime.date) -> list:
    first = today.replace(day=1)
    previous = (first - datetime.timedelta(days=1)).replace(day=1)
    following = (first + datetime.timedelta(days=32)).replace(day=1)
    return [(previous, False), (first, True), (following, True)]


class Run:
    def __init__(self, root: Path, today: datetime.date):
        self.root, self.today = root, today
        self.archives = 0
        self.broken_cities_in_a_row = 0

    def month(self, city: str, first: datetime.date, create: bool) -> str:
        month = f"{first:%Y-%m}"
        path = self.root / month / f"{city}.json"
        if not path.exists() and not create:
            return ""
        try:
            days = parse_archive(get(f"{SITE}/{city}/arsiv/{MONTHS[first.month - 1]}-{first.year}"), month)
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return ""
            raise
        self.archives += 1
        if not days:
            return ""
        old = json.loads(path.read_text(encoding="utf-8"))["days"] if path.exists() else {}
        new = dict(old)
        failures = 0
        for date in sorted(days):
            if old.get(date, {}).get("full"):
                continue
            new[date] = days[date]
            if failures >= 5 or self.broken_cities_in_a_row >= 3:
                continue
            try:
                new[date] = full_day(city, date, days[date])
                failures = 0
            except (OSError, ValueError) as error:
                failures += 1
                print(f"  {city} {date}: only first choices ({error})", flush=True)
                if failures >= 5:
                    self.broken_cities_in_a_row += 1
        if failures == 0:
            self.broken_cities_in_a_row = 0
        full = sum(1 for d in new.values() if d.get("full"))
        summary = f"{month}: {len(new)} days, {full} full"
        if new == old:
            return summary + " (no change)"
        menu = {
            "city": city,
            "month": month,
            "source": "kykyurtmenu.com",
            "updated": self.today.isoformat(),
            "days": dict(sorted(new.items())),
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(menu, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        index_path = self.root / "index.json"
        index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else {"cities": {}}
        index["cities"][city] = sorted(set(index["cities"].get(city, [])) | {month})
        index_path.write_text(json.dumps(index, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("dir", nargs="?", default="menus", type=Path)
    parser.add_argument("--cities", default="")
    args = parser.parse_args()

    listed = set(re.findall(r"kykyurtmenu\.com/([a-z]+)/arsiv/", get(SITE + "/sitemap.xml"))) & CITIES
    if args.cities:
        listed &= {c.strip() for c in args.cities.split(",")}
    if not listed:
        sys.exit("no cities to fetch (sitemap changed, or --cities matches nothing)")

    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=3))).date()
    run = Run(args.dir, today)
    errors = []
    for number, city in enumerate(sorted(listed), 1):
        parts = []
        for first, create in months_to_check(today):
            try:
                summary = run.month(city, first, create)
            except (OSError, ValueError) as error:
                errors.append(f"{city} {first:%Y-%m}: {error}")
                summary = f"{first:%Y-%m}: error ({error})"
            if summary:
                parts.append(summary)
        print(f"[{number}/{len(listed)}] {city}: {'; '.join(parts) or 'nothing published'}", flush=True)

    if run.broken_cities_in_a_row >= 3:
        sys.exit("day pages kept failing: the site may be blocking us or has changed")
    if run.archives == 0 or len(errors) > len(listed) // 2:
        sys.exit("most requests failed:\n" + "\n".join(errors[:10]))


if __name__ == "__main__":
    main()
