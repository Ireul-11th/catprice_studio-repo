# CatPrice Studio – 2 app, 1 database

```
catprice_studio/
├─ shared/            SQLite dùng chung (db.py) + hằng số & bộ sinh dữ liệu mẫu (schema.py)
├─ data/catprice.db   tự tạo ở lần chạy đầu (300 hồ sơ mẫu)
├─ catprice_admin/    App quản trị + ML         → http://127.0.0.1:5000
└─ catprice_store/    App bán hàng cho khách    → http://127.0.0.1:5001
```

## Chạy trong PyCharm
1. File → Open → chọn thư mục **catprice_studio** (thư mục ngoài cùng).
2. Tạo Virtualenv, rồi Terminal: `pip install -r requirements.txt`
3. Chuột phải `catprice_admin/app.py` → Run, rồi chuột phải `catprice_store/app.py` → Run (chạy cùng lúc, 2 cổng khác nhau).

## Dữ liệu chung hoạt động thế nào
- Admin thêm / sửa / xóa / nhập CSV / làm sạch → app bán hàng thấy ngay khi tải lại trang.
- App bán hàng hiển thị mèo có trạng thái **Đang nuôi** và **Đang giữ** (mèo **Đã có chủ** bị ẩn).
- Khách bấm "Liên hệ / Giữ mèo" → mèo chuyển **Đang giữ** trong DB; admin thấy ở bảng "Khách đặt giữ" (nút *Đã bán* / *Hủy giữ*).
- Không ai chốt sau 48 giờ → mèo tự trở về **Đang nuôi**.
- Muốn làm lại từ đầu: xóa `data/catprice.db`.

## Lưu ý
- Ảnh/câu chuyện/cân nặng mèo không có trong data, nên app bán hàng vẽ hình minh họa theo màu lông và viết câu chuyện mẫu; bỏ ảnh thật vào `catprice_store/static/img/cats/<ID>.jpg` (ví dụ `CAT-001.jpg`) để thay.
- Nhớ dùng «Xuất CSV» (admin) để lấy tệp mẫu đúng cột khi nhập data thật.
