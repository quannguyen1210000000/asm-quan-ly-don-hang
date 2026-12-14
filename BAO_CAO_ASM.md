# BÁO CÁO ASSIGNMENT: XÂY DỰNG TRANG WEB QUẢN LÝ VÀ PHÂN LOẠI ĐƠN HÀNG TỰ ĐỘNG

| Thông tin bài làm | Chi tiết |
| :--- | :--- |
| Môn học | Phát triển ứng dụng AI với Python |
| Tên đề tài | Trang web Quản lý và Phân loại Đơn hàng (ASM Giai đoạn 2) |
| Sinh viên thực hiện | ................................................................ |
| Mã số sinh viên | ................................................................ |
| Lớp | ................................................................ |
| Giảng viên hướng dẫn | ................................................................ |
| Đường dẫn trang web | https://quan-ly-don-hang-asm.onrender.com |
| Tài khoản dùng thử | Tên đăng nhập: `admin` \| Mật khẩu: `admin123` |
| Mã nguồn GitHub | https://github.com/quannguyen1210000000/asm-quan-ly-don-hang |

---

## 1. Giới thiệu bài làm

Ở các cửa hàng bán thiết bị máy tính và đồ văn phòng, mỗi ngày thường có rất nhiều đơn hàng gửi về với đủ kiểu ghi chú khác nhau. Có khách cần giao ngay trong ngày vì sắp có sự kiện hoặc là khách quen lâu năm, có khách chỉ đặt theo lịch bình thường, còn có khách muốn gom hàng cuối tháng giao cho đỡ tốn phí giao hàng.

Nếu nhân viên phải ngồi đọc từng dòng tin nhắn để tự chia đơn nào làm trước, đơn nào làm sau thì rất mất thời gian và dễ bị sót đơn gấp. Ngoài ra, cửa hàng còn cần theo dõi xem khách nào mua nhiều, món hàng nào trong kho sắp hết để nhập thêm, và ghi lại các email đã gửi báo khách.

Vì vậy, bài Assignment này xây dựng một **trang web quản lý đơn hàng** có đầy đủ các màn hình làm việc cơ bản, kèm theo một **bộ phận tự đoán mức độ ưu tiên của đơn hàng** dựa trên nội dung khách viết, và đưa toàn bộ trang web lẫn dữ liệu lên mạng để mở ở đâu cũng dùng được.

---

## 2. Trang web được chia làm những phần nào?

Để dễ hình dung, trang web hoạt động giống như một cửa hàng có 3 bộ phận phối hợp với nhau:

- **Phần màn hình bên ngoài (HTML, CSS, JavaScript):** Là giao diện nền tối mà người dùng nhìn thấy trên trình duyệt để đăng nhập, bấm nút, xem bảng số liệu và biểu đồ.
- **Phần xử lý ở giữa (Python - FastAPI):** Đóng vai trò như người quản lý nhận yêu cầu khi bạn bấm nút (như thêm đơn, lọc đơn, nhập kho, hỏi trợ lý, dự đoán mức ưu tiên), sau đó xử lý và gửi kết quả trả lại lên màn hình.
- **Phần lưu dữ liệu (PostgreSQL):** Giống như một tủ hồ sơ điện tử chứa 4 cuốn sổ (tài khoản, đơn hàng, sản phẩm/kho, lịch sử email). Khi chạy trên máy cá nhân có thể mở xem bằng phần mềm **pgAdmin 4**, còn khi đưa lên mạng thì lưu trên máy chủ của **Render**.

### Danh sách các file chính trong thư mục `ASM/`

