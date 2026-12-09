# Codex Usage Dashboard

Ứng dụng Windows theo dõi hạn mức Codex theo từng tài khoản. Dashboard hiển thị phần trăm còn lại của kỳ 5 giờ và kỳ tuần, cùng thời gian đến lần reset.

## Cài đặt v1.0.0 trên Windows x64

1. Cài .NET 8 Desktop Runtime (x64), Microsoft Edge WebView2 Runtime và Python 3 với Tcl/Tk. Thêm Python và Codex CLI vào PATH để ứng dụng gọi được `pythonw.exe` và `codex`. Có thể kiểm tra trong PowerShell bằng `where.exe pythonw`, `where.exe codex` và `dotnet --list-runtimes` (cần thấy Microsoft.WindowsDesktop.App 8.x).
2. Tải [ZIP và SHA256SUMS.txt từ release v1.0.0](https://github.com/tth-d2t/Codex-Usage-Dashboard/releases/tag/v1.0.0). Trong thư mục tải xuống, chạy `Get-FileHash .\CodexUsageDashboard-1.0.0.zip -Algorithm SHA256`. Đối chiếu với SHA256SUMS.txt trước khi giải nén.
3. Giải nén **toàn bộ** ZIP vào một thư mục và chạy **Run Dashboard.cmd** tại đó. Ứng dụng dùng các thư mục con để tìm backend và AccountBridge.

## Sử dụng

- Chọn một tài khoản để xem hạn mức. Dùng **Thêm user**, **Đổi tên** hoặc **Gỡ user** để quản lý danh sách dùng chung với Revit Bot. Chọn **Đăng nhập** nếu profile mới hoặc phiên đăng nhập đã hết hạn.
- Hạn mức tự cập nhật mỗi 5 phút. Bấm **Làm mới tất cả** để đọc lại ngay. Bấm tiêu đề sắp xếp để đổi thứ tự. **Chọn còn nhiều** chọn profile trong dashboard.
- Bấm **Thu nhỏ** để hiện biểu tượng não nổi trên desktop. Bên trái là kỳ 5 giờ, bên phải là kỳ tuần. Số trên mỗi bên là phần trăm còn lại. Thời gian bên cạnh đếm đến lần reset. Giữ và kéo chuột trái để di chuyển, nhấp đúp để mở lại dashboard.

## Build từ mã nguồn

Trên Windows với .NET 8 SDK và các thành phần chạy ở trên, mở PowerShell tại thư mục gốc của repo rồi chạy:

```powershell
dotnet build .\AccountBridge\AccountBridge.csproj -c Release
dotnet publish .\WebDashboard\WebDashboard.csproj -c Release --no-self-contained -o .\WebDashboard\bin\Stable\net8.0-windows
& '.\Run Dashboard.cmd'
```

WebDashboard dùng WPF và WebView2 cho giao diện. Hai tệp Python ở thư mục gốc xử lý profile và usage. AccountBridge truy cập danh mục tài khoản cục bộ. Biểu tượng ứng dụng sử dụng [Lucide Brain](https://lucide.dev/icons/brain), kèm [giấy phép](WebDashboard/assets/Lucide-LICENSE.txt).

### Cấu hình đường dẫn khi build từ nhánh main

Trước khi chạy launcher, tạo tệp `executables.local.json` ở thư mục gốc của checkout. Điền đường dẫn tuyệt đối tới bản Python và Codex tin cậy trên máy. Khi Codex Desktop cập nhật và đường dẫn thay đổi, cập nhật tệp này.

```json
{
  "pythonw": "C:/path/to/Python/pythonw.exe",
  "codex": "C:/path/to/Codex/codex.exe"
}
```

Bản sửa bảo mật nằm trên nhánh main. Gói ZIP v1.0.0 được phát hành trước bản sửa này.
