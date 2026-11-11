"""从对话框的**带引号格式**里取 venue 与作者全名。

BibTeX 不抓；这两样东西从 Chicago（缺则 MLA）里解析：

    Yi, Sibo, … , and Qi Li. "Jailbreak …: A survey." arXiv preprint arXiv:2407.04295 (2024).
    └──── 作者（引号之前）────┘ └── 标题 ──┘ └──────── venue（收尾引号之后）───────┘

**没有引号的格式不猜**（APA 用斜体、Vancouver 不用引号）：返回空，调用方保持旧行为 ——
这条边界就是当初"五种格式故意不解析"的教训（避免把标题当 venue）。
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from code.cite_format import format_extras, parse_format_parts  # noqa: E402
from code.shared.venue_key import citation_venue_key  # noqa: E402

EXAMPLE = ('Yi, Sibo, Yule Liu, Zhen Sun, Tianshuo Cong, Xinlei He, Jiaxing Song, '
           'Ke Xu, and Qi Li. "Jailbreak attacks and defenses against large language '
           'models: A survey." arXiv preprint arXiv:2407.04295 (2024).')


class ParseFormatPartsTests(unittest.TestCase):

    def test_the_users_example_splits_into_three_parts(self):
        parts = parse_format_parts(EXAMPLE)
        self.assertEqual(parts['authors'],
                         'Yi, Sibo, Yule Liu, Zhen Sun, Tianshuo Cong, Xinlei He, '
                         'Jiaxing Song, Ke Xu, and Qi Li')
        self.assertEqual(parts['title'],
                         'Jailbreak attacks and defenses against large language '
                         'models: A survey')
        self.assertEqual(parts['venue'], 'arXiv preprint arXiv:2407.04295')
        self.assertEqual(parts['year'], '2024')

    def test_conference_venue_keeps_volume_and_pages(self):
        parts = parse_format_parts(
            'Wang, Hao, and Feng Zhang. "A paper." '
            'Proceedings of ACL 2024, pp. 1–10 (2024).')
        self.assertEqual(parts['venue'], 'Proceedings of ACL 2024, pp. 1–10')
        self.assertEqual(parts['year'], '2024')

    def test_a_page_range_is_not_mistaken_for_the_year(self):
        """`(2022): 1897-1907` → 2022，而不是分页区间的尾巴 1907。

        真实数据里就是这样冒出一条 year=1907 的引用（2017 年的论文），随后年份计划被拉成
        1907–2026，1908–1916 每年白跑一次 `as_ylo` 请求。
        """
        parts = parse_format_parts(
            'Skachkov, Nikolay Andreevich, and Konstantin V. Vorontsov. '
            '"Improving the quality of machine translation using the reverse model." '
            'Automation and Remote Control 83, no. 12 (2022): 1897-1907.')
        self.assertEqual(parts['year'], '2022')
        self.assertIn('1897-1907', parts['venue'])

    def test_a_page_range_alone_yields_no_year(self):
        """只有分页区间、没有任何年份 → 不给年份（宁可空着，也不要 1907）。"""
        parts = parse_format_parts(
            'Wang, Hao. "A paper." Journal of Testing 1(2), 1897-1907.')
        self.assertEqual(parts['year'], '')

    def test_bare_trailing_year_is_recognised(self):
        parts = parse_format_parts('Wang, Hao. "A paper." Journal of Testing 2023.')
        self.assertEqual(parts['venue'], 'Journal of Testing')
        self.assertEqual(parts['year'], '2023')

    def test_formats_without_quotes_are_not_parsed(self):
        """APA / Vancouver 没有引号 → 宁可什么都不给，也不猜标题当 venue。"""
        self.assertEqual(parse_format_parts('Team, I. (2023). A title. arXiv.'), {})
        self.assertEqual(parse_format_parts('Team I. A title [Internet]. 2023 Sep 27'), {})
        self.assertEqual(parse_format_parts(''), {})

    def test_only_chicago_is_parsed(self):
        """MLA / APA / Vancouver 是同一份信息的别的显示，不重复解析。"""
        extras = format_extras({'chicago': EXAMPLE,
                                'mla': 'Yi, Sibo. "Something else." Other 2020.'})
        self.assertEqual(extras['venue_source'], 'chicago')
        self.assertEqual(extras['authors_source'], 'chicago')
        self.assertIn('Yule Liu', extras['authors_full'])       # 取的是 Chicago 的全作者
        self.assertNotIn('Something else', extras['venue_text'])
        # 只有别的格式（有引号也不解析）、或 Chicago 无引号 → 一律什么都不给
        self.assertEqual(format_extras({'mla': 'Yi, Sibo. "A survey." arXiv 2024.'}), {})
        self.assertEqual(format_extras({'apa': 'Team, I. (2023). Title. arXiv.'}), {})
        self.assertEqual(format_extras({}), {})
        self.assertEqual(format_extras({'chicago': 'no quotes here'}), {})


class VenueKeyPrecedenceTests(unittest.TestCase):
    """优先级：存量 BibTeX 字段 → `cite.venue_text` → 列表页（截断的）venue。"""

    TRUNCATED = 'Proceedings of the 2025 Conference on Empirical …'

    def test_parsed_venue_beats_the_truncated_list_page(self):
        key, source = citation_venue_key({
            'venue': self.TRUNCATED, 'year': '2025',
            'cite': {'venue_text': 'Proceedings of EMNLP 2025'}})
        self.assertEqual((key, source), ('EMNLP2025', 'normalized'))

    def test_legacy_bibtex_still_wins(self):
        key, source = citation_venue_key({
            'venue': self.TRUNCATED, 'year': '2024',
            'cite': {'venue_text': 'Proceedings of ACL 2024',
                     'bibtex': {'booktitle': 'Proceedings of EMNLP 2024'}}})
        self.assertEqual((key, source), ('EMNLP2024', 'normalized'))

    def test_without_cite_nothing_changes(self):
        key, _source = citation_venue_key({'venue': 'Proceedings of ACL 2024',
                                           'year': '2024'})
        self.assertEqual(key, 'ACL2024')


if __name__ == '__main__':
    unittest.main()


class ChicagoCorrectionTests(unittest.TestCase):
    """Chicago 是权威来源：不一致就用它**修正**当前条目的四个字段。

    身份字段（`url` / `cites_id` / `cid`）一律不动；标题只差大小写/标点不算不一致。
    """

    CHICAGO = ('Yi, Sibo, and Qi Li. "Jailbreak attacks and defenses against large '
               'language models: A survey." arXiv preprint arXiv:2407.04295 (2024).')

    def _citation(self, **over):
        row = {'title': 'Jailbreak attacks and defenses against large language models: A survey',
               'authors': 'S Yi, Q Li',
               'venue': 'arXiv preprint arXiv:2407.04…',
               'year': '2023',
               'url': 'https://arxiv.org/abs/2407.04295',
               'cites_id': '999', 'cid': 'cMQnZmHgB1MJ'}
        row.update(over)
        return row

    def test_truncated_fields_are_corrected_and_audited(self):
        from code.cite_format import apply_chicago_correction
        row = self._citation()
        changed = apply_chicago_correction(row, {'chicago': self.CHICAGO})
        self.assertEqual(row['venue'], 'arXiv preprint arXiv:2407.04295')
        self.assertEqual(row['authors'], 'Yi, Sibo, and Qi Li')
        self.assertEqual(row['year'], '2024')
        self.assertNotIn('title', changed, "标题一致就不该改")
        self.assertEqual(changed['venue']['from'], 'arXiv preprint arXiv:2407.04…')
        self.assertEqual(changed['venue']['to'], 'arXiv preprint arXiv:2407.04295')

    def test_identity_fields_and_url_are_never_touched(self):
        from code.cite_format import apply_chicago_correction
        row = self._citation(url='u', cites_id='1234', cid='cMQnZmHgB1MJ')
        apply_chicago_correction(row, {'chicago': self.CHICAGO})
        self.assertEqual(row['url'], 'u')
        self.assertEqual(row['cites_id'], '1234')
        self.assertEqual(row['cid'], 'cMQnZmHgB1MJ')

    def test_title_differing_only_in_case_or_punctuation_is_not_a_mismatch(self):
        from code.cite_format import apply_chicago_correction
        row = self._citation(title='Jailbreak Attacks and Defenses Against Large Language Models: A survey.')
        changed = apply_chicago_correction(row, {'chicago': self.CHICAGO})
        self.assertNotIn('title', changed)
        self.assertNotIn('title', changed)
        self.assertTrue(row['title'].endswith('survey.'), "原值保持（只差标点）")

    def test_missing_chicago_value_does_not_blank_a_field(self):
        from code.cite_format import apply_chicago_correction
        row = self._citation(venue='keep me')
        # Chicago 串里没有 venue 段（收尾引号后直接是年份）
        changed = apply_chicago_correction(
            row, {'chicago': 'Yi, Sibo. "A title." (2024).'})
        self.assertNotIn('venue', changed)
        self.assertEqual(row['venue'], 'keep me')

    def test_other_formats_do_not_correct_anything(self):
        from code.cite_format import apply_chicago_correction
        row = self._citation()
        before = dict(row)
        self.assertEqual(apply_chicago_correction(row, {'mla': self.CHICAGO}), {})
        self.assertEqual(row, before)


class TitleWithEmbeddedQuotesTests(unittest.TestCase):
    """标题自带引号时，收尾引号必须取**最后一个**。

    非贪婪匹配会在内嵌引号处截断（`title` 只剩前半截、后半截进了 `venue`），
    再由 `apply_chicago_correction()` 写回条目 —— 下游按标题配对时报成"缺引用"。
    """

    def test_inner_curly_quotes_do_not_split_the_title(self):
        parts = parse_format_parts(
            'Poibeau, Thierry. "On “human parity” and “super human performance” in '
            'machine translation evaluation." In Proceedings of the Thirteenth '
            'Language Resources and Evaluation Conference, pp. 6018-6023. 2022.')
        self.assertEqual(parts['title'],
                         'On “human parity” and “super human performance” in '
                         'machine translation evaluation')
        self.assertEqual(parts['venue'],
                         'In Proceedings of the Thirteenth Language Resources and '
                         'Evaluation Conference, pp. 6018-6023')
        self.assertEqual(parts['authors'], 'Poibeau, Thierry')
        self.assertEqual(parts['year'], '2022')

    def test_title_starting_with_a_curly_quote(self):
        parts = parse_format_parts(
            'Bae, Hong-Kyun, and Sang-Wook Kim. "“How to get consensus with '
            'neighbors?”: Rating standardization for accurate collaborative '
            'filtering." Knowledge-Based Systems 234 (2021): 107549.')
        self.assertEqual(parts['title'],
                         '“How to get consensus with neighbors?”: Rating '
                         'standardization for accurate collaborative filtering')
        self.assertEqual(parts['venue'], 'Knowledge-Based Systems 234 (2021): 107549')

    def test_title_with_inner_straight_quotes(self):
        parts = parse_format_parts(
            'Ferstler, Yves. "AI translation of literary texts is" fine", but '
            'readers still prefer human translations." arXiv preprint '
            'arXiv:2606.26040 (2026).')
        self.assertEqual(parts['title'], 'AI translation of literary texts is" fine", '
                                         'but readers still prefer human translations')
        self.assertEqual(parts['venue'], 'arXiv preprint arXiv:2606.26040')

    def test_title_with_an_escaped_quote_character(self):
        parts = parse_format_parts(
            'Goel, Shrey, and Pranam Chatterjee. "Minimal-Action Discrete Schr\\" '
            'odinger Bridge Matching for Peptide Sequence Design." arXiv preprint '
            'arXiv:2601.22408 (2026).')
        self.assertEqual(parts['title'],
                         'Minimal-Action Discrete Schr\\" odinger Bridge Matching '
                         'for Peptide Sequence Design')
        self.assertEqual(parts['venue'], 'arXiv preprint arXiv:2601.22408')

    def test_the_mangled_row_is_corrected_back_to_the_full_title(self):
        from code.cite_format import apply_chicago_correction
        chicago = ('Poibeau, Thierry. "On “human parity” and “super human performance” '
                   'in machine translation evaluation." In Proceedings of the '
                   'Thirteenth Language Resources and Evaluation Conference, '
                   'pp. 6018-6023. 2022.')
        row = {'title': 'On “human parity',
               'venue': 'and “super human performance” in machine translation '
                        'evaluation." In Proceedings of the Thirteenth Language '
                        'Resources and Evaluation Conference, pp. 6018-6023',
               'authors': 'Poibeau, Thierry', 'year': '2022',
               'url': 'https://aclanthology.org/2022.lrec-1.647/',
               'cites_id': '15207774320991617001', 'cid': '6T8DsyveDNMJ'}
        changed = apply_chicago_correction(row, {'chicago': chicago})
        self.assertEqual(row['title'],
                         'On “human parity” and “super human performance” in '
                         'machine translation evaluation')
        self.assertEqual(row['venue'],
                         'In Proceedings of the Thirteenth Language Resources and '
                         'Evaluation Conference, pp. 6018-6023')
        self.assertEqual(changed['title']['from'], 'On “human parity')
        self.assertEqual(row['url'], 'https://aclanthology.org/2022.lrec-1.647/')
        self.assertEqual(row['cites_id'], '15207774320991617001')