| Tên file | Công dụng chính (giải thích đơn giản) |
| :--- | :--- |
| `main.py` | File chạy chính của trang web, xử lý tất cả nút bấm và đường dẫn dữ liệu. |
| `database.py` | Chứa đường dẫn kết nối tới nơi lưu dữ liệu (tự hiểu khi chạy máy cá nhân hay chạy trên mạng). |
| `models.py` | Khai báo 4 bảng dữ liệu cần lưu: người dùng, đơn hàng, sản phẩm và lịch sử email. |
| `schemas.py` | Kiểm tra thông tin người dùng nhập vào (ví dụ: không cho bỏ trống tên, mật khẩu phải từ 6 ký tự). |
| `security.py` | Mã hóa mật khẩu cho an toàn, tạo phiên đăng nhập, tạo mã 6 số lấy lại mật khẩu và ghi nhật ký. |
| `ml_model.py` | Chứa mô hình duy nhất (Model 1) dùng để học từ file đơn hàng cũ, đoán mức ưu tiên và đưa ra gợi ý xử lý. |
| `models/priority_model.pkl` | File lưu lại kết quả sau khi máy đã học xong, để lần sau mở web là dùng ngay. |
| `orders_dataset.csv` | File bảng dữ liệu mẫu (giống Excel) gồm 1.230 đơn hàng dùng để nạp dữ liệu và dạy máy học. |
| `templates/index.html` | Khung giao diện các màn hình trên trang web. |
| `static/style.css` | Chỉnh màu nền tối, khung bảng, chữ và bố cục cho dễ nhìn. |
| `static/app.js` | Xử lý các thao tác bấm nút, gọi dữ liệu từ máy chủ và vẽ biểu đồ trên màn hình. |
| `render.yaml` | File cấu hình để trang Render tự động tạo cả trang web và nơi lưu dữ liệu online. |

---

## 3. Dữ liệu được lưu trữ như thế nào?

Toàn bộ dữ liệu của trang web được lưu thành **4 bảng** riêng biệt trong PostgreSQL để dễ quản lý và không bị lẫn lộn:

| Tên bảng | Lưu thông tin gì? | Các cột chính |
| :--- | :--- | :--- |
| `users` (Tài khoản) | Lưu tài khoản người dùng để đăng nhập và lấy lại mật khẩu. | Mã người dùng, tên đăng nhập, email, họ tên, mật khẩu đã mã hóa, mã OTP 6 số và giờ hết hạn. |
| `orders` (Đơn hàng) | Lưu toàn bộ danh sách đơn đặt hàng của cửa hàng. | Mã đơn, tên khách hàng, mô tả sản phẩm và ghi chú giao hàng, mức ưu tiên (`High` / `Medium` / `Low`), trạng thái, ngày tạo. |
| `products` (Sản phẩm & Kho) | Lưu danh mục hàng hóa và số lượng còn lại trong kho. | Mã SKU (`SP001`...), tên sản phẩm, danh mục, giá bán, số lượng tồn kho, mức báo sắp hết hàng. |
| `email_history` (Lịch sử email) | Lưu lại các email thông báo đơn hàng đã gửi cho khách. | Mã email, mã đơn liên quan, tên và email người nhận, tiêu đề, nội dung, trạng thái (`Đã gửi` / `Nháp`), thời gian. |

Khi mở trang web lần đầu trên một cơ sở dữ liệu trống, hệ thống sẽ **tự động tạo sẵn 4 bảng trên**, tạo sẵn tài khoản mẫu **`admin` / `admin123`**, nạp sẵn **1.230 đơn hàng**, **18 sản phẩm** và **8 email mẫu** để có dữ liệu xem và dùng ngay.

---

## 4. Các chức năng chính của trang web

Trang web được thiết kế với **giao diện nền tối đơn giản**, thanh chọn mục nằm ở bên trái và phần hiển thị chính ở bên phải. Trước khi vào bên trong, người dùng cần đi qua màn hình đăng nhập.

### 4.1. Đăng nhập, Đăng ký và Quên mật khẩu

- **Đăng nhập:** Nhập tên đăng nhập (hoặc email) và mật khẩu. Có sẵn nút **Điền nhanh** để nhập tài khoản mẫu **`admin` / `admin123`** cho tiện kiểm tra. Mật khẩu được mã hóa trước khi lưu chứ không lưu chữ gốc.
- **Đăng ký:** Người dùng mới có thể tự tạo tài khoản riêng (họ tên, tên đăng nhập, email, mật khẩu từ 6 ký tự trở lên).
- **Quên mật khẩu:** Thực hiện theo 2 bước rõ ràng:
  1. Nhập tên đăng nhập hoặc email để hệ thống tạo một mã xác nhận gồm **6 chữ số** (có hạn dùng 10 phút; hiện hiển thị ngay trên màn hình ở chế độ dùng thử để kiểm tra dễ dàng).
  2. Nhập mã 6 số đó cùng mật khẩu mới để đổi lại mật khẩu.

