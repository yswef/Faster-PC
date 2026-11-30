# ============================================================
#  © Yousef Alhamzy (يوسف الحمزي) — Faster-PC — Mother Panel integration
#  file: mother_panel/build_zip.py  |  app_id (boards.id): 13
# ============================================================
"""يبني حزمة ZIP لحزمة التسليم (deliverables) بلوحة الأم.

الاستخدام:
    python mother_panel/build_zip.py            # يبني mother_panel/dist/mother_panel_faster_pc.zip
    python mother_panel/build_zip.py --list     # يعرض محتويات الحزمة فقط

لا يحتوي أي توكن؛ يُشغَّل محليًا فقط ولا يُرفع مع المستودع (dist/ مُهمَل في .gitignore).
"""

from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
DIST = HERE / "dist"
INCLUDE: tuple[str, ...] = (
    "app.json",
    "map.json",
    "requirements.json",
    "settings.json",
    "min_version.json",
    "MOTHER_PANEL_HANDOFF.md",
)
# ملفات PHP المقترحة للوحة الأم (غير مطلوبة للتشغيل؛ تسليم اختياري)
PANEL_DIR = HERE / "panel"


def build_zip() -> Path:
    DIST.mkdir(parents=True, exist_ok=True)
    target = DIST / "mother_panel_faster_pc.zip"
    files: list[Path] = [HERE / name for name in INCLUDE]
    if PANEL_DIR.is_dir():
        files += sorted(p for p in PANEL_DIR.rglob("*") if p.is_file())
    missing = [str(p.relative_to(HERE)) for p in files if not p.is_file()]
    if missing:
        raise SystemExit(f"ملفات ناقصة: {missing}")
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in files:
            arcname = Path("mother_panel") / path.relative_to(HERE)
            zinfo = zipfile.ZipInfo.from_file(path, arcname.as_posix())
            zinfo.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(zinfo, path.read_bytes(), compresslevel=9)
    return target


def list_zip() -> list[str]:
    target = DIST / "mother_panel_faster_pc.zip"
    if not target.is_file():
        return []
    with zipfile.ZipFile(target) as zf:
        return sorted(zf.namelist())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="بناء حزمة تسليم لوحة الأم")
    parser.add_argument("--list", action="store_true", help="عرض محتويات الحزمة المبنية")
    args = parser.parse_args(argv)
    if args.list:
        for name in list_zip():
            print(name)
        return 0
    target = build_zip()
    with zipfile.ZipFile(target) as zf:
        count = len(zf.namelist())
    print(f"تم بناء الحزمة: {target} ({count} ملفًا)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# ==== End of file — © Yousef Alhamzy (يوسف الحمزي) — Faster-PC ====
