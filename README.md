# Codex Usage Dashboard

Ứng dụng Windows theo dõi hạn mức Codex theo từng tài khoản. Dashboard hiển thị phần trăm còn lại của kỳ 5 giờ và kỳ tuần, cùng thời gian đến lần reset.

## Cài đặt v1.0.2 trên Windows x64

1. Cài .NET 8 Desktop Runtime (x64), Microsoft Edge WebView2 Runtime, Python 3 có Tcl/Tk và Codex. Bạn cần xác định vị trí của hai tệp `pythonw.exe` và `codex.exe` từ bản cài tin cậy trên máy mới.
2. Tải [ZIP và SHA256SUMS.txt từ release v1.0.2](https://github.com/tth-d2t/Codex-Usage-Dashboard/releases/tag/v1.0.2). Chạy `Get-FileHash .\CodexUsageDashboard-1.0.2.zip -Algorithm SHA256` và đối chiếu với `SHA256SUMS.txt`.
3. Giải nén toàn bộ ZIP. Trong thư mục chứa `Run Dashboard.cmd`, sao chép `executables.example.json` thành `executables.local.json`. Điền đường dẫn tuyệt đối đến hai tệp trên máy mới. Trong JSON, dùng dấu `/` như ví dụ hoặc ghi hai dấu gạch chéo ngược cho mỗi dấu gạch chéo ngược trong đường dẫn.
4. Chạy `Run Dashboard.cmd`. Đăng nhập các profile cần theo dõi. Gói ZIP không chứa danh mục tài khoản hoặc thông tin đăng nhập từ PC01. Nếu Codex hoặc Python đổi vị trí sau khi cập nhật, sửa lại `executables.local.json`.

Bản 1.0.1 xác thực thư mục profile trước khi sử dụng, giới hạn nguồn và lệnh của WebView2, đồng thời chạy chương trình từ đường dẫn tuyệt đối đã cấu hình. Cửa sổ nổi chỉ được gửi tín hiệu sẵn sàng.

## Sử dụng

- Để chuyển tài khoản Codex Desktop, chọn profile trong Dashboard và bấm **Chuyển tài khoản Desktop**. Sau khi lượt đang chạy kết thúc, dùng menu tài khoản trong Codex Desktop để đăng nhập tài khoản đích. Quay lại Dashboard và bấm **Kiểm tra tài khoản Desktop** để đối chiếu phiên đăng nhập cục bộ, rồi mở lại chat trong Desktop.
- Ca thử trên PC01 đã xác nhận đọc được usage của hai profile keyring và phân biệt profile đang đăng nhập với profile khác. Việc tiếp tục cùng chat và ghi nhận usage sau khi chuyển chưa được xác nhận.

- Chọn một tài khoản để xem hạn mức. Dùng **Thêm user**, **Đổi tên** hoặc **Gỡ user** để quản lý danh sách dùng chung với Revit Bot. Chọn **Đăng nhập** nếu profile mới hoặc phiên đăng nhập đã hết hạn.
- Tài khoản đang xem được đọc ngay khi chọn và đọc dự phòng mỗi 60 giây. Các tài khoản còn lại được đọc mỗi 5 phút. Dashboard cũng cập nhật khi nhận sự kiện hạn mức từ Codex. Bấm **Làm mới tất cả** để đọc lại ngay. Bấm tiêu đề sắp xếp để đổi thứ tự. **Chọn còn nhiều** chọn profile trong dashboard.
- Bấm **Thu nhỏ** để hiện biểu tượng não nổi trên desktop. Bên trái là kỳ 5 giờ, bên phải là kỳ tuần. Số trên mỗi bên là phần trăm còn lại. Thời gian bên cạnh đếm đến lần reset. Giữ và kéo chuột trái để di chuyển, nhấp đúp để mở lại dashboard.

## Build từ mã nguồn

Trên Windows với .NET 8 SDK và các thành phần chạy ở trên, tạo `executables.local.json` theo bước 3 ở trên. Sau đó mở PowerShell tại thư mục gốc và chạy:

```powershell
dotnet build .\AccountBridge\AccountBridge.csproj -c Release
dotnet publish .\WebDashboard\WebDashboard.csproj -c Release --no-self-contained -o .\WebDashboard\bin\Stable\net8.0-windows
& '.\Run Dashboard.cmd'
```

WebDashboard dùng WPF và WebView2 cho giao diện. Hai tệp Python ở thư mục gốc xử lý profile và usage. AccountBridge truy cập danh mục tài khoản cục bộ. Biểu tượng ứng dụng sử dụng [Lucide Brain](https://lucide.dev/icons/brain), kèm [giấy phép](WebDashboard/assets/Lucide-LICENSE.txt).
