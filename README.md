# Tracking App

App ghi lại thời gian dùng máy tính trên Windows, để cuối ngày xem lại đã dùng app nào, bao lâu và dùng vào việc gì.

Nhiều khi mở máy ra định làm việc nhưng rồi lại đọc báo, xem YouTube, lướt Facebook lúc nào không hay. Mà nếu chỉ biết hôm nay mở Chrome 3 tiếng thì cũng chưa nói lên được gì, vì Chrome vừa để học vừa để xem phim. Vậy nên app tách tiếp thời gian của trình duyệt theo từng trang web, sau đó xếp vào ba nhóm là làm việc & học tập, giải trí và mạng xã hội. Lúc chia đôi màn hình thì chỉ cửa sổ đang được chọn mới tính giờ.



## Cách dùng

Mở `TrackingApp-Python.exe` rồi bấm Bắt đầu. App có thể chạy ngầm nhằm phục vụ việc bạn có thể tắt nó đi và tập trung vào việc làm công việc của mình

Trang Monitoring để xem từng ngày, bấm vào Chrome hay Edge sẽ ra các trang web đã mở. Trang Thống kê thì gộp 7 ngày gần nhất, xem theo app hoặc theo mục đích đều được. Sáng thứ Hai hằng tuần app cũng gửi một thông báo tổng kết.

App nào hay làm mất tập trung thì có thể đặt giới hạn cho nó. Ví dụ cho một game 60 phút mỗi ngày, khi còn 15, 10 và 5 phút sẽ có thông báo nhắc, hết giờ là game bị đóng luôn. Hãy đảm bảo rằng, tự lưu lại tiến độ của app đó ví dụ như đang chơi các thể loại game offline cần lưu tiến trình vì việc ngắt là ngắt tiến trình trực tiếp, mất hẳn luôn chứ không phải là ngắt như bình thường mà bạn sử dụng



## Extension cho trình duyệt

Không cài cũng được, vì app đọc tên trang web từ thanh địa chỉ. Tuy nhiên cách này không thấy được các tab ẩn, nếu cần thì cài thêm extension cho Chrome, Edge hoặc Brave:

1. Vào trang quản lý extension, bật Developer mode, bấm Load unpacked rồi chọn thư mục `browser-extension`.
2. Bấm Sao chép mã trong Cài đặt của app, sau đó dán vào extension.

## Chạy từ source

Cần Python 3.12 bản 64-bit.

```powershell
pip install -r requirements.txt
python src/app.py
```

Chạy test bằng `python -m unittest discover -s tests`, còn build lại file exe thì chạy `build.cmd`.

Trong `src`, phần thu thập số liệu và phân loại nằm ở `backend`, giao diện Tkinter nằm ở `frontend`, còn `runtime` lo việc chạy dưới khay. Câu hỏi gửi cho TypeSafe nằm trong [typesafe_client.py](src/backend/typesafe_client.py), sửa xong nhớ tăng `PROMPT_VERSION`, nếu không app vẫn lấy kết quả cũ.

## Chưa làm được

App mới chặn được cả trình duyệt chứ chưa chặn riêng từng trang web. Những app chạy quyền admin thì có thể không đóng được, trừ khi Tracking App cũng chạy quyền admin. Ngoài ra app chưa tự bật cùng Windows, mỗi lần khởi động máy phải tự mở.
