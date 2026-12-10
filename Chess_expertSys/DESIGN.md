# Đồ án: Chess Expert — hệ chuyên gia chọn nước cờ bằng luật mờ và MCTS

## 1. Mục tiêu

Xây dựng chương trình nhận một thế cờ (FEN hoặc bàn cờ hiện tại), liệt kê các nước hợp lệ, rồi chọn nước đi có lợi nhất. Hệ thống tự chọn cho cả Trắng lẫn Đen; người dùng có thể chơi với máy hoặc yêu cầu máy phân tích nước tiếp theo cho bên đang tới lượt.

Đây là hệ thống **không học từ dữ liệu**. Kiến thức được mã hóa thành luật chiến lược do nhóm thiết kế. Luật cờ vua chỉ dùng để xác định nước hợp lệ và trạng thái kết thúc; các luật chuyên gia bên dưới mô tả cách đánh giá ưu thế.

## 2. Phạm vi và giả định

- Dùng thư viện `python-chess` để xử lý luật cờ, nước hợp lệ, chiếu, chiếu hết, hòa và FEN. Không tự viết lại luật cờ trong phạm vi đồ án.
- Hệ chuyên gia gồm hai phần: **bộ luật mờ** đánh giá một thế cờ và **Monte Carlo Tree Search (MCTS)** tìm các biến thể tương lai.
- MCTS mô phỏng luân phiên cả hai bên. Đối thủ không được giả định là đứng yên: ở mỗi nút, bên tới lượt cũng chọn nước có lợi nhất cho chính họ.
- Không có cam kết luôn tìm được nước tối ưu tuyệt đối. Chất lượng phụ thuộc số lượt mô phỏng, độ sâu rollout và chất lượng luật đánh giá.

## 3. Kiến trúc

```text
FEN / bàn cờ
    ↓
Chess adapter (python-chess): nước hợp lệ, thực hiện/hoàn tác nước, kết quả ván
    ↓
Trích xuất đặc trưng thế cờ
    ↓
Fuzzy expert: luật IF–THEN, membership, tổng hợp và giải mờ → điểm [-1, +1]
    ↓
MCTS: selection → expansion → simulation/evaluation → backpropagation
    ↓
Nước có giá trị thăm dò tốt nhất + giải thích các luật kích hoạt
```

Các thành phần nên tách thành `chess_adapter.py`, `features.py`, `fuzzy_expert.py`, `mcts.py`, `cli.py` và `tests/`. Giao diện có thể là CLI trước; sau đó mới bổ sung giao diện bàn cờ.

## 4. Biểu diễn và chuẩn hóa điểm

Mỗi đặc trưng được tính từ phía đang được đánh giá (gọi là `me`) và đối thủ (`opp`). Điểm cuối cùng luôn có quy ước:

- `+1`: Trắng thắng chắc; `-1`: Đen thắng chắc.
- `0`: cân bằng.
- Khi chọn nước cho một bên, đổi dấu điểm nếu bên đó là Đen để mọi luật có thể viết theo góc nhìn `me`.

Trạng thái kết thúc được xử lý trước fuzzy: chiếu hết là ±1, hòa là 0. Điểm không kết thúc được chặn trong khoảng [-0.95, +0.95], tránh coi đánh giá heuristic là kết quả chắc chắn.

## 5. Đặc trưng đầu vào cho bộ luật

Các đặc trưng có thể tính trực tiếp từ bàn cờ và danh sách nước hợp lệ:

| Đặc trưng | Cách tính gợi ý | Miền/ý nghĩa |
|---|---|---|
| Chênh lệch quân `material` | Tổng giá trị quân `me` trừ `opp` (tốt=1, mã=3.2, tượng=3.3, xe=5, hậu=9) | âm/thấp/cân bằng/cao |
| An toàn vua `king_safety` | Số quân địch tấn công vùng quanh vua, tốt che chắn, vua đang bị chiếu | nguy hiểm/vừa/an toàn |
| Cơ động `mobility` | Chênh lệch số nước hợp lệ, chuẩn hóa theo tổng | thấp/vừa/cao |
| Kiểm soát trung tâm `center` | Chênh lệch số ô trung tâm (d4,e4,d5,e5) được kiểm soát hoặc chiếm | yếu/vừa/mạnh |
| Quân bị treo `hanging` | Giá trị quân đang bị tấn công mà không được bảo vệ tương xứng | thấp/vừa/cao |
| Phát triển `development` | Quân nhẹ đã rời vị trí ban đầu, nhập thành; chỉ tính mạnh ở khai cuộc | chậm/vừa/tốt |
| Tiến triển tốt `passed_pawn` | Tốt thông và khoảng cách tới hàng phong cấp | không/có/đe dọa |
| Hoạt động quân `activity` | Số ô hữu ích/đích tấn công của hậu, xe, tượng, mã | kém/vừa/tốt |

