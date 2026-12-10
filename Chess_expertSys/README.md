# Chess Expert

Chương trình cờ vua dạng CLI kết hợp **luật chiến lược mờ viết tay** và **Monte Carlo Tree Search (MCTS)**. Chương trình không huấn luyện và không cần dữ liệu. Thư viện `python-chess` chỉ xử lý luật cờ, nước hợp lệ, FEN và trạng thái kết thúc.

## Cài đặt

Yêu cầu Python 3.10 trở lên.

```bash
python -m venv .venv
source .venv/bin/activate        # macOS/Linux
# .venv\Scripts\activate       # Windows PowerShell
python -m pip install -r requirements.txt
```

## Đề xuất nước đi

```bash
python -m chess_expert.cli
python -m chess_expert.cli --simulations 1500 --rollout-depth 14 --seed 7
python -m chess_expert.cli --fen 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'
```

FEN có thể là thế của Trắng hoặc Đen; hệ thống tự đọc bên tới lượt. `--time 3` đặt giới hạn tìm kiếm khoảng 3 giây. Thời gian thực tế có thể vượt nhẹ do phải hoàn tất một mô phỏng.

## Chơi với máy

```bash
python -m chess_expert.cli --play --human white
python -m chess_expert.cli --play --human black --simulations 1000
```

Nhập nước theo SAN (`Nf3`, `O-O`) hoặc UCI (`g1f3`). Gõ `hint` để xin gợi ý, `quit` để thoát.

## Giao diện bàn cờ

```bash
python -m chess_expert.gui
```

Trong cửa sổ, chọn chế độ **Người đấu máy** hoặc **Máy đấu máy**, rồi bấm **Ván mới**. Ở chế độ người đấu máy, chọn màu và bấm quân để tô các nước hợp lệ, sau đó bấm ô đích. Chế độ máy đấu máy tự chạy luân phiên; dùng **Tạm dừng tự chơi/Tiếp tục tự chơi** để quan sát hoặc dừng ván. Số mô phỏng MCTS áp dụng cho cả hai bên. Có nút **Gợi ý nước đi** và **Đi lại** trong chế độ người đấu máy; máy chạy tìm kiếm nền để cửa sổ vẫn phản hồi. Khi tốt phong cấp, chương trình tự chọn Hậu. Giao diện dùng Tkinter (thường đi kèm Python; một số bản Python trên macOS/Linux cần cài gói Tk riêng).

## Các thành phần

- `chess_expert/features.py`: tính vật chất, an toàn vua, cơ động, trung tâm, quân bị treo, phát triển, tốt thông và hoạt động quân.
- `chess_expert/fuzzy_expert.py`: membership và luật Sugeno viết tay; kết quả gồm điểm và các luật đóng góp nổi bật.
- `chess_expert/mcts.py`: selection UCT có đổi góc nhìn ở lượt đối thủ, mở rộng nước hợp lệ, rollout chiến thuật ngắn và backpropagation.
- `chess_expert/cli.py`: phân tích FEN hoặc chơi người-máy trên terminal.
- `DESIGN.md`: thiết kế đồ án, giải thích phương pháp, tiêu chí đánh giá và giới hạn.

Các luật có thể sửa trong `fuzzy_expert.py`: mỗi `Rule` có tên giải thích, độ kích hoạt từ membership và điểm kết luận. Các điểm đặc trưng được tính trong `features.py`. Đây là heuristic phục vụ đồ án, không đảm bảo tìm được nước tối ưu tuyệt đối; tăng số mô phỏng thường tăng thời gian tính toán.