### 4.2. Nhóm chức năng Không gian làm việc (5 mục)

1. **Tổng quan:** Hiển thị 5 ô số liệu chính (tổng đơn, đơn ưu tiên Cao, Trung bình, Thấp, tỷ lệ hoàn thành), bảng **Top 5 khách hàng** đặt nhiều nhất và **3 biểu đồ** trực quan: biểu đồ tròn tỷ lệ mức ưu tiên, biểu đồ cột số đơn theo trạng thái và biểu đồ đường theo dõi lượng đơn lên xuống từng tháng.
2. **Đơn hàng:** Xem danh sách có phân trang, tìm kiếm theo mã đơn / tên khách / mô tả, lọc kết hợp theo mức ưu tiên, trạng thái và khoảng ngày tạo, sắp xếp theo 6 kiểu. Người dùng có thể thêm mới, sửa, xóa đơn hoặc bấm **Xem** để xem chi tiết kèm gợi ý xử lý. Khi thêm đơn mới, mặc định chọn **Tự động (Model 1)** để hệ thống tự đoán mức ưu tiên.
3. **Khách hàng:** Tự động gom nhóm các khách hàng từ danh sách đơn, tự phân thành 3 nhóm (**VIP**, **Doanh nghiệp**, **Khách lẻ**), đếm tổng số đơn và số đơn gấp của từng người. Bấm **Xem đơn** ở dòng khách nào sẽ mở ngay toàn bộ đơn hàng của khách đó.
4. **Sản phẩm:** Quản lý danh mục 18 sản phẩm thiết bị văn phòng và máy tính (mã SKU, tên, danh mục, giá bán, số đơn đã đặt, tồn kho). Hỗ trợ tìm kiếm, lọc theo danh mục hoặc tình trạng còn/hết hàng, thêm mới, sửa và xóa sản phẩm.
5. **Kho hàng:** Theo dõi nhanh tổng số lượng hàng tồn, tổng giá trị hàng tồn, số mã sắp hết và đã hết hàng. Mỗi dòng có sẵn nút **+10 Nhập**, **+1** và **-1 Xuất** để cập nhật số lượng kho trực tiếp vào cơ sở dữ liệu (không cho xuất quá số lượng đang có).

### 4.3. Nhóm chức năng Trợ lý AI (4 mục - chỉ dùng 1 mô hình duy nhất)

6. **Trợ lý kinh doanh:** Có khung hỏi - đáp cùng 6 nút câu hỏi gợi ý sẵn (tình hình chung, đơn gấp High đang chờ, cảnh báo kho sắp hết, top khách hàng VIP, sản phẩm bán chạy, độ chính xác mô hình). Trợ lý đọc trực tiếp số liệu thật trong cơ sở dữ liệu để trả lời chính xác ngay lập tức.
7. **Dự đoán ưu tiên:** Nhập tên khách hàng và nội dung mô tả đơn bất kỳ (hoặc bấm 3 nút dữ liệu mẫu), bấm **Dự đoán ngay**. Hệ thống sẽ báo mức ưu tiên dự đoán (**High / Medium / Low**), tỷ lệ phần trăm chắc chắn của cả 3 mức, những từ khóa khiến máy quyết định như vậy, đánh giá độ rõ ràng của mô tả và danh sách gợi ý cách xử lý. Có nút tạo thẳng đơn hàng từ kết quả đó.
8. **Đánh giá mô hình:** Xem đầy đủ điểm số kiểm tra thực tế của Model 1 (độ chính xác tổng, điểm F1, chi tiết từng mức ưu tiên và bảng so sánh đoán đúng / đoán nhầm). Có nút **Huấn luyện lại Model 1** để máy học lại từ dữ liệu mới nhất đang có trong cơ sở dữ liệu.
9. **Lịch sử email:** Tự động tạo và lưu sẵn email thông báo xác nhận mỗi khi có đơn hàng mới ở mức **High**. Ngoài ra nhân viên có thể tự soạn email thông báo mới, lưu ở trạng thái **Đã gửi** hoặc **Nháp**, tìm kiếm, bấm xem toàn bộ nội dung hoặc xóa bản ghi cũ.

