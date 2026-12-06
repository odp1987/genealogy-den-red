"""sync_indexes.py — забрать свежие поимённые индексы из закрытого репозитория genealogy-research.

    python3 tools/sync_indexes.py /path/to/genealogy-research [--fetch]

Что делает:
1. Для каждой части каждого документа из tools/data/indexes/manifest.json берёт файл parts[].src из той ветки
   origin/*, где он изменён позже всего (индексация идёт в разных ветках), и кладёт копию в
   tools/data/indexes/<place>/<code>.tsv.
2. Ищет в genealogy-research новые TSV с файлом-спутником <имя>.site.json и добавляет их в manifest.json
   (auto: true). Спутник — JSON вида:
     {"place": "saltovo", "slug": "mk1914", "k": "МК", "y": 1914, "t": "Название документа",
      "c": "архив, фонд, опись, дело, листы", "film": "007820855", "place_col": "место", "part": "Рождения"}
   (film, place_col и part необязательны; несколько TSV с одинаковыми place+slug становятся частями одного документа).
3. Печатает TSV, которых нет ни в manifest, ни в списке ignore: их нужно описать (спутником или строкой в manifest),
   иначе они на сайт не попадут.
Никогда не копирует пути из never_publish (МК 1916/1918, ЗАГС, research/private)."""
import json, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
IX = HERE / "data" / "indexes"
MAN = IX / "manifest.json"


def git(repo, *a):
    return subprocess.run(["git", "-C", str(repo), "-c", "core.quotepath=false", *a], capture_output=True, text=True, check=True).stdout


def branches(repo):
    return [b.strip() for b in git(repo, "branch", "-r", "--format=%(refname:short)").split("\n") if b.strip() and not b.strip().endswith("HEAD")]


def files_by_branch(repo):
    """путь -> (время последнего изменения, ветка) — самая свежая версия среди всех веток origin/*."""
    best = {}
    for b in branches(repo):
        for p in git(repo, "ls-tree", "-r", "--name-only", b).split("\n"):
            if not (p.endswith(".tsv") or p.endswith(".site.json")):
                continue
            best.setdefault(p, []).append(b)
    out = {}
    for p, bs in best.items():
        cand = []
        for b in bs:
            t = git(repo, "log", "-1", "--format=%ct", b, "--", p).strip()
            cand.append((int(t or 0), b))
        out[p] = max(cand)
    return out


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    repo = Path(sys.argv[1])
    if "--fetch" in sys.argv:
        git(repo, "fetch", "-q", "origin")
    man = json.loads(MAN.read_text(encoding="utf-8"))
    deny = man.get("never_publish", [])
    allf = files_by_branch(repo)

    # 2. спутники .site.json -> manifest (auto)
    docs = [d for d in man["docs"] if not d.get("auto")]
    auto = {}
    for p, (_, b) in sorted(allf.items()):
        if not p.endswith(".site.json"):
            continue
        tsv = p[: -len(".site.json")] + ".tsv"
        if tsv not in allf or any(x in tsv for x in deny):
            continue
        meta = json.loads(git(repo, "show", f"{b}:{p}"))
        key = (meta["place"], meta["slug"])
        d = auto.setdefault(key, {k: meta.get(k, "") for k in ("place", "slug", "k", "y", "t", "c", "film")} | {"auto": True, "parts": []})
        if meta.get("place_col"):
            d["place_col"] = meta["place_col"]
        part = meta.get("part", "")
        code = meta["slug"] + (f"_{len(d['parts']) + 1}" if part else "")
        d["parts"].append({"code": code, "name": part, "src": tsv})
    known = {(d["place"], d["slug"]) for d in docs}
    for key, d in auto.items():
        if key in known:
            print(f"! спутник {key} совпадает с ручной записью manifest — пропущен")
            continue
        docs.append(d)
        print(f"+ из спутника: {d['place']}/{d['slug']} ({len(d['parts'])} ч.)")
    man["docs"] = docs
    MAN.write_text(json.dumps(man, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    # 1. копии TSV
    used = set()
    for d in docs:
        for pt in d["parts"]:
            src = pt["src"]; used.add(src)
            if any(x in src for x in deny):
                sys.exit(f"Запрещённый к публикации файл в manifest: {src}")
            if src not in allf:
                print(f"? нет в genealogy-research: {src}")
                continue
            t, b = allf[src]
            dst = IX / d["place"] / f"{pt['code']}.tsv"
            dst.parent.mkdir(parents=True, exist_ok=True)
            new = git(repo, "show", f"{b}:{src}")
            old = dst.read_text(encoding="utf-8") if dst.exists() else None
            if new != old:
                dst.write_text(new, encoding="utf-8")
                print(f"обновлён {dst.relative_to(HERE.parent)} ← {b}:{src} ({new.count(chr(10))} строк)")

    # 3. неописанные TSV
    ign = man.get("ignore", [])
    rest = [p for p in allf if p.endswith(".tsv") and p not in used and not any(p.startswith(i) or p == i for i in ign) and not any(x in p for x in deny)]
    if rest:
        print("\nНеописанные TSV (добавить в manifest.json, спутник .site.json или ignore):")
        for p in sorted(rest):
            print("  ", allf[p][1], p)


if __name__ == "__main__":
    main()
