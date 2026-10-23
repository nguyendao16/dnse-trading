# Vietnam Stock Market Data & Signal Monitor – Theo dõi dữ liệu và tín hiệu thị trường chứng khoán

**Prototype bằng Python kết hợp dữ liệu giá từ công ty chứng khoán, lịch sử OHLCV, chỉ báo kỹ thuật và quy tắc tạo tín hiệu giao dịch.**

Repository này thử nghiệm kiến trúc hệ thống xử lý dữ liệu theo sự kiện (event-driven): nạp dữ liệu giá lịch sử, đăng ký nhận giá trực tuyến, cập nhật dữ liệu theo từng mã cổ phiếu, tạo tín hiệu theo quy tắc và theo dõi trạng thái lệnh. Đây **không phải mô hình Machine Learning** và **chưa phải chiến lược giao dịch được chứng minh có lợi nhuận**.

**Công nghệ:** Python | MQTT over WebSockets | Requests | Pandas | pandas-ta | SQLite | DNSE APIs | CafeF data

> **Lưu ý an toàn:** Repository có các phương thức API cần xác thực để đặt và hủy lệnh thật. Trong logic chiến lược được công bố hiện tại, dòng gửi lệnh mua đã được comment và tín hiệu thỏa điều kiện được ghi vào `orders.csv`. Không bật thực thi bằng tiền thật trước khi kiểm tra bảo mật, xây dựng giới hạn rủi ro và kiểm thử đầy đủ.

## Các chức năng đã triển khai

- Các phương thức xác thực và truy cập API tài khoản/lệnh DNSE trong [`dnse.py`](dnse.py).
- Đăng ký nhận dữ liệu thị trường DNSE qua **MQTT chạy trên WebSockets**.
- Tải giá lịch sử từ endpoint CafeF, có phân trang và thử lại khi request gặp lỗi.
- Lưu dữ liệu giá lịch sử trong SQLite và nạp/cập nhật dữ liệu tăng dần.
- Tính các chỉ báo kỹ thuật: **RSI, Bollinger Bands, SMA-20 và SMA-50**.
- Phát hiện tín hiệu mua dựa trên quy tắc, có điều kiện lọc và tham chiếu trạng thái lệnh.
- Quản lý lệnh bằng SQLite và các phương thức polling trạng thái lệnh.
- Ghi log ra terminal và file log luân phiên.

## Luồng xử lý dữ liệu

```mermaid
flowchart TD
    A["Giá lịch sử từ CafeF"] --> C["Lưu OHLCV vào SQLite"]
    C --> D["Lịch sử theo từng mã trong Pandas"]
    B["Giá thị trường từ DNSE MQTT"] --> E["Cập nhật giá và nến hiện tại"]
    D --> E
    E --> F["Tính lại các chỉ báo kỹ thuật"]
    F --> G["Kiểm tra quy tắc tạo tín hiệu"]
    G --> H["Ghi tín hiệu dự kiến vào orders.csv"]
    I["Broker REST Order API"] -.-> J["Order Manager và polling"]
```

Nhánh quản lý lệnh qua API môi giới đã được triển khai riêng, nhưng **nhánh kiểm tra tín hiệu đang chạy không tự động gửi lệnh thật** trong phiên bản public hiện tại.

## Quy tắc tạo tín hiệu

Logic tạo tín hiệu thử nghiệm được viết trong [`logic.py`](logic.py):

1. Khi có đủ dữ liệu lịch sử, tính **RSI (14)**, **Bollinger Bands (20, 2)**, **SMA-20** và **SMA-50**.
2. Xem xét tín hiệu mua khi RSI **nhỏ hơn 30** và giá hiện tại **không cao hơn dải Bollinger dưới**.
3. Bỏ qua tín hiệu nếu giá đã giảm **hơn 10% so với SMA-20**.
4. Áp dụng giới hạn đơn giản theo số lệnh đang được theo dõi và không tạo thêm ứng viên cho mã đã có trong danh sách lệnh đang hoạt động.
5. Ghi thông tin lệnh mua giới hạn dạng ứng viên vào `orders.csv`, thay vì gọi hàm gửi lệnh thật đã được comment.

Đây chỉ là một **heuristic thử nghiệm**. Repository hiện chưa công bố walk-forward backtest, đánh giá phí giao dịch, mô hình slippage hoặc kết quả lợi nhuận điều chỉnh theo rủi ro. Một tín hiệu được ghi log không chứng minh rằng giao dịch tương ứng sẽ thành công.

## Cấu trúc repository