---

## 5. Dữ liệu mẫu và cách máy tự phân loại đơn hàng

### 5.1. Dữ liệu mẫu gần giống thực tế (`orders_dataset.csv`)

Thay vì để dữ liệu đẹp hoàn hảo và chia đều nhau, file `orders_dataset.csv` (1.230 đơn hàng) được xây dựng gần với dữ liệu thực tế của cửa hàng hơn:

- **Số lượng giữa các nhóm không đồng đều:** Mức **Medium** nhiều nhất (657 đơn, chiếm 53,4%), tiếp đến là **Low** (378 đơn, 30,7%), còn đơn gấp **High** ít hơn (195 đơn, 15,9%). Trạng thái đơn cũng phân bố tự nhiên: `Completed` (557), `Processing` (303), `Pending` (241), `Cancelled` (129).
- **Có sẵn dữ liệu chưa sạch để xử lý:** Trong file có 36 dòng bị thiếu tên khách hàng, 23 dòng mô tả bị trống hoặc chỉ ghi dấu chấm hỏi, nhiều dòng viết hoa thường lộn xộn (như `HIGH`, `medium`, `Med`), thừa khoảng trắng, viết tắt không dấu (`ko gap`, `giao gappp`, `sl 5 cai`) và một phần mô tả mơ hồ.

Trước khi đưa vào cơ sở dữ liệu và dạy máy học, chương trình tự động làm sạch: cắt bỏ khoảng trắng thừa, gom tên nhãn về đúng 3 mức chuẩn (`High`, `Medium`, `Low`), bỏ dấu tiếng Việt khi phân tích chữ để dù khách gõ có dấu hay không dấu máy đều hiểu giống nhau, và loại bỏ những dòng quá ngắn hoặc rỗng khi cho máy học.

### 5.2. Cách hoạt động và kết quả kiểm tra của Model 1

Bài làm chỉ dùng **duy nhất 1 mô hình phân loại (Model 1)** gọn nhẹ, chạy thẳng bằng Python mà không cần cài thư viện nặng. Cách máy học rất dễ hiểu:

- Máy tách nội dung ghi chú thành từng từ và cụm 2 từ đứng cạnh nhau (ví dụ: *giao ngay*, *ko gap*, *cuoi thang*, *goi truoc*, *khach vip*).
- Sau khi lọc sạch, còn **1.192 đơn hợp lệ**. Chương trình chia ngẫu nhiên **80% (955 đơn)** để máy học trước, và giấu riêng **20% (237 đơn)** để đem ra kiểm tra xem máy tự đoán đúng được bao nhiêu phần trăm.

| Mức độ ưu tiên | Số đơn kiểm thử | Đoán trúng khi báo nhãn (Precision) | Tìm đúng trong thực tế (Recall) | Điểm cân bằng (F1) |
| :--- | :---: | :---: | :---: | :---: |
| High (Ưu tiên cao) | 38 đơn | 85,37% | 92,11% | 88,61% |
| Medium (Trung bình) | 126 đơn | 88,06% | 93,65% | 90,77% |
| Low (Ưu tiên thấp) | 73 đơn | 90,32% | 76,71% | 82,96% |
| **Tổng chung toàn bộ mô hình** | **237 đơn** | **Accuracy: 88,19%** | **Macro F1: 87,45%** | **Đạt yêu cầu tốt** |

**Ý nghĩa con số 88,19%:** Trung bình cứ 100 đơn hàng mới gửi về, máy tự đoán đúng mức ưu tiên khoảng **88 đơn**. Khoảng 12 đơn còn lại bị nhầm chủ yếu là những đơn khách viết quá ngắn hoặc mơ hồ (như chỉ ghi tên sản phẩm mà không ghi khi nào cần giao). Với những đơn máy không chắc chắn, màn hình sẽ hiện cảnh báo để nhân viên kiểm tra lại với khách.

---

## 6. Đưa trang web và dữ liệu lên mạng (Online)

