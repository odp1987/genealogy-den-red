"""Данные для схемы древа (Topola, site/assets/site-tree.js).

На вход — список людей {id, first, last, sex, b, d, dead, img, parents:[id], spouses:[id]},
на выход — JSON Topola {indis, fams}. Семьи восстанавливаются по парам родителей и супругам."""
import re


def year_event(s):
    """'1828' / 'ок. 1810' / 'ABT 1810' → событие Topola; без года — None."""
    y = re.findall(r"\b(1[0-9]\d\d|20[0-9]\d)\b", s or "")
    if not y: return None
    q = "abt" if re.search(r"ок\.|около|ABT|EST|CAL|~|\?", s or "", re.I) else None
    d = {"year": int(y[0])}
    if q: d["qualifier"] = q
    return {"date": d}


def guess_sex(first, last):
    return "F" if (last or "").endswith(("ая", "ва", "на")) or (first or "").split(" ")[0].endswith(("а", "я")) and (first or "").split(" ")[0] not in ("Никита", "Илья", "Фома", "Кузьма", "Лука", "Савва", "Иона", "Сила") else "M"


def build(people):
    ids = {p["id"] for p in people}
    by = {p["id"]: p for p in people}
    fams, key2fam = [], {}
    def fam_for(pair):
        pair = tuple(sorted(x for x in pair if x in ids))
        if not pair: return None
        if pair not in key2fam:
            f = {"id": "F%d" % (len(fams) + 1), "children": []}
            xs = sorted(pair, key=lambda x: by[x]["sex"] == "F")       # мужчина первым
            if len(xs) == 2: f["husb"], f["wife"] = xs
            else: f["wife" if by[xs[0]]["sex"] == "F" else "husb"] = xs[0]
            key2fam[pair] = f; fams.append(f)
        return key2fam[pair]
    famc = {}
    for p in people:                                   # семьи с детьми
        f = fam_for(p["parents"])
        if f: f["children"].append(p["id"]); famc[p["id"]] = f["id"]
    for p in people:                                   # бездетные пары
        for s in p["spouses"]:
            if s in ids: fam_for((p["id"], s))
    fams_of = {}
    for pair, f in key2fam.items():
        for x in pair: fams_of.setdefault(x, []).append(f["id"])
    indis = []
    for p in people:
        i = {"id": p["id"], "firstName": p["first"], "lastName": p["last"], "sex": p["sex"], "hideId": True, "hideSex": True,
             "fams": fams_of.get(p["id"], [])}
        if p["id"] in famc: i["famc"] = famc[p["id"]]
        for k, key in (("b", "birth"), ("d", "death")):
            e = year_event(p.get(k))
            if e: i[key] = e
        if p.get("dead") and "death" not in i: i["death"] = {"confirmed": True}
        if p.get("img"): i["images"] = [{"url": p["img"]}]
        indis.append(i)
    return {"indis": indis, "fams": fams}