Chuẩn hóa các đại lượng bằng hàm giới hạn hoặc chia theo ngưỡng cố định, không đưa số lượng thô lớn vào membership. Tập trung vào một tập đặc trưng nhỏ có thể giải thích và kiểm thử được.

## 6. Membership và luật chiến lược mờ

Mỗi đặc trưng số được ánh xạ thành mức thuộc về các nhãn như `thấp`, `vừa`, `cao` bằng hàm tam giác/hình thang. Ví dụ chênh lệch vật chất (đơn vị tốt):

- `thua_nhieu`: hình thang [-∞, -5, -2, 0]
- `can_bang`: tam giác [-1.5, 0, 1.5]
- `hon_quan`: hình thang [0, 2, 5, +∞]

Các ngưỡng trên là giá trị khởi đầu để nhóm hiệu chỉnh bằng các thế cờ tự tạo; chúng không phải kiến thức học được. Quy tắc chiến lược minh họa (mọi kết luận theo phía `me`):

1. IF `material` là `hon_quan` THEN `advantage` là `lon`.
2. IF `king_safety` là `nguy_hiem` THEN `advantage` là `rat_xau`.
3. IF `center` là `manh` AND `development` là `tot` THEN `advantage` là `tot`.
4. IF `mobility` là `cao` AND `activity` là `tot` THEN `advantage` là `tot`.
5. IF `hanging` là `cao` THEN `advantage` là `xau`.
6. IF `passed_pawn` là `de_doa` AND `material` không `thua_nhieu` THEN `advantage` là `tot`.
7. IF vua đang bị chiếu THEN `king_safety` là `nguy_hiem` (với mức kích hoạt cao).
8. IF hơn vật chất nhưng an toàn vua nguy hiểm THEN ưu thế cuối bị giảm: không ưu tiên ăn quân thêm trước khi xử lý nguy cơ chiếu hết.

Luật dùng toán tử `AND = min`, `OR = max`; độ kích hoạt luật là min của các vế điều kiện. Hàm kết luận được cắt theo độ kích hoạt (Mamdani), hợp nhất bằng max, sau đó giải mờ bằng trọng tâm (centroid). Có thể dùng Sugeno bậc không nếu muốn cài đặt gọn: mỗi luật trả một điểm hằng, lấy trung bình có trọng số theo độ kích hoạt.

Để giải thích quyết định, lưu lại các luật có độ kích hoạt cao nhất, chẳng hạn “ưu tiên phát triển vì trung tâm yếu và quân nhẹ chưa phát triển”. Tránh đưa thông điệp giải thích nếu luật không thực sự kích hoạt.

## 7. MCTS

### Nút và thuật toán

Mỗi nút lưu thế cờ, nước đi dẫn tới nút, các nút con, số lần thăm `N` và tổng điểm `W`. `W/N` là điểm từ góc nhìn cố định của bên đã chọn ở gốc tìm kiếm; giữ điểm trong [-1,1].

Với ngân sách mô phỏng `B`:

1. **Selection:** đi từ gốc xuống. Tại nút có lượt của bên gốc, chọn con tối đa hóa `Q + c√(ln(N_parent)/N_child)`. Tại nút đối thủ, chọn con tối đa hóa `-Q + c√(ln(N_parent)/N_child)`. `Q=W/N` của nút con theo góc nhìn bên gốc. Nước chưa thăm được ưu tiên trước.
2. **Expansion:** nếu chưa kết thúc và còn nước hợp lệ chưa mở rộng, tạo một nút con cho một nước. Có thể ưu tiên mở rộng nước ăn quân, chiếu hoặc phong cấp, nhưng mọi nước hợp lệ vẫn phải có cơ hội được xét.
3. **Simulation/evaluation:** chạy rollout ngắn với policy đơn giản (ví dụ chọn ngẫu nhiên có trọng số: bắt quân, chiếu, tránh treo quân), dừng ở kết thúc hoặc giới hạn độ sâu. Đánh giá lá bằng fuzzy expert. Rollout không cần tiếp tục tới hết ván.
4. **Backpropagation:** cập nhật `N` và `W` trên đường đi; kết quả/điểm fuzzy luôn quy về góc nhìn cố định của gốc.
5. Sau `B` lần, trả nước gốc có số lần thăm lớn nhất (robust child), dùng trung bình điểm làm tiêu chí phụ. Chọn theo visit count thường ổn định hơn chọn trực tiếp Q.

