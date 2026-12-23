# DVT Maker · Điều tra và phân tích

Tool Windows dựng video phim tài liệu điều tra, phân tích (vụ án có thật, lừa đảo, lịch sử, tiểu sử, kinh tế) dài 3 đến 10 phút.

1. **Chủ đề và nguồn:** ý tưởng, link báo, tệp Word/PDF; Gemini tìm thêm báo chính thống và ghi nguồn từng câu.
2. **Kịch bản:** chia cảnh, lời hiện (phụ đề) và lời đọc (số, đơn vị, viết tắt, từ mượn viết ra cách đọc theo Từ điển đọc).
3. **Giọng đọc:** VieNeu đọc từng câu (giọng có sẵn hoặc giọng nhân bản), hoặc nhập giọng thật; Whisper nghe lại và tô đỏ câu đọc sai.
4. **Ảnh minh hoạ:** ảnh của anh, kho tư liệu, hoặc AI vẽ (không vẽ mặt người thật).
5. **Timeline và bản nháp:** dựng nháp nhanh, sửa cảnh nào chỉ dựng lại cảnh đó.
6. **Dựng và xuất:** 16:9, 9:16, Shorts 60 giây, phụ đề .srt, ảnh bìa, chữ đăng YouTube, danh sách nguồn, gói CapCut.

Thêm ở bản 0.2.1: chọn AI Gateway (cổng dùng chung, khoá gw) thay cho khoá Gemini, ở Cài đặt, thẻ AI.

Thêm ở bản 0.2.0: chữ Gemini hiện dần khi đang viết, mở bài nguồn để đối chiếu, ngày đăng bài, đánh dấu khoanh đỏ
hoặc gạch chân chi tiết trên ảnh, nhắc bản quyền ảnh báo, tự phối mẫu riêng kèm video xem thử, đoạn mở đầu và đoạn kết
của kênh, chọn đoạn Shorts trên timeline, kéo thả cảnh trên timeline, đo âm lượng chuẩn YouTube, phụ đề dọc to rõ,
file video nhẹ hơn.

Mọi hình đạo cụ (hồ sơ, bản đồ, dòng thời gian, bảng điều tra, màn hình, toà soạn) vẽ bằng code, không dùng ảnh báo và không dùng mặt người thật.

## Chạy từ mã nguồn

```
pip install -r requirements-app.txt
python app/main.py
```

## Đóng bản cài

GitHub Actions: chạy workflow `build-windows` (tự kiểm bản đóng gói và bản đã cài, rồi đăng bản dùng thử).
Trên máy Windows: chạy `BUILD_WINDOWS.bat`.

Mô hình AI (SDXL Turbo, VieNeu-TTS, Whisper) tải sau trong tool, mục Cài đặt → Mô hình AI.