```text
main.py                    # Khởi tạo dịch vụ và đăng ký nhận dữ liệu thị trường
logic.py                   # Nạp dữ liệu lịch sử, chỉ báo và quy tắc tín hiệu
dnse.py                    # Xác thực, API REST và kết nối MQTT với DNSE
cafeF/cafe_scraper.py      # Gọi API dữ liệu lịch sử và phân tích kết quả
cafeF/stock_history.py    # Nạp dữ liệu lịch sử vào SQLite
orders/order_manager.py   # Lưu trạng thái lệnh và polling
orders/orders.db           # File database hiện đang được Git theo dõi
```

## Khảo sát phần dữ liệu giá lịch sử

Bạn có thể tìm hiểu riêng luồng tải dữ liệu lịch sử mà không cần đăng nhập tài khoản môi giới. Trong môi trường Python, cài các dependency cần thiết cho phần này (hiện repository chưa có file requirements khóa phiên bản):

```bash
python -m pip install requests pandas tqdm
cd cafeF
python stock_history.py
```

Script tải dữ liệu lịch sử đang chứa một danh sách mã cổ phiếu và ngày bắt đầu làm ví dụ. Nó truy vấn endpoint ngoài của CafeF và ghi dữ liệu vào SQLite cục bộ. Kết quả phụ thuộc vào tính khả dụng và điều kiện sử dụng nguồn dữ liệu. Bạn có thể điều chỉnh cấu hình ví dụ trong script.

### Tích hợp với tài khoản chứng khoán

File [`main.py`](main.py) nạp thông tin đăng nhập từ biến môi trường và khởi tạo phiên làm việc DNSE có xác thực. Code hiện đọc `usernameEntrade` và `password`; bước xác thực có thể yêu cầu nhập Smart OTP.

**Không dùng `main.py` như một lệnh quickstart trực tiếp với tài khoản tiền thật.** Trước hết cần kiểm tra các endpoint, bật xác minh chứng chỉ TLS, bảo vệ dữ liệu tài khoản và bổ sung chế độ chỉ đọc hoặc mô phỏng rõ ràng. Repository hiện chưa cung cấp chế độ paper trading riêng được bảo đảm an toàn.

## Các vấn đề kỹ thuật cần lưu ý

Dự án có giá trị thực hành trong việc kết hợp HTTP, MQTT, Pandas và database, nhưng chưa được hoàn thiện để vận hành production:

| Hạng mục | Tình trạng hiện tại / việc cần làm |
| --- | --- |
| Gửi lệnh giao dịch | Có các phương thức API; lệnh mua tự động trong chiến lược đang được comment |
| Dữ liệu lịch sử | Tích hợp truy xuất CafeF; cấu trúc hoặc khả năng truy cập nguồn có thể thay đổi |
| Đánh giá tín hiệu | Đã có logic quy tắc; chưa có backtest hay lợi nhuận được kiểm chứng |
| Bảo mật | `dnse.py` đang tắt xác minh chứng chỉ TLS cho MQTT; cần sửa trước khi dùng thật |
| Dữ liệu nhạy cảm | `orders/orders.db` đang được Git theo dõi; cần kiểm tra và làm sạch thông tin tài khoản/lệnh trước khi công khai |
| Quản trị rủi ro | Cần cơ chế position sizing, giới hạn mức phơi nhiễm, dry-run và circuit breaker trước khi giao dịch thật |
| Khả năng tái lập | Cần khóa phiên bản dependency, unit test và bộ phát lại dữ liệu có fixture |

## Hướng phát triển tiếp theo

1. Tách rõ các module **thu thập dữ liệu thị trường**, **sinh tín hiệu** và **thực thi lệnh** để có thể chạy thử độc lập.
2. Xây dựng chế độ phát lại dữ liệu offline / paper trading, mặc định không cho phép gửi lệnh thật.
3. Đánh giá tín hiệu bằng backtest tránh look-ahead bias, có tính phí giao dịch và slippage, trước khi cân nhắc chạy thật.
4. Thay các câu SQL tạo động bằng tên mã chứng khoán đã được kiểm tra hợp lệ và truy vấn tham số hóa ở những vị trí được hỗ trợ.
5. Không đưa secrets và database chứa lệnh vào source control; bổ sung bước CI kiểm tra việc vô tình commit credentials.

## Tác giả và tuyên bố miễn trừ

Dự án thử nghiệm về xử lý dữ liệu thị trường và kiến trúc hệ thống giao dịch được phát triển bởi [Đào Khôi Nguyên](https://github.com/nguyendao16).

**Chỉ dành cho mục đích học tập và thử nghiệm.** Nội dung repository và README không phải lời khuyên đầu tư; không có bất kỳ khẳng định nào về hiệu suất sinh lời. Repository hiện chưa khai báo giấy phép mã nguồn mở ở cấp thư mục gốc.
