# Project Agent Instructions

1. Bắt đầu từ yêu cầu của người dùng và [context index](.apef/context-index.md). Kiểm tra hướng dẫn trong thư mục đang sửa, repo root, branch, base commit và thay đổi cần bảo toàn.
2. Dùng [project profile](.apef/project.json) để tìm scope, owner và gate. Đối chiếu [version lock](.apef/lock.json) với bản pin đã xác minh. Đọc tài liệu theo nhu cầu của task.
3. Ghi task contract và evidence tại [task records](.apef/tasks/README.md). Chạy test phù hợp trên môi trường thật. Dùng [knowledge](.apef/knowledge/README.md) theo bằng chứng và phạm vi áp dụng.
4. Giữ quyền trong task. Xác nhận riêng trước thao tác rủi ro cao, publish hoặc merge. Báo kiểm tra chưa chạy và phần còn dở khi bàn giao.