`c` điều khiển cân bằng khám phá/khai thác; bắt đầu thử `c=1.4`. Ngân sách và độ sâu rollout là tham số cấu hình, ví dụ 1.000–5.000 mô phỏng, rollout tối đa 20 ply. Đặt giới hạn thời gian để UI không bị treo.

### Vì sao chọn được nước cho cả hai bên

Gốc tìm kiếm luôn là bên đang tới lượt trong FEN. Sau mỗi nước, thư viện cờ chuyển lượt; quy tắc chọn con tự đảo dấu ưu tiên ở lượt đối thủ. Khi người dùng bấm “đề xuất nước”, hệ thống trả nước cho bên có lượt hiện tại dù đó là Trắng hay Đen. Khi chơi đối kháng, gọi cùng bộ chọn sau mỗi lượt của người chơi.

### Tính đúng và giới hạn

MCTS chỉ sinh nước từ `legal_moves`, nên không đề xuất nước sai luật. Fuzzy là heuristic, không phải chứng minh tối ưu. Tìm kiếm có thể bỏ lỡ chiến thuật sâu; tăng ngân sách cải thiện nhưng không bảo đảm. Đồ án cần ghi rõ cấu hình phần cứng/thời gian khi báo cáo kết quả.

## 8. Luồng xử lý một yêu cầu

1. Nhận FEN, xác nhận hợp lệ và đọc bên tới lượt.
2. Nếu ván đã kết thúc, trả kết quả, không tìm nước.
3. Tạo MCTS từ thế gốc, dùng cùng bộ luật fuzzy ở các lá.
4. Chạy đủ số mô phỏng hoặc chạm thời hạn.
5. Trả nước tốt nhất, điểm dự đoán, số lượt thăm và 2–3 luật fuzzy đóng góp lớn nhất.
6. Tùy chọn trả top-k nước để phục vụ giao diện và so sánh.

## 9. Pseudocode

```text
choose_move(board, budget):
    root_side = board.turn
    root = Node(board.copy())
    repeat budget times:
        node = root
        state = board.copy()
        while node fully_expanded and not state.game_over():
            node = select_child(node, maximize=(state.turn == root_side))
            state.push(node.move)
        if not state.game_over() and node has unexpanded legal moves:
            move = choose_unexpanded_move(state)
            state.push(move)
            node = node.add_child(move, state.copy())
        value = rollout_then_fuzzy_score(state, root_side)
        for visited in path(root, node):
            visited.N += 1
            visited.W += value
    return child with maximum N
```

## 10. Đánh giá đồ án

Tạo bộ thế cờ kiểm thử thủ công có đáp án kỳ vọng: ăn hậu miễn phí, tránh chiếu hết một nước, chọn nước thoát chiếu, phong cấp, thế cân bằng, hơn quân nhưng vua nguy hiểm, và thế có tốt thông. Đo:

- Tỷ lệ chọn nước chiến thuật kỳ vọng trong bộ thế cờ.
- Tỷ lệ thắng/hòa/thua khi đấu nhiều ván với baseline ngẫu nhiên có trọng số; đổi màu và dùng seed cố định.
- Thời gian mỗi quyết định, số node thăm, điểm fuzzy trước/sau nước đi.
- Ablation: fuzzy đơn lẻ, MCTS với vật chất thuần, và MCTS + fuzzy để cho thấy vai trò từng phần.

Đây là kế hoạch đánh giá; kết quả chỉ được báo cáo sau khi thực sự chạy thử. Không tuyên bố hệ thống học hay tự cập nhật luật.

## 11. Phân chia thực hiện

1. Chốt đặc trưng, membership và bộ luật chiến lược.
2. Làm adapter bàn cờ và kiểm tra FEN/nước hợp lệ.
3. Cài fuzzy inference, trả điểm và dấu vết giải thích.
4. Cài MCTS, bảo đảm đảo góc nhìn ở lượt đối thủ.
5. Làm CLI: nhập FEN, cấu hình ngân sách, in nước đề xuất và giải thích.
6. Chạy bộ thế cờ và baseline, ghi số liệu vào báo cáo.

## 12. Tiêu chí hoàn thành

- Với mọi FEN hợp lệ chưa kết thúc, hệ thống trả về một nước thuộc danh sách nước hợp lệ.
- Chạy được cho cả Trắng và Đen và xử lý đúng trạng thái kết thúc.
- Luật fuzzy độc lập với luật cờ vua, có thể sửa bằng cấu hình mà không đổi MCTS.
- Có thể truy vết điểm qua các luật đã kích hoạt.
- MCTS có ngân sách cấu hình được và luôn trả kết quả trong giới hạn thời gian đã đặt.
- Báo cáo phân biệt rõ heuristic, mô phỏng và kết quả kiểm thử thực tế.
