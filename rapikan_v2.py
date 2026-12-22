"""Gabungkan modul dan buang fungsi kembar yang tidak terpakai.

Jalankan dari folder aplikasi:
  python rapikan.py            # hanya pratinjau, tidak mengubah apa pun
  python rapikan.py --apply    # backup lalu terapkan
"""
import argparse
import ast
import re
import sys
import zipfile
from datetime import datetime
from pathlib import Path

INTEGRITY = ["ayu_integrity_phase1", "ayu_transaction_integrity", "restore_crash_recovery"]
MOVED = {name: "integrity" for name in INTEGRITY}
MOVED["operational_calendar"] = "shared_helpers"
# Kandidat saja: dihapus hanya bila benar-benar tidak dirujuk di mana pun.
CANDIDATES = {
    "load_database", "save_database", "load_supervisi_database",
    "save_supervisi_database", "load_master_lokasi_excel", "save_master_lokasi_excel",
    "load_master_akses", "save_master_akses", "verify_user_pin",
    "verify_admin_password", "reset_session_on_user_change", "save_jadwal_spg",
    "get_schedule_info_for_team", "_cached_load_db_transformed",
    "_cached_load_sup_transformed",
}
SKIP_DIRS = {"tools", "venv", "env", "site-packages", "__pycache__", "node_modules"}


def find_sources(root):
    found = {}
    for path in sorted(root.rglob("*.py")):
        parts = path.relative_to(root).parts[:-1]
        if any(p in SKIP_DIRS or p.startswith((".", "backup")) for p in parts):
            continue
        if path.resolve() == Path(__file__).resolve():
            continue
        found[path] = path.read_bytes().decode("utf-8")
    return found


def references(tree, own_module, skip):
    """Nama yang dipakai oleh sebuah file (node di `skip` diabaikan)."""
    used, stack, aliases = set(), [tree], {"schedule_entry"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            aliases |= {a.asname for a in node.names if a.name == "schedule_entry" and a.asname}
    while stack:
        node = stack.pop()
        if node in skip:
            continue
        if own_module and isinstance(node, ast.Name):
            used.add(node.id)
        elif own_module and isinstance(node, ast.Constant) and isinstance(node.value, str):
            used.add(node.value)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            used.add(node.value.removeprefix("schedule_entry."))
        elif isinstance(node, ast.ImportFrom) and node.module == "schedule_entry":
            used |= {a.name for a in node.names}
        elif (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
              and node.value.id in aliases):
            used.add(node.attr)
        stack.extend(ast.iter_child_nodes(node))
    return used


def strip_dead(path, sources):
    text = sources[path]
    trees = {p: ast.parse(t) for p, t in sources.items()}
    tree = trees[path]
    nodes = {n.name: n for n in tree.body
             if isinstance(n, ast.FunctionDef) and n.name in CANDIDATES}
    dead = set(nodes)
    while True:
        skip = {nodes[n] for n in dead}
        used = set()
        for p, t in trees.items():
            used |= references(t, p == path, skip)
        if not dead & used:
            break
        dead -= used
    lines = text.split("\n")
    for node in sorted((nodes[n] for n in dead), key=lambda n: n.lineno, reverse=True):
        start = min([node.lineno] + [d.lineno for d in node.decorator_list]) - 1
        end = node.end_lineno
        while end < len(lines) and not lines[end].strip():
            end += 1
        del lines[start:end]
    return "\n".join(lines), sorted(dead)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--folder", default=".")
    args = parser.parse_args()
    root = Path(args.folder).resolve()
    sources = find_sources(root)

    need = INTEGRITY + ["operational_calendar", "shared_helpers", "schedule_entry", "reportspg"]
    missing = [n for n in need if root / f"{n}.py" not in sources]
    if missing:
        sys.exit("Dibatalkan, file tidak ditemukan: " + ", ".join(missing))
    if (root / "integrity.py").exists():
        sys.exit("Dibatalkan: integrity.py sudah ada.")

    new = dict(sources)
    pattern = re.compile(r"^([ \t]*from[ \t]+)(%s)([ \t]+import\b)" % "|".join(MOVED), re.M)
    for path in new:
        if path.name.startswith("test_") or "tests" in path.relative_to(root).parts[:-1]:
            # File uji juga menyebut modul lewat "import x", sys.modules, dan patch("x.y").
            new[path] = re.sub(r"\b(%s)\b" % "|".join(MOVED), lambda m: MOVED[m[1]], new[path])
        else:
            new[path] = pattern.sub(lambda m: m[1] + MOVED[m[2]] + m[3], new[path])

    new[root / "integrity.py"] = "\n\n".join(
        f"# ===== dari {n}.py =====\n{new.pop(root / f'{n}.py').strip()}" for n in INTEGRITY
    ) + "\n"
    calendar = new.pop(root / "operational_calendar.py").strip()
    helpers = root / "shared_helpers.py"
    new[helpers] = f"{new[helpers].rstrip()}\n\n\n# ===== dari operational_calendar.py =====\n{calendar}\n"

    schedule = root / "schedule_entry.py"
    new[schedule], dead = strip_dead(schedule, new)

    # Semua hasil harus valid dan tidak lagi menyebut modul lama.
    for path, text in new.items():
        compile(text, str(path), "exec")
        for node in ast.walk(ast.parse(text)):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            elif isinstance(node, ast.Constant) and node.value in MOVED:
                names = [node.value]
            if set(names) & set(MOVED):
                sys.exit(f"Dibatalkan: {path.name} baris {node.lineno} masih merujuk modul lama.")

    changed = [p for p in new if new[p] != sources.get(p)]
    removed = [p for p in sources if p not in new]
    print("Diubah/dibuat:", *[f"  {p.relative_to(root)}" for p in changed], sep="\n")
    print("Dihapus:", *[f"  {p.relative_to(root)}" for p in removed], sep="\n")
    print(f"Fungsi tak terpakai di schedule_entry.py ({len(dead)}):", ", ".join(dead) or "-")
    if not args.apply:
        print("\nPratinjau saja. Jalankan dengan --apply untuk menerapkan.")
        return

    backup = root / f"backup_rapikan_{datetime.now():%Y%m%d_%H%M%S}.zip"
    with zipfile.ZipFile(backup, "x") as archive:
        for path in sources:
            archive.write(path, path.relative_to(root))
    for path in changed:
        path.write_bytes(new[path].encode("utf-8"))
    for path in removed:
        path.unlink()
    print(f"\nSelesai. Backup: {backup.name}")


if __name__ == "__main__":
    main()