Nếu chỉ chạy web và lưu dữ liệu trên máy tính cá nhân thì khi tắt máy, người khác sẽ không thể truy cập được. Vì vậy toàn bộ dự án đã được đưa lên mạng qua 2 bước:

1. **Lưu mã nguồn lên GitHub:** Đẩy toàn bộ code trong thư mục `ASM` (không đẩy file mật khẩu `.env`) lên kho GitHub tại: https://github.com/quannguyen1210000000/asm-quan-ly-don-hang.
2. **Chạy web và dữ liệu trên Render:** Dùng file `render.yaml` để nền tảng Render tự động tạo đồng thời 1 máy chủ chạy trang web và 1 cơ sở dữ liệu **PostgreSQL online** riêng (tên `asm-orders-db`), tự động nối hai phần với nhau. Nhờ đó toàn bộ đơn hàng, sản phẩm, kho hàng, tài khoản và lịch sử email đều được lưu online 24/7.

### Các đường dẫn đang hoạt động thực tế

| Mục | Đường dẫn truy cập |
| :--- | :--- |
| Trang web chính | https://quan-ly-don-hang-asm.onrender.com |
| Trang thử nghiệm API (Swagger) | https://quan-ly-don-hang-asm.onrender.com/docs |
| Kiểm tra tình trạng hệ thống | https://quan-ly-don-hang-asm.onrender.com/health |
| Kho mã nguồn GitHub | https://github.com/quannguyen1210000000/asm-quan-ly-don-hang |

**Cách chạy lại trên máy cá nhân (với pgAdmin 4):** Mở pgAdmin 4 tạo cơ sở dữ liệu tên `fastapi_db`, cập nhật mật khẩu trong file `ASM/.env`, sau đó mở cửa sổ lệnh trong thư mục `ASM` và chạy lệnh:

```powershell
uvicorn main:app --reload
```

Rồi mở trình duyệt tại địa chỉ `http://127.0.0.1:8000`.

---

## 7. Kết luận, hạn chế và hướng phát triển

### 7.1. Kết quả đã làm được

- Hoàn thiện đầy đủ trang web quản lý đơn hàng giao diện nền tối gọn gàng, dễ sử dụng trên cả máy tính lẫn điện thoại.
- Có đủ đăng nhập, đăng ký, quên mật khẩu bằng mã OTP 6 số, lọc đơn nhiều điều kiện, thống kê 3 biểu đồ và thêm đủ các mục Khách hàng, Sản phẩm, Kho hàng, Trợ lý kinh doanh và Lịch sử email.
- Tích hợp thành công mô hình dự đoán mức ưu tiên (Model 1) đạt độ chính xác **88,19%**, có giải thích từ khóa, đánh giá độ tin cậy và gợi ý cách xử lý cho nhân viên.
- Đưa thành công cả trang web và cơ sở dữ liệu PostgreSQL lên mạng hoạt động ổn định trên Render.

### 7.2. Một số hạn chế còn tồn tại

- Do dùng gói miễn phí của Render nên khi không có người vào khoảng 15 phút, trang web sẽ tạm nghỉ; lần mở lại đầu tiên cần chờ khoảng 30 đến 50 giây để khởi động lại.
- Chức năng quên mật khẩu và lịch sử email hiện đang hoạt động ở chế độ lưu trực tiếp trong hệ thống và hiện mã OTP trên màn hình để dễ kiểm thử, chưa gắn với hộp thư Gmail gửi ra bên ngoài.
- Các câu hỏi của Trợ lý kinh doanh trả lời theo nhóm chủ đề và từ khóa đã lập trình sẵn dựa trên số liệu thật, chưa trả lời được những câu hỏi quá phức tạp ngoài phạm vi bán hàng.

### 7.3. Hướng phát triển thêm trong tương lai

- Kết nối thêm dịch vụ gửi email thật (SMTP) để gửi mã OTP và email xác nhận đơn hàng thẳng tới hộp thư của khách.
- Bổ sung nút xuất danh sách đơn hàng và báo cáo tồn kho ra file Excel để kế toán dễ tổng hợp cuối tháng.
- Phân quyền chi tiết hơn giữa quản trị viên và nhân viên bán hàng/kho.
