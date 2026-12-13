# Hana Pet House

Ứng dụng web Flask cho cửa hàng thú cưng, gồm cửa hàng trực tuyến và khu vực quản trị. SQLite tại `instance/petshop.db` vẫn là cấu hình mặc định cho phát triển và kiểm thử; có thể dùng MySQL hoặc Microsoft SQL Server.

## Chạy trên Windows

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:PETSHOP_SECRET_KEY = "thay-bang-chuoi-ngau-nhien-dai"
$env:PETSHOP_ADMIN_PASSWORD = "mat-khau-quan-tri-moi"
$env:FLASK_DEBUG = "1"
.\.venv\Scripts\python.exe app.py
```

Mở `http://127.0.0.1:5000`. Mật khẩu quản trị ban đầu chỉ được áp dụng khi SQLite được tạo lần đầu; nếu đã có database, hãy giữ an toàn thông tin đăng nhập hiện tại. Nếu không đặt `PETSHOP_ADMIN_PASSWORD`, tài khoản cài sẵn là `admin` / `admin123` — chỉ dùng cho môi trường phát triển.

Có thể đặt `PETSHOP_DATABASE` để chọn vị trí SQLite khác. Nên đặt `PETSHOP_SECRET_KEY` ổn định trước khi triển khai để phiên đăng nhập không mất hiệu lực sau khi khởi động lại.

## Chuyển sang MySQL

Tạo database MySQL trước (ví dụ `petshop`) với mã hóa `utf8mb4`:

```sql
CREATE DATABASE petshop CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

Sau đó cấu hình kết nối bằng biến môi trường. Tài khoản MySQL cần quyền tạo/sửa bảng trong database này; không lưu mật khẩu cơ sở dữ liệu trong mã nguồn:

```powershell
$env:PETSHOP_DB_TYPE = "mysql"
$env:PETSHOP_MYSQL_HOST = "127.0.0.1"
$env:PETSHOP_MYSQL_PORT = "3306"
$env:PETSHOP_MYSQL_USER = "petshop_user"
$env:PETSHOP_MYSQL_PASSWORD = "mat-khau-mysql"
$env:PETSHOP_MYSQL_DATABASE = "petshop"
```

Khởi động ứng dụng bằng lệnh `.\.venv\Scripts\python.exe app.py`.

## Dùng Microsoft SQL Server

Ứng dụng hỗ trợ SQL Server qua ODBC Driver và Windows Authentication. Trên máy Windows, cài Microsoft ODBC Driver for SQL Server và cài dependencies:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Mặc định ứng dụng kết nối instance `VUHOANG\MSSQLSERVER01` và database `PetShopWeb`. Database này tách biệt với database cũ `PetShop` để tránh ghi đè các bảng hiện có. Tạo `PetShopWeb` trong SSMS hoặc để script di chuyển tự tạo database, rồi di chuyển dữ liệu từ SQLite và chạy ứng dụng:

```powershell
$env:PETSHOP_DB_TYPE = "sqlserver"
$env:PETSHOP_SQLSERVER = "VUHOANG\MSSQLSERVER01"
$env:PETSHOP_SQL_DATABASE = "PetShopWeb"
.\.venv\Scripts\python.exe migrate_sqlite_to_sqlserver.py
.\.venv\Scripts\python.exe app.py
```

Tài khoản Windows đang chạy ứng dụng cần quyền tạo/sửa bảng và ghi dữ liệu trên database. Script giữ nguyên ID và chuyển dữ liệu SQLite hiện có; script sẽ dừng nếu database đích đã có dữ liệu, không xóa hoặc ghi đè dữ liệu đích. Có thể đặt `PETSHOP_SQLITE_SOURCE` để chỉ định file SQLite khác. Sao lưu database nguồn trước khi di chuyển.

### Chuyển khoản ngân hàng

Ứng dụng đọc thông tin nhận tiền từ file `.env` cục bộ (file này đã được bỏ qua bởi Git): `PETSHOP_BANK_NAME`, `PETSHOP_BANK_BIN`, `PETSHOP_BANK_ACCOUNT` và `PETSHOP_BANK_ACCOUNT_NAME`. Checkout hiển thị lựa chọn xem thông tin tài khoản hoặc quét VietQR. Mã QR được tạo cục bộ; sau khi đặt đơn, mã bao gồm số tiền và nội dung chuyển khoản là tên khách (tối đa 25 byte theo chuẩn QR).

Để chuyển dữ liệu SQLite hiện có, hãy sao lưu `instance/petshop.db`, bảo đảm database MySQL đích chưa có dữ liệu, rồi chạy một lần:

```powershell
.\.venv\Scripts\python.exe migrate_sqlite_to_mysql.py
```

Mặc định công cụ chuyển dữ liệu từ `instance/petshop.db`; đặt `PETSHOP_SQLITE_SOURCE` nếu tệp SQLite ở vị trí khác. Công cụ không xóa hoặc sửa tệp nguồn và sẽ dừng nếu database đích đã có dữ liệu. Sau khi chuyển, khởi động ứng dụng như bình thường với các biến môi trường MySQL ở trên.

## Các khu vực

- Cửa hàng công khai: danh mục chó, mèo, chuột/hamster, sóc, nhím; thức ăn chia thành thức ăn cho mèo, chó, thú nhỏ và pate/thức ăn ướt; phụ kiện chia thành vòng cổ/dây dắt, giường/đệm, đồ chơi, bát/bình nước và lồng/túi vận chuyển. Hỗ trợ tìm kiếm, giỏ hàng, đặt đơn và theo dõi đơn của tài khoản khách hàng.
- Dịch vụ chăm sóc: xem bảng giá và gửi yêu cầu đặt lịch.
- Liên hệ: khách có thể gửi tin nhắn kèm số điện thoại, nhận xác nhận tự động nhắc lại nội dung; có liên kết gọi trực tiếp cho cửa hàng. Quản trị viên và nhân viên xem hộp thư, gọi lại khách và đánh dấu tin đã xử lý.
- Khách hàng: tạo tài khoản và đăng nhập để xem riêng lịch sử đơn hàng của mình; không có quyền vào trang quản trị.
- Quản trị viên: tổng quan, hàng hóa, nhập kho, đơn hàng, hồ sơ khách hàng, nhân viên, dịch vụ, lịch hẹn và báo cáo doanh thu.
- Nhân viên: xử lý đơn hàng, lịch chăm sóc và xem báo cáo; không có quyền quản lý hàng hóa, khách hàng, nhân viên hoặc dịch vụ.

Tài khoản đăng ký trên cửa hàng luôn có vai trò khách hàng. Tài khoản quản trị viên và nhân viên được tạo từ khu vực quản lý; sau đăng nhập, mỗi vai trò được chuyển tới khu vực phù hợp.

Sản phẩm và dịch vụ mẫu được tạo tự động khi database khởi tạo; các giống thú cưng và nhóm thức ăn/phụ kiện mẫu bổ sung được thêm theo cách không tạo trùng khi ứng dụng khởi động. Quản trị viên có thể phân loại loài thú cưng hoặc mục con tương ứng khi thêm/sửa sản phẩm. Sóc chỉ được kinh doanh khi có nguồn gốc và giấy tờ hợp pháp. Đơn mua sẽ giữ tồn kho ngay khi gửi; khi đơn bị hủy, số lượng được cộng trả và ghi nhận vào lịch sử kho.
Thông tin thương hiệu hiển thị mặc định là Hana Pet House, “A Little Home Full of Love”, địa chỉ 80 Xuân Phương - Bắc Từ Liêm - Hà Nội, số 0397 443 134, email vuh14110@gmail.com và giờ mở cửa 07:00–22:00 mỗi ngày. Giao diện sử dụng Be Vietnam Pro cho nội dung tiếng Việt và Manrope cho tiêu đề, với bảng màu kem ấm, olive và nâu đất. Các giá trị thương hiệu có thể ghi đè bằng biến môi trường `PETSHOP_BRAND`, `PETSHOP_SHORT_BRAND`, `PETSHOP_TAGLINE`, `PETSHOP_ADDRESS`, `PETSHOP_PHONE`, `PETSHOP_PHONE_DISPLAY`, `PETSHOP_EMAIL` và `PETSHOP_HOURS`.

## Hình ảnh sản phẩm

Ảnh giao diện được lưu cục bộ trong `static/images/` để tránh phụ thuộc vào dịch vụ lưu trữ bên ngoài. Ảnh chó, mèo và chăm sóc được lấy từ Pexels (ảnh 1805164, 320014 và 6816866; [giấy phép Pexels](https://www.pexels.com/license/)). Ảnh hai mèo ăn thức ăn ướt là [2024-02-04 Callie and Holiday eat wet cat food](https://commons.wikimedia.org/wiki/File:2024-02-04_Callie_and_Holiday_eat_wet_cat_food.png), Kitten Academy, CC BY 3.0. Ảnh hạt thức ăn mèo là [Dry cat food 02](https://commons.wikimedia.org/wiki/File:Dry_cat_food_02.jpg), Anne Jea., CC BY-SA 4.0. Ảnh bát ăn chậm là ảnh CC0 từ Wikimedia Commons ([bát ăn](https://commons.wikimedia.org/wiki/File:Blue_Slow_Feeder_Dog_Bowl_with_Raised_Studs_and_Ridges.jpg)). Ảnh vòng cổ chó được đeo trên thú cưng là [Doberman with collar.JPG](https://commons.wikimedia.org/wiki/File:Doberman_with_collar.JPG), của CaliforniaCat0001 theo giấy phép CC BY-SA 4.0. Ảnh giường ngủ là [Dog sleeping on dog bed](https://commons.wikimedia.org/wiki/File:Dog_sleeping_on_dog_bed.jpg), theo giấy phép CC BY-SA 4.0. Hình hamster, sóc, nhím và các phụ kiện mới (đồ chơi, bát, túi vận chuyển, dây dắt, đệm, trụ cào) là minh họa vector SVG tự tạo, không phải ảnh chụp. Pexels không bắt buộc ghi công; ảnh CC0 được dùng theo điều khoản CC0.

Ảnh sản phẩm có thể nhập trong trang quản trị bằng đường dẫn `/static/images/ten-anh.jpg` hoặc URL HTTPS. Sản phẩm cũ chưa có ảnh sẽ tự dùng ảnh mặc định theo loại; mặt hàng mèo được nhận diện theo tên có từ “mèo”.

## Lưu ý dữ liệu

Phần giao diện desktop cũ vẫn dùng kết nối SQL Server qua `get_connection()` trong `db.py`; có thể cấu hình bằng `PETSHOP_SQL_DRIVER`, `PETSHOP_SQLSERVER` và `PETSHOP_SQL_DATABASE`.

Thanh toán trực tuyến và tính phí vận chuyển chưa được tích hợp; cửa hàng xác nhận các thông tin này với khách hàng khi xử lý đơn.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
