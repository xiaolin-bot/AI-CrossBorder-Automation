"""单元测试: 商品去重"""
import sys
sys.path.insert(0, r'D:\BaiduNetdiskDownload\crossborder')

from core.acquisition.dedup import generate_title_fingerprint, Deduplicator, clear_cache
from core.acquisition.sources.base import NormalizedProduct


class TestGenerateTitleFingerprint:
    def test_basic_fingerprint(self):
        fp = generate_title_fingerprint("Wireless Bluetooth Earbuds ANC")
        assert len(fp) == 16
        assert isinstance(fp, str)

    def test_different_titles_different_fingerprints(self):
        fp1 = generate_title_fingerprint("Wireless Bluetooth Earbuds")
        fp2 = generate_title_fingerprint("Wired USB Headset")
        assert fp1 != fp2

    def test_empty_string(self):
        assert generate_title_fingerprint("") == ""

    def test_stop_words_removed(self):
        """停用词不影响指纹"""
        fp1 = generate_title_fingerprint("New Premium Quality Wireless Earbuds")
        fp2 = generate_title_fingerprint("Wireless Earbuds")
        # 去除停用词后，两者应该相同
        assert fp1 == fp2

    def test_order_independent(self):
        """词语顺序不影响指纹"""
        fp1 = generate_title_fingerprint("Bluetooth Earbuds Wireless")
        fp2 = generate_title_fingerprint("Wireless Bluetooth Earbuds")
        assert fp1 == fp2


class TestDeduplicator:
    def setup_method(self):
        clear_cache()

    def test_url_dedup_in_memory(self):
        dedup = Deduplicator(db_conn=None)
        p = NormalizedProduct(source_url="https://1688.com/offer/123.html", title="Test")
        is_dup, reason = dedup.is_duplicate(p)
        assert not is_dup
        dedup.mark_as_seen(p)
        is_dup2, reason2 = dedup.is_duplicate(p)
        assert is_dup2
        assert "URL" in reason2

    def test_fingerprint_dedup_in_memory(self):
        dedup = Deduplicator(db_conn=None)
        # 两个标题在去除停用词后完全相同
        p1 = NormalizedProduct(title="Wireless Bluetooth Earbuds Noise Cancelling", source_url="http://a.com/1")
        p2 = NormalizedProduct(title="New Premium Quality Wireless Bluetooth Earbuds Noise Cancelling 2025", source_url="http://a.com/2")

        is_dup, reason = dedup.is_duplicate(p1)
        assert not is_dup
        dedup.mark_as_seen(p1)
        is_dup2, reason2 = dedup.is_duplicate(p2)
        # 去除停用词后指纹相同
        assert is_dup2, f"Expected dedup, got reason: {reason2}"

    def test_platform_id_dedup(self):
        dedup = Deduplicator(db_conn=None)
        p1 = NormalizedProduct(
            source_platform="1688",
            source_product_id="12345",
            title="Test 1",
            source_url="http://a.com/1",
        )
        p2 = NormalizedProduct(
            source_platform="1688",
            source_product_id="12345",
            title="Test 2 (same product)",
            source_url="http://a.com/2",
        )

        dedup.mark_as_seen(p1)
        is_dup, reason = dedup.is_duplicate(p2)
        assert is_dup
        assert "商品 ID" in reason
