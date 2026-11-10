"""bibtexparser 2.x 兼容层 —— 让 scholarly 1.7.11 在 2.x 上仍能 import。

scholarly 1.7.11（PyPI 上的最新版）在模块顶层就 `from bibtexparser.bibdatabase import
BibDatabase`，还在两处按 1.x 的接口调用它：

* `publication_parser.bibtex()`：`BibDatabase()` + `.entries = [...]` + `bibtexparser.dumps(db)`；
* `publication_parser._fill()`（仅 `PUBLICATION_SEARCH_SNIPPET` 来源）：
  `bibtexparser.loads(text, BibTexParser(common_strings=True)).entries[-1]`。

bibtexparser 2.x 把这三个名字全换掉了（`Library` / `Entry` / `Field` / `parse_string` /
`write_string`），于是 `import scholarly` 直接失败。本项目自有代码**不用 BibTeX**（阶段 1
早就不抓它了），这里只为让 scholarly 能 import，并让它那两处调用在 2.x 上语义不变。

做法：在 2.x 上补出 1.x 的那四个名字（`bibdatabase.BibDatabase`、`bparser.BibTexParser`、
`loads`、`dumps`），内部转成 2.x 的对象；**不复制 bibtexparser 的解析逻辑**（v1 字典 ⇄ v2
`Entry` 的转换只有十几行）。是 1.x 时什么都不做。

调用方只要在 `import scholarly` 之前 `import code.bibtex_compat` 即可（模块导入时自动安装）。
"""

from __future__ import annotations

import sys
import types


def _major_version(module) -> int:
    text = str(getattr(module, "__version__", "") or "")
    head = text.split(".", 1)[0]
    return int(head) if head.isdigit() else 1


def _entry_to_dict(entry) -> dict:
    """bibtexparser 2.x 的 `Entry` → 1.x 的条目字典（`ENTRYTYPE` / `ID` + 字段）。"""
    row = {field.key: field.value for field in entry.fields}
    row["ENTRYTYPE"] = entry.entry_type
    row["ID"] = entry.key
    return row


def _dict_to_entry(row) -> "object":
    from bibtexparser import model

    fields = [model.Field(key, str(value))
              for key, value in row.items()
              if key not in ("ENTRYTYPE", "ID") and value is not None]
    return model.Entry(str(row.get("ENTRYTYPE") or "article"),
                       str(row.get("ID") or ""), fields)


class _ParsedBibtex:
    """`bibtexparser.loads()` 的返回值：和 1.x 一样只暴露 `.entries`。"""

    def __init__(self, entries):
        self.entries = entries


class _BibTexParser:
    """1.x 的解析器占位：2.x 的 `parse_string()` 不需要它。"""

    def __init__(self, common_strings=False, **kwargs):
        self.common_strings = common_strings
        self.kwargs = kwargs


def _make_bibdatabase_module():
    module = types.ModuleType("bibtexparser.bibdatabase")

    class BibDatabase:
        """1.x 的数据容器：只用到 `entries`（条目字典的列表）。"""

        def __init__(self, entries=None):
            self.entries = list(entries or [])

    def as_entry(row):                     # 兼容 1.x 的便捷构造，没人用也无害
        return _dict_to_entry(row)

    module.BibDatabase = BibDatabase
    module.as_entry = as_entry
    return module


def _make_bparser_module():
    module = types.ModuleType("bibtexparser.bparser")
    module.BibTexParser = _BibTexParser
    return module


def install(module=None) -> bool:
    """在 bibtexparser 2.x 上补出 1.x 的接口。返回"是否动过"（1.x 时为 False）。"""
    bp = module
    if bp is None:
        try:
            import bibtexparser as bp          # noqa: PLC0415 —— 只为探测版本
        except Exception:                      # noqa: BLE001 —— 没装就不管，交给调用方报错
            return False
    if _major_version(bp) < 2:
        return False
    if getattr(bp, "_scholar_compat_installed", False):
        return False

    if "bibtexparser.bibdatabase" not in sys.modules:
        sys.modules["bibtexparser.bibdatabase"] = _make_bibdatabase_module()
    if "bibtexparser.bparser" not in sys.modules:
        sys.modules["bibtexparser.bparser"] = _make_bparser_module()
    bp.bibdatabase = sys.modules["bibtexparser.bibdatabase"]
    bp.bparser = sys.modules["bibtexparser.bparser"]

    def _loads(text, parser=None, **_kwargs):
        library = bp.parse_string(text)
        return _ParsedBibtex([_entry_to_dict(entry) for entry in library.entries])

    def _dumps(db, **_kwargs):
        rows = getattr(db, "entries", None)
        if rows is None:
            rows = db
        library = bp.Library()
        for row in rows:
            try:
                library.add(_dict_to_entry(row))
            except Exception:                  # noqa: BLE001 —— 一条坏条目不该毁掉整份
                continue
        return bp.write_string(library)

    bp.loads = _loads
    bp.dumps = _dumps
    bp._scholar_compat_installed = True
    return True


install()      # 导入即安装：调用方只要先 import 本模块
