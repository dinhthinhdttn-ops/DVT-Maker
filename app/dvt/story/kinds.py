"""Loại nội dung của Video thuyết minh: nói về gì, cấu trúc phần, quy tắc viết, khối nên dùng, luật kiểm tra,
mẫu giao diện mặc định. Thêm loại mới chỉ là thêm một mục dữ liệu ở đây (hoặc loại riêng anh lưu), không sửa
bộ dựng."""
from __future__ import annotations

import copy
import json
import os

ENGINE_NAME = "Video thuyết minh"         # tên loại video (tên tạm): chỉ sửa ở đây
DESK_NAME = "Điều tra và phân tích"

KINDS = {
    # ---------------------------------------------------------------- nhóm A: thuyết minh từ tư liệu
    "tong_ket": {
        "label": "Tổng kết, báo cáo", "group": "A",
        "desc": "Tổng kết năm của xã, đoàn thể, công ty: từng phần, con số nổi bật, phương hướng.",
        "parts": ["Mở đầu", "Kết quả từng mặt công tác", "Con số nổi bật", "Phương hướng", "Kết"],
        "rules": "Giữ giọng trang trọng. Mỗi phần mở bằng một bìa phần. Con số phải lấy đúng từ báo cáo.",
        "blocks": ["so_lieu", "danh_sach", "bang"], "theme": "do_vang", "subtitles": False,
        "sensitive_warn": False, "part_label": "PHẦN", "music": "trang_trong",
        "checks": ["number_from"]},
    "gioi_thieu": {
        "label": "Giới thiệu", "group": "A",
        "desc": "Giới thiệu địa phương, trường học, doanh nghiệp, HTX: cảnh đẹp, lịch sử, thế mạnh, con người.",
        "parts": ["Cảnh đẹp mở đầu", "Lịch sử", "Thế mạnh", "Con người", "Liên hệ"],
        "rules": "Giọng gần gũi, tự hào. Có thông tin liên hệ ở cuối.",
        "blocks": ["so_lieu", "dong_thoi_gian", "trich_dan"], "theme": "xanh_que", "subtitles": False,
        "sensitive_warn": False, "part_label": "", "music": "tuoi_sang", "checks": ["number_from"]},
    "phong_su": {
        "label": "Phóng sự, sự kiện", "group": "A",
        "desc": "Diễn biến sự kiện, ý nghĩa, lời người trong cuộc.",
        "parts": ["Diễn biến", "Ý nghĩa", "Lời người trong cuộc"],
        "rules": "Kể theo thứ tự thời gian. Trích lời phải đúng nguyên văn và ghi người nói.",
        "blocks": ["trich_dan", "danh_sach", "so_lieu"], "theme": "doanh_nghiep", "subtitles": True,
        "sensitive_warn": False, "part_label": "", "music": "news", "checks": ["number_from"]},
    "tri_an": {
        "label": "Tri ân, kỷ niệm", "group": "A", "round": 3,
        "desc": "Tưởng niệm, kỷ niệm ngày lễ: chậm, ít chữ, tông tối ấm.",
        "parts": ["Mở đầu", "Ký ức", "Tri ân", "Kết"],
        "rules": "Câu ngắn, chậm, trang trọng. Ít chữ trên hình.",
        "blocks": ["trich_dan", "dong_thoi_gian"], "theme": "tri_an", "subtitles": False,
        "sensitive_warn": False, "part_label": "", "music": "sad", "checks": []},
    "huong_dan": {
        "label": "Hướng dẫn từng bước", "group": "A", "round": 2,
        "desc": "Chuẩn bị, từng bước, lỗi hay gặp.",
        "parts": ["Chuẩn bị", "Các bước", "Lỗi hay gặp"],
        "rules": "Mỗi cảnh một bước, câu ra lệnh ngắn. Nêu lỗi hay gặp và cách tránh.",
        "blocks": ["quy_trinh", "phong_to", "uu_nhuoc", "danh_sach"], "theme": "giay_sang", "subtitles": True,
        "sensitive_warn": True, "part_label": "", "music": "tuoi_sang", "checks": []},
    # ---------------------------------------------------------------- nhóm B: phân tích
    "giai_thich": {
        "label": "Giải thích", "group": "B", "round": 2,
        "desc": "Vì sao, hoạt động thế nào: cơ chế là gì?",
        "parts": ["Câu hỏi", "Cơ chế", "Ví dụ", "Tóm lại"],
        "rules": "Một ý mỗi cảnh. Đi từ câu hỏi tới câu trả lời, có ví dụ đời thường.",
        "blocks": ["quy_trinh", "nhan_qua", "hoi_dap"], "theme": "giay_sang", "subtitles": True,
        "sensitive_warn": True, "part_label": "", "music": "explore", "checks": ["number_from"]},
    "so_sanh": {
        "label": "So sánh, đánh giá sản phẩm", "group": "B", "round": 2,
        "desc": "Nên chọn cái nào, cho ai? Nêu tiêu chí trước rồi so sánh.",
        "parts": ["Tiêu chí", "So sánh", "Ưu nhược", "Nên chọn"],
        "rules": "Nêu tiêu chí trước. Nếu là nội dung quảng cáo phải ghi rõ.",
        "blocks": ["so_sanh", "uu_nhuoc", "cham_diem"], "theme": "phan_tich_toi", "subtitles": True,
        "sensitive_warn": True, "part_label": "", "music": "news", "checks": ["number_from", "ad_disclosure"]},
    "so_lieu_xu_huong": {
        "label": "Số liệu, xu hướng, xếp hạng", "group": "B", "round": 2,
        "desc": "Điều gì đang thay đổi? Biểu đồ, xếp hạng, con số.",
        "parts": ["Bức tranh chung", "Xu hướng", "Xếp hạng", "Ý nghĩa"],
        "rules": "Mọi biểu đồ có nguồn và năm.",
        "blocks": ["bieu_do_cot", "bieu_do_duong", "xep_hang", "so_lieu"], "theme": "phan_tich_toi",
        "subtitles": True, "sensitive_warn": True, "part_label": "", "music": "news",
        "checks": ["number_from", "chart_source"]},
    "kinh_te": {
        "label": "Kinh tế, giá cả, thị trường", "group": "B", "round": 2,
        "desc": "Vì sao tăng, giảm, ai bị ảnh hưởng?",
        "parts": ["Chuyện gì đang xảy ra", "Nguyên nhân", "Ai bị ảnh hưởng", "Theo dõi gì tiếp"],
        "rules": "Không khuyên đầu tư, không hứa lợi nhuận.",
        "blocks": ["bieu_do_duong", "nhan_qua", "bang"], "theme": "doanh_nghiep", "subtitles": True,
        "sensitive_warn": True, "part_label": "", "music": "news", "checks": ["number_from", "no_invest_advice"]},
    "kinh_doanh": {
        "label": "Kinh doanh, bán hàng, quảng cáo", "group": "B", "round": 3,
        "desc": "Vấn đề nằm ở đâu, sửa gì trước?",
        "parts": ["Hiện trạng", "Điểm nghẽn", "Cách sửa", "Kết quả mong đợi"],
        "rules": "Che dữ liệu khách hàng (tên, số điện thoại).",
        "blocks": ["pheu", "bang", "bieu_do_cot"], "theme": "doanh_nghiep", "subtitles": True,
        "sensitive_warn": True, "part_label": "", "music": "news", "checks": ["number_from", "customer_data"]},
    "lich_su": {
        "label": "Lịch sử, sự kiện", "group": "B", "round": 3,
        "desc": "Diễn biến và hệ quả.",
        "parts": ["Bối cảnh", "Diễn biến", "Hệ quả", "Bài học"],
        "rules": "Phân biệt rõ sự kiện và nhận định.",
        "blocks": ["dong_thoi_gian", "trich_dan", "so_lieu"], "theme": "giay_sang", "subtitles": True,
        "sensitive_warn": True, "part_label": "", "music": "explore", "checks": ["number_from"]},
    "nhan_vat": {
        "label": "Nhân vật, tiểu sử", "group": "B", "round": 3,
        "desc": "Điều gì tạo nên người này?",
        "parts": ["Xuất thân", "Bước ngoặt", "Thành tựu", "Di sản"],
        "rules": "Không suy diễn đời tư.",
        "blocks": ["dong_thoi_gian", "trich_dan", "so_do_quan_he"], "theme": "phan_tich_toi", "subtitles": True,
        "sensitive_warn": True, "part_label": "", "music": "explore", "checks": ["number_from"]},
    "chinh_sach": {
        "label": "Chính sách, văn bản mới", "group": "B", "round": 3,
        "desc": "Đổi gì, ai phải làm gì, từ khi nào?",
        "parts": ["Văn bản", "Điểm mới", "Ai phải làm gì", "Từ khi nào"],
        "rules": "Ghi số hiệu, ngày hiệu lực, dẫn văn bản gốc.",
        "blocks": ["so_sanh", "hoi_dap", "danh_sach"], "theme": "doanh_nghiep", "subtitles": True,
        "sensitive_warn": True, "part_label": "", "music": "news", "checks": ["number_from", "doc_number"]},
    "tinh_huong": {
        "label": "Tình huống thực tế", "group": "B", "round": 3,
        "desc": "Bối cảnh, vấn đề, cách làm, kết quả.",
        "parts": ["Bối cảnh", "Vấn đề", "Cách làm", "Kết quả"],
        "rules": "Số trước và sau phải có nguồn.",
        "blocks": ["so_lieu", "quy_trinh", "so_sanh"], "theme": "doanh_nghiep", "subtitles": True,
        "sensitive_warn": True, "part_label": "", "music": "news", "checks": ["number_from"]},
    "cong_nghe": {
        "label": "Công nghệ, phần mềm", "group": "B", "round": 3,
        "desc": "Dùng để làm gì, có đáng không?",
        "parts": ["Là gì", "Dùng thế nào", "So với cái khác", "Có đáng không"],
        "rules": "Ghi ngày vì thông tin nhanh cũ.",
        "blocks": ["phong_to", "so_sanh", "quy_trinh"], "theme": "phan_tich_toi", "subtitles": True,
        "sensitive_warn": True, "part_label": "", "music": "news", "checks": ["number_from", "dated"]},
    "sach_phim": {
        "label": "Sách, phim", "group": "B", "round": 4,
        "desc": "Nội dung, thông điệp, có đáng xem không?",
        "parts": ["Giới thiệu", "Nội dung", "Thông điệp", "Đánh giá"],
        "rules": "Trích ngắn. Không dùng cảnh phim, bìa sách khi chưa có quyền.",
        "blocks": ["trich_dan", "cham_diem", "so_do_quan_he"], "theme": "phan_tich_toi", "subtitles": True,
        "sensitive_warn": True, "part_label": "", "music": "explore", "checks": ["copyright_media"]},
    "the_thao": {
        "label": "Thể thao, chiến thuật", "group": "B", "round": 4,
        "desc": "Vì sao thắng, thua?",
        "parts": ["Trận đấu", "Diễn biến", "Chiến thuật", "Điểm mấu chốt"],
        "rules": "Hình trận đấu có bản quyền: dùng sơ đồ sân đấu thay cho cảnh quay.",
        "blocks": ["san_dau", "bang", "so_lieu"], "theme": "phan_tich_toi", "subtitles": True,
        "sensitive_warn": True, "part_label": "", "music": "news", "checks": ["number_from", "copyright_media"]},
    "suc_khoe": {
        "label": "Sức khỏe, đời sống", "group": "B", "round": 4,
        "desc": "Hiểu đúng thế nào? Kiến thức chung từ nguồn y tế chính thống.",
        "parts": ["Hiểu lầm hay gặp", "Hiểu đúng", "Nên và không nên", "Khi nào cần đi khám"],
        "rules": "Chỉ kiến thức chung từ nguồn y tế chính thống. Không chẩn đoán, không nêu liều thuốc, "
                 "luôn khuyên đi khám khi có dấu hiệu bất thường.",
        "blocks": ["hoi_dap", "uu_nhuoc", "danh_sach"], "theme": "giay_sang", "subtitles": True,
        "sensitive_warn": True, "part_label": "", "music": "tuoi_sang", "checks": ["health_safe"]},
}
ORDER = ["tong_ket", "gioi_thieu", "phong_su", "tri_an", "huong_dan", "giai_thich", "so_sanh", "so_lieu_xu_huong",
         "kinh_te", "kinh_doanh", "lich_su", "nhan_vat", "chinh_sach", "tinh_huong", "cong_nghe", "sach_phim",
         "the_thao", "suc_khoe"]
