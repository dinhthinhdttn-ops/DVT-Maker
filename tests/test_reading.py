"""Đọc đúng số, đơn vị, ngày tháng, viết tắt, từ mượn."""
import pytest

from dvt.text import lexicon as L
from dvt.text import normalize, vncheck

CASES = [
    ("Quãng đường 35km.", "ba mươi lăm ki lô mét"),
    ("Ngày 12/3/2024", "ngày mười hai tháng ba năm hai nghìn không trăm hai mươi tư"),
    ("chiếm đoạt 1,5 tỷ đồng", "một phẩy năm tỷ đồng"),
    ("Có 1.000 người", "một nghìn người"),
    ("Lúc 7h30", "bảy giờ ba mươi"),
]


@pytest.mark.parametrize("src,want", CASES)
def test_spoken(src, want):
    assert want in normalize.spoken(src).lower().replace("-", " ")


def test_ngan_style():
    assert "một ngàn" in normalize.spoken("1.000 người", thousand="ngàn")


def test_user_dict_wins():
    assert "gờ-ráp" in normalize.spoken("Tài xế Grab", {"Grab": "gờ-ráp"})


def test_lexicon_is_full():
    assert L.count() > 1500
    cats = {e.cat for e in L.load_builtin()}
    for c in ("don-vi", "tien-te", "co-quan-viet-tat", "tinh-thanh", "quoc-gia", "thuong-hieu", "tu-muon"):
        assert c in cats


def test_unit_not_word():
    # "m" chỉ đọc là mét khi đứng sau số
    out = normalize.spoken("Anh m đi đâu, cao 3m")
    assert "ba mét" in out and "Anh m" in out or "anh m" in out.lower()


def test_no_foreign_left():
    out = normalize.spoken("Facebook và Zalo")
    assert not vncheck.foreign_words(out), out
