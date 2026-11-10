"""`code/bibtex_compat.py`：bibtexparser 2.x 上的 1.x 接口。

scholarly 1.7.11 顶层就要 `bibtexparser.bibdatabase.BibDatabase`，而 2.x 已经删掉这个名字
（换成了 `Library` / `Entry` / `parse_string` / `write_string`）。本文件钉住兼容层的行为：
补出来的名字能 import、`dumps()` 产出合法 BibTeX、`loads()` 能把条目转回 1.x 的字典形状。

测试不依赖环境里装的是 1.x 还是 2.x：1.x 时兼容层是空操作，就跳过 2.x 专属的断言。
"""

import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.conftest import FetcherTestCase  # noqa: F401  (installs the stubs first)

from code import bibtex_compat


def _installed_bibtexparser():
    try:
        import bibtexparser
    except Exception:            # noqa: BLE001 —— 没装就跳过
        return None
    return bibtexparser


class BibtexCompatTests(unittest.TestCase):

    def setUp(self):
        self.bp = _installed_bibtexparser()
        if self.bp is None:
            self.skipTest("bibtexparser 未安装")

    # -- 判断版本 ---------------------------------------------------------

    def test_major_version_parsing(self):
        self.assertEqual(bibtex_compat._major_version(types.SimpleNamespace(__version__="2.1.0")), 2)
        self.assertEqual(bibtex_compat._major_version(types.SimpleNamespace(__version__="1.4.0")), 1)
        self.assertEqual(bibtex_compat._major_version(types.SimpleNamespace(__version__="")), 1)

    def test_v1_environment_needs_no_shim(self):
        """1.x 上什么都不装（不覆盖它自己的实现）。"""
        fake = types.SimpleNamespace(__version__="1.4.0")
        self.assertFalse(bibtex_compat.install(fake))

    # -- 2.x 上补出来的接口 -----------------------------------------------

    def test_bibdatabase_is_importable_after_install(self):
        if bibtex_compat._major_version(self.bp) < 2:
            self.skipTest("环境里的 bibtexparser 是 1.x")
        bibtex_compat.install(self.bp)
        from bibtexparser.bibdatabase import BibDatabase
        from bibtexparser.bparser import BibTexParser
        db = BibDatabase()
        db.entries = [{"ENTRYTYPE": "article", "ID": "k1", "title": "T"}]
        self.assertEqual(len(db.entries), 1)
        self.assertTrue(BibTexParser(common_strings=True).common_strings)

    def test_dumps_emits_valid_bibtex(self):
        if bibtex_compat._major_version(self.bp) < 2:
            self.skipTest("环境里的 bibtexparser 是 1.x")
        bibtex_compat.install(self.bp)
        from bibtexparser.bibdatabase import BibDatabase
        db = BibDatabase()
        db.entries = [{"ENTRYTYPE": "inproceedings", "ID": "key1",
                       "title": "A {Nested} Title", "author": "A and B", "year": "2024"}]
        text = self.bp.dumps(db)
        self.assertIn("@inproceedings{key1", text)
        self.assertIn("A {Nested} Title", text)
        self.assertIn("A and B", text)

    def test_loads_returns_v1_shaped_entries(self):
        if bibtex_compat._major_version(self.bp) < 2:
            self.skipTest("环境里的 bibtexparser 是 1.x")
        bibtex_compat.install(self.bp)
        parsed = self.bp.loads("@inproceedings{k2, title = {T2}, year = {2024}}")
        self.assertEqual(len(parsed.entries), 1)
        row = parsed.entries[0]
        self.assertEqual(row["ENTRYTYPE"], "inproceedings")
        self.assertEqual(row["ID"], "k2")
        self.assertEqual(row["title"], "T2")

    def test_install_is_idempotent_and_runs_at_import(self):
        if bibtex_compat._major_version(self.bp) < 2:
            self.skipTest("环境里的 bibtexparser 是 1.x")
        # 模块导入时就装好了（调用方只要 `import code.bibtex_compat` 就够）
        self.assertTrue(getattr(self.bp, "_scholar_compat_installed", False))
        self.assertFalse(bibtex_compat.install(self.bp), "装过之后再调什么都不做")


if __name__ == "__main__":
    unittest.main()