GROUPS = {"A": "Thuyết minh từ tư liệu có sẵn", "B": "Phân tích"}


def user_file() -> str:
    from .. import paths
    return os.path.join(paths.data_root(), "kinds.json")


def custom() -> dict:
    try:
        return json.load(open(user_file(), encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def all_kinds() -> dict:
    out = copy.deepcopy(KINDS)
    for k, v in custom().items():
        base = copy.deepcopy(out.get(v.get("base", ""), KINDS["tong_ket"]))
        base.update(v)
        base["custom"] = True
        out[k] = base
    return out


def order() -> list[str]:
    a = all_kinds()
    return ORDER + sorted(k for k in a if k not in ORDER)


def get(key: str) -> dict:
    a = all_kinds()
    return a.get(key) or a["tong_ket"]


def save_custom(key: str, data: dict) -> str:
    """Lưu loại riêng của anh (đợt 4)."""
    import re
    key = re.sub(r"[^a-z0-9_]+", "_", key.lower()).strip("_") or "loai_rieng"
    c = custom()
    c[key] = dict(data, custom=True)
    os.makedirs(os.path.dirname(user_file()), exist_ok=True)
    with open(user_file(), "w", encoding="utf-8") as f:
        json.dump(c, f, ensure_ascii=False, indent=1)
    return key


def delete_custom(key: str) -> None:
    c = custom()
    if key in c:
        del c[key]
        with open(user_file(), "w", encoding="utf-8") as f:
            json.dump(c, f, ensure_ascii=False, indent=1)
