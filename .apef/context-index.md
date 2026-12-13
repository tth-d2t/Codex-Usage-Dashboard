# Project Context Index

Ghi nguồn trong repository, commit hoặc revision kiểm chứng, trạng thái và ngày review. Thêm tài liệu kiến trúc, yêu cầu, decision, test và policy thực tế khi có. Tải các mục liên quan đến task.

| Chủ đề | Nguồn | Cần xác minh khi áp dụng |
|---|---|---|
| Scope và chỉ dẫn | [Project agent instructions](../AGENTS.md) | Luồng hướng dẫn áp dụng cho thư mục sẽ sửa. |
| Mục tiêu và môi trường | [Project README](../README.md) | Yêu cầu hiện hành, toolchain và command đã kiểm tra. Thay bằng nguồn dự án tương ứng nếu cần. |
| Profile và gate | [Project profile](project.json) | Owner, scope và danh sách ID gate theo task. |
| Định nghĩa gate, risk và workflow | `7abc0453d2d1915d91a9694f539a8ab85b607380:harness/gates/QUALITY_GATES.md`, `7abc0453d2d1915d91a9694f539a8ab85b607380:harness/policies/TASK_RISK_POLICY.md`, `7abc0453d2d1915d91a9694f539a8ab85b607380:harness/workflows/TASK_WORKFLOW.md` | Điền nguồn áp dụng cho Quality Gates, Risk Policy và Task Workflow khi cài mẫu. Xác minh quyền đọc trên executor hiện tại. |
| Phiên bản APEF | [Version lock](lock.json) | Commit nguồn đã review, profile và managed files hiện hành. Với revision thử nghiệm, ghi trạng thái và tham chiếu phê duyệt. |
| Knowledge | [Knowledge records](knowledge/README.md) | Evidence, trạng thái review, version và điều kiện áp dụng. |
| Task và resume | [Task records](tasks/README.md) | Checkpoint, phần còn dở và gate đã chạy. |

Khi thiếu nguồn, ghi mục cần làm rõ và ảnh hưởng đến task. Nếu nguồn hoặc revision thay đổi, cập nhật link và review kết luận liên quan trước khi tái sử dụng. Giữ credentials và machine profile ngoài context versioned.

## Core Revision

APEF `1.0.0` tại Git commit `7abc0453d2d1915d91a9694f539a8ab85b607380`. Tag và [GitHub Release v1.0.0](https://github.com/tth-d2t/AI-Project-Engineering-Framework/releases/tag/v1.0.0) xác nhận bản Stable. Chủ dự án duyệt áp dụng pin này cho Dashboard v1.0.2 trên nhánh riêng. [Issue theo dõi](https://github.com/tth-d2t/AI-Project-Engineering-Framework/issues/22).
