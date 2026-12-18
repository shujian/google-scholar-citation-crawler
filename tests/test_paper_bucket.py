"""PaperBucket（某一年持久化的数据）与 BatchFetchSession（当轮抓取）之间的转换。"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.conftest import FetcherTestCase
import unittest

from code.fetch_session import BatchFetchSession, PaperBucket


def _row(title, cid, **extra):
    row = {"title": title, "authors": "A", "venue": "V", "year": "2025",
           "url": f"u-{cid}", "cites_id": cid}
    row.update(extra)
    return row


class BucketConversionTests(FetcherTestCase):
    def test_from_persisted_and_diagnostic_roundtrip(self):
        rows = [_row("A", "cid-a"), _row("B", "cid-b")]
        diag = {"year": 2025, "histogram_count": 7, "cached_total": 2, "seen_total": 5,
                "dedup_count": 3, "termination_reason": "short_page_stop",
                "short_attempts": 2, "stalled": True, "stalled_probe": 7}
        bucket = PaperBucket.from_persisted(2025, rows, diag, resume_offset=10)
        self.assertEqual(bucket.cached_total, 2)
        self.assertEqual(bucket.seen_total, 5)
        self.assertEqual(bucket.dedup_count, 3, "dedup_count 是派生量：seen - cached")
        self.assertEqual(bucket.short_attempts, 2)
        self.assertTrue(bucket.stalled)
        self.assertEqual(bucket.resume_offset, 10)

        out = bucket.diagnostic()
        self.assertEqual(out["cached_total"], 2)
        self.assertEqual(out["seen_total"], 5)
        self.assertEqual(out["dedup_count"], 3)
        self.assertEqual(out["histogram_count"], 7)
        self.assertEqual(out["short_attempts"], 2)
        self.assertEqual(out["termination_reason"], "short_page_stop")
        # 派生量永不为负
        empty = PaperBucket.from_persisted(2025, [], {"seen_total": 0})
        self.assertEqual(empty.dedup_count, 0)

    def test_direct_bucket_uses_the_same_fields_with_the_direct_diagnostic_shape(self):
        diag = {"scholar_total": 48, "cached_total": 7, "seen_total": 7,
                "dedup_count": 0, "termination_reason": "iterator_exhausted"}
        bucket = PaperBucket.from_persisted(
            None, [_row("A", "cid-a"), _row("B", "cid-b")], diag)
        self.assertIsNone(bucket.year)
        self.assertEqual(bucket.target_total, 48)
        self.assertEqual(bucket.seen_total, 7)
        self.assertEqual(bucket.dedup_count, 5, "dedup 仍是 seen - cached 的派生量")
        out = bucket.diagnostic()
        self.assertEqual(out, {
            "scholar_total": 48,
            "cached_total": 2,
            "seen_total": 7,
            "dedup_count": 5,
            "termination_reason": "iterator_exhausted",
        })

    def test_new_session_carries_position_and_known_keys_but_not_the_rows(self):
        rows = [_row("A", "cid-a"), _row("B", "cid-b")]
        resumed = PaperBucket.from_persisted(2025, rows, {}, resume_offset=10)
        session = resumed.new_session(self.fetcher, "/scholar?cites=1")
        self.assertIsInstance(session, BatchFetchSession)
        self.assertEqual(session.citations, [], "session 只装这一轮的行，不复制桶")
        self.assertEqual(session.start_index, 10, "续跑从桶的 resume_offset 开始")
        keys = set(session._known_keys)
        self.assertTrue(keys, "续跑时桶里已有的身份要交给 session 判重")
        for row in rows:
            for key in self.fetcher._citation_identity_keys(row):
                self.assertIn(key, keys)

        fresh = PaperBucket.from_persisted(2025, rows, {})
        session2 = fresh.new_session(self.fetcher, "/scholar?cites=1")
        self.assertEqual(session2.start_index, 0)
        self.assertEqual(session2._known_keys, {}, "从头扫时不带已知身份（要让列表的每一行都数到）")

    def test_absorb_appends_new_rows_and_advances_the_position(self):
        bucket = PaperBucket.from_persisted(2025, [_row("A", "cid-a")], {}, resume_offset=10)
        session = bucket.new_session(self.fetcher, "/scholar?cites=1", start_index=10)
        session._start_index = 14          # 这一轮从 10 数到 14
        session._citations = [_row("C", "cid-c")]
        session._termination_reason = "short_page_stop"
        bucket.absorb(session, self.fetcher)
        self.assertEqual(sorted(c["title"] for c in bucket.citations), ["A", "C"])
        self.assertEqual(bucket.seen_total, 14)
        self.assertEqual(bucket.dedup_count, 12)
        self.assertEqual(bucket.resume_offset, 0, "正常收尾后不再续跑")

    def test_absorb_keeps_the_bucket_on_empty_page(self):
        bucket = PaperBucket.from_persisted(2025, [_row("A", "cid-a")], {}, resume_offset=10)
        bucket.termination_reason = "empty_page"
        session = bucket.new_session(self.fetcher, "/scholar?cites=1", start_index=10)
        session._start_index = 10
        session._termination_reason = "empty_page"
        bucket.absorb(session, self.fetcher)
        self.assertEqual([c["title"] for c in bucket.citations], ["A"])
        self.assertEqual(bucket.resume_offset, 10, "空页不推进，保留续跑位置")

    def test_absorb_merges_a_same_identity_row_instead_of_duplicating(self):
        bucket = PaperBucket.from_persisted(2025, [_row("A", "cid-a")], {}, resume_offset=0)
        session = bucket.new_session(self.fetcher, "/scholar?cites=1", start_index=0)
        session._citations = [_row("A", "cid-a", cite={"mla": "m"})]
        session._start_index = 1
        session._termination_reason = "iterator_exhausted"
        bucket.absorb(session, self.fetcher)
        self.assertEqual(len(bucket.citations), 1)
        self.assertEqual(bucket.citations[0]["cite"], {"mla": "m"},
                         "同身份的行：旧行留下，把 cite 并进去")

    def test_absorb_with_replace_rebuilds_from_the_session(self):
        bucket = PaperBucket.from_persisted(2025, [_row("A", "cid-a"), _row("B", "cid-b")], {})
        session = bucket.new_session(self.fetcher, "/scholar?cites=1", start_index=0)
        session._citations = [_row("C", "cid-c")]
        session._start_index = 1
        session._termination_reason = "iterator_exhausted"
        bucket.absorb(session, self.fetcher, replace=True)
        self.assertEqual([c["title"] for c in bucket.citations], ["C"])
        self.assertEqual(bucket.seen_total, 1)


if __name__ == "__main__":
    unittest.main()
