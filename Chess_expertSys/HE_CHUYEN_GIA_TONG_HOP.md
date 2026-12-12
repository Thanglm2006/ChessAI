# Báo cáo Kỹ thuật: Hệ chuyên gia Cờ vua (`Chess_expertSys`)

Tài liệu tổng hợp toàn bộ thiết kế, cơ sở tri thức, tập **32 luật mờ Sugeno**, thuật toán tìm kiếm **Alpha-Beta + Quiescence**, giao diện CLI/GUI và tích hợp REST API của module `Chess_expertSys` (khớp 100% với mã nguồn hiện tại).

---

## 1. Giới thiệu & Mục tiêu thiết kế

`Chess_expertSys` là hệ chuyên gia chọn nước đi cờ vua **không học từ dữ liệu (knowledge-based, non-learning)**:
- Mọi tri thức chiến lược và chiến thuật đều được biểu diễn tường minh bằng **đặc trưng cờ vua** và **luật mờ IF–THEN (Sugeno bậc 0)**.
- Thư viện `python-chess` đảm nhiệm toàn bộ luật chơi hợp lệ, kiểm tra chiếu/chiếu hết/hòa, thực hiện/hoàn tác nước đi và phân tích FEN.
- Hệ thống có khả năng **giải thích quyết định**: ngoài nước đi tốt nhất và điểm đánh giá, bộ suy diễn mờ trả về **Top 3 luật đóng góp lớn nhất** cho đánh giá thế cờ.

### Kiến trúc tổng thể (4 tầng)

```mermaid
flowchart TD
    A["Thế cờ đầu vào (FEN / chess.Board)"] --> B["Tầng Tìm kiếm: search() - Iterative Deepening Alpha-Beta (depth 1..20)"]
    B --> C{"Nút lá / Hết độ sâu (depth <= 0)?"}
    C -- Đang chiếu (depth > -4) --> B
    C -- Yên tĩnh --> D["Quiescence Search (stand_pat, chỉ xét tiếp ăn quân / phong cấp tới depth = -6)"]
    D --> E["Tầng Đặc trưng: extract_features() (7 đặc trưng) + 8 đặc trưng pha/chiến thuật"]
    E --> F["Tầng Suy diễn mờ: evaluate() - 32 luật Sugeno bậc 0 + giải mờ tanh()"]
    F --> G["Quay lui Alpha-Beta (Negamax) + Sắp xếp nước đi MVV-LVA"]
    G --> H["SearchResult: nước tốt nhất, điểm [-1,+1], số nút chấm, Top 5 ứng viên"]
    H --> I["Tầng Giao diện: CLI / Tkinter GUI / FastAPI (/api/move)"]
```

---

## 2. Cấu trúc các module trong `Chess_expertSys`

| File | Vai trò chính | Hàm / Lớp tiêu biểu |
|---|---|---|
| [chess_expert/__init__.py](file:///d:/he%20cc%20sv/ChessAI/Chess_expertSys/chess_expert/__init__.py) | Khai báo phiên bản package (`1.0.0`) | `__version__` |
| [chess_expert/features.py](file:///d:/he%20cc%20sv/ChessAI/Chess_expertSys/chess_expert/features.py) | Trích xuất 7 đặc trưng chiến lược nền tảng từ bàn cờ | `PIECE_VALUES`, `CENTER`, `extract_features()` |
| [chess_expert/fuzzy_expert.py](file:///d:/he%20cc%20sv/ChessAI/Chess_expertSys/chess_expert/fuzzy_expert.py) | Tính thêm 8 đặc trưng chiến thuật/giai đoạn, mờ hóa, chạy 32 luật Sugeno và giải mờ | `Rule`, `_triangle()`, `_trap()`, `evaluate()` |
| [chess_expert/mcts.py](file:///d:/he%20cc%20sv/ChessAI/Chess_expertSys/chess_expert/mcts.py) | Tìm kiếm Iterative Deepening Alpha-Beta + Quiescence (giữ tên `mcts.py` và `search()` để tương thích CLI/GUI/API) | `SearchResult`, `_alphabeta()`, `search()` |
| [chess_expert/cli.py](file:///d:/he%20cc%20sv/ChessAI/Chess_expertSys/chess_expert/cli.py) | Chế độ phân tích FEN và chơi đối kháng trên terminal | `_parse_args()`, `_print_recommendation()`, `main()` |
| [chess_expert/gui.py](file:///d:/he%20cc%20sv/ChessAI/Chess_expertSys/chess_expert/gui.py) | Giao diện bàn cờ Tkinter (Người vs Máy, Máy vs Máy, gợi ý, đi lại) | `ChessGame` |
| [../api/main.py](file:///d:/he%20cc%20sv/ChessAI/api/main.py) | Kết nối hệ chuyên gia vào REST API (`engine="expert"` và `"hybrid"`) | `_get_expert_move()`, `get_ai_move()` |

---

## 3. Cơ sở tri thức: 15 Đặc trưng đầu vào

Hệ thống quy ước giá trị quân chuẩn (`PIECE_VALUES` trong `features.py`):
- **Tốt (P)**: `1.0` | **Mã (N)**: `3.2` | **Tượng (B)**: `3.3` | **Xe (R)**: `5.0` | **Hậu (Q)**: `9.0` | **Vua (K)**: `0.0`.
- **4 ô trung tâm (`CENTER`)**: `d4, e4, d5, e5`.

Mọi đặc trưng đều mang dấu theo góc nhìn của bên được đánh giá (`side`), tính bằng hiệu **(bên `side` − đối thủ `other`)** (trừ `hanging` phụ thuộc lượt đi hiện tại).

### 3.1. 7 đặc trưng nền tảng trong `features.py`

| STT | Tên đặc trưng | Cách tính cụ thể | Ý nghĩa chiến lược |
|---|---|---|---|
| 1 | `material` | $\sum \text{PIECE\_VALUES}_{\text{side}} - \sum \text{PIECE\_VALUES}_{\text{other}}$ | Chênh lệch lực lượng vật chất |
| 2 | `mobility` | $\dfrac{\text{legal\_moves}_{\text{side}} - \text{legal\_moves}_{\text{other}}}{\max(1,\ \text{legal\_moves}_{\text{side}} + \text{legal\_moves}_{\text{other}})}$ | Độ linh hoạt tương đối (chuẩn hóa về `[-1, 1]`) |
| 3 | `center` | Duyệt 4 ô `d4, e4, d5, e5`: có quân chiếm `±1.0`; có quân kiểm soát (tấn công) `±0.25` | Kiểm soát & chiếm lĩnh trung tâm |
| 4 | `king_danger` | Nếu vua đang bị chiếu: `+2.0`; cộng `min(4, số ô bị địch tấn công trong vùng 9 ô quanh vua) × 0.35`; trừ `0.25 × số tốt che chắn` ở 3 ô ngay phía trước mặt vua | Mức độ nguy hiểm của vua một phía |
| 5 | `development` | Số Mã và Tượng đã rời hàng xuất phát (`rank != 0` với Trắng, `rank != 7` với Đen) của `side` trừ `other` | Tốc độ phát triển quân nhẹ |
| 6 | `passed_pawn` | Tìm tốt thông (không có tốt địch ở cùng cột hoặc 2 cột kề phía trước); lấy `max((8 - khoảng cách tới hàng phong cấp) / 8)` của `side` trừ `other` | Mức độ đe dọa phong cấp của tốt thông |
| 7 | `activity` | Duyệt Mã, Tượng, Xe, Hậu: cộng/trừ `min(8, số ô quân đó tấn công được) / 8` | Tầm hoạt động tích cực của các quân |

### 3.2. 8 đặc trưng chiến thuật & giai đoạn ván cờ trong `fuzzy_expert.py`

| STT | Tên đặc trưng | Cách tính cụ thể | Giai đoạn áp dụng |
|---|---|---|---|
| 8 | `hanging` | **Static Exchange Evaluation (SEE)**: với mỗi nước ăn quân hợp lệ, mô phỏng chuỗi ăn qua lại trên ô đích bằng quân rẻ nhất mỗi bên (`min(replies)`), lấy `best_gain` lớn nhất; mang dấu `+` nếu `board.turn == side`, dấu `-` nếu `board.turn != side` | Mọi giai đoạn |
| 9 | `king` | `king_danger(side) - king_danger(other)` | Khai cuộc & Trung cuộc (`0.0` ở tàn cuộc) |
| 10 | `structure` | Mỗi tốt chồng (trùng cột) hoặc tốt cô lập (2 cột kề không có tốt cùng màu) bị trừ `1`; tính `side - other` | Mọi giai đoạn |
| 11 | `rim` | Số Mã đứng ở cột mép bàn cờ (`a` hoặc `h`) | Khai cuộc (`fullmove_number <= 10`) |
| 12 | `wing` | Số tốt cánh (cột `a` hoặc `h`) đã rời hàng xuất phát (`rank != 1` với Trắng, `!= 6` với Đen) | Khai cuộc (`fullmove_number <= 10`) |
| 13 | `castled` | `1` nếu Vua đã ở ô nhập thành (`g1/c1` với Trắng, `g8/c8` với Đen), ngược lại `0` | Khai cuộc (`fullmove_number <= 10`) |
| 14 | `rooks` | Số Xe đứng trên cột mở (cột không có tốt cùng màu) | Mọi giai đoạn |
| 15 | `bishops` | `1` nếu có từ 2 Tượng trở lên (cặp Tượng), ngược lại `0` | Mọi giai đoạn |
| 16 | `central` | Độ gần tâm bàn cờ của Vua: $3.5 - \max(|f - 3.5|,\ |r - 3.5|)$ | Tàn cuộc (`heavy <= 13`, tổng quân trừ tốt ≤ 13) |

> [!NOTE]
> Khi bước vào **tàn cuộc** (`heavy <= 13`), hệ thống tự động đặt `king = 0.0` và `development = 0.0` (không phạt vua ra ngoài và không tính luật phát triển khai cuộc nữa), đồng thời kích hoạt đặc trưng `central` khuyến khích Vua tiến ra trung tâm.

---

## 4. Hệ suy diễn mờ Sugeno & Toàn bộ 32 Luật

### 4.1. Tiền xử lý trạng thái kết thúc
Trước khi chạy luật mờ, `evaluate(board, side)` kiểm tra `board.outcome(claim_draw=True)`:
- Nếu hòa -> trả ngay `(0.0, [Rule("Thế cờ hòa", 1.0, 0.0)])`.
- Nếu có bên thắng -> trả `+1.0` nếu `winner == side`, ngược lại `-1.0`, kèm luật `"Kết quả ván cờ đã được xác định"`.

### 4.2. Hàm thuộc mờ (Membership Function)
Trong code có hàm tam giác `_triangle` và hàm hình thang `_trap(x, a, b, c, d)`. Tất cả các luật mờ đều sử dụng **hàm dốc nửa mở** `_trap(x, a, b, inf, inf)`:

$$\mu(x) = \begin{cases} 0, & x \le a \\ \dfrac{x - a}{b - a}, & a < x < b \\ 1, & x \ge b \end{cases}$$

Cách chọn `c = d = +∞` giúp độ kích hoạt đạt bão hòa `1.0` ở ngưỡng `b` và **không bị giảm xuống** khi ưu thế tiếp tục tăng lớn hơn `b`.

### 4.3. Bảng đầy đủ 32 luật mờ Sugeno bậc 0

#### Nhóm A: 6 luật đơn (lực lượng, an toàn vua, chiếu)

| STT | Tên luật (`Rule.name`) | Biến & Ngưỡng `_trap(x, a, b, ∞, ∞)` | Giá trị kết luận (`output`) |
|---|---|---|---|
| 1 | Hơn quân tạo ưu thế vật chất | `f["material"]`, `(0.0, 9.0)` | `+1.60` |
| 2 | Kém quân làm giảm ưu thế | `-f["material"]`, `(0.0, 9.0)` | `-1.60` |
| 3 | Vua mình bị đe dọa nhiều hơn | `king`, `(0.0, 3.0)` | `-0.82` |
| 4 | Vua đối phương bị đe dọa nhiều hơn | `-king`, `(0.0, 3.0)` | `+0.82` |
| 5 | Đang bị chiếu | `1.0` nếu `board.is_check() and board.turn == side` | `-0.35` |
| 6 | Đang chiếu đối phương | `1.0` nếu `board.is_check() and board.turn != side` | `+0.35` |

#### Nhóm B: 13 cặp luật đối xứng (`paired`) = 26 luật (mỗi cặp gồm 1 luật thuận `+` cho `side` và 1 luật nghịch `−` cho `other`)

| Cặp | Đặc trưng (`key`) | Ngưỡng `(a, b)` | Trọng số (`weight`) | Luật phía có lợi (`+f[key]`, `output = weight`) | Luật phía bất lợi (`-f[key]`, `output = -weight`) |
|---|---|---|---|---|---|
| 7–8 | `center` | `(0.0, 3.0)` | `±0.34` | Kiểm soát trung tâm | Đối phương kiểm soát trung tâm |
| 9–10 | `mobility` | `(0.0, 0.5)` | `±0.22` | Có nhiều nước đi cơ động | Bị hạn chế nước đi |
| 11–12 | `activity` | `(0.0, 4.0)` | `±0.26` | Quân hoạt động tích cực | Quân đối phương tích cực hơn |
| 13–14 | `hanging` | `(0.0, 9.0)` | `±1.60` | Sắp ăn lời quân | Sắp mất quân |
| 15–16 | `development` | `(0.0, 3.0)` | `±0.20` | Phát triển quân tốt | Chậm phát triển quân |
| 17–18 | `passed_pawn` | `(0.1, 0.875)` | `±0.62` | Tốt thông có khả năng phong cấp | Tốt thông đối phương nguy hiểm |
| 19–20 | `structure` | `(0.0, 3.0)` | `±0.25` | Cấu trúc tốt vững hơn | Cấu trúc tốt yếu hơn |
| 21–22 | `rim` | `(0.0, 1.0)` | `∓0.20` | Mã của mình ở mép bàn (`-0.20`) | Mã đối phương ở mép bàn (`+0.20`) |
| 23–24 | `wing` | `(0.0, 1.0)` | `∓0.20` | Đẩy tốt cánh quá sớm (`-0.20`) | Đối phương đẩy tốt cánh sớm (`+0.20`) |
| 25–26 | `castled` | `(0.0, 1.0)` | `±0.30` | Đã nhập thành | Đối phương đã nhập thành |
| 27–28 | `rooks` | `(0.0, 2.0)` | `±0.20` | Xe trên cột mở | Đối phương có Xe trên cột mở |
| 29–30 | `bishops` | `(0.0, 1.0)` | `±0.15` | Có cặp Tượng | Đối phương có cặp Tượng |
| 31–32 | `central` | `(0.0, 3.0)` | `±0.30` | Vua tích cực ở tàn cuộc | Vua đối phương tích cực hơn |

### 4.4. Tổng hợp, Giải mờ & Trích xuất giải thích
- **Công thức tổng hợp điểm thế cờ**:
  $$\text{score} = 0.95 \times \tanh\left(\sum_{i=1}^{32} \text{strength}_i \times \text{output}_i\right)$$
  Hàm $\tanh(\cdot)$ nén tổng đóng góp trơn tru về `(-1, +1)`, sau đó nhân `0.95` để **chừa `±1.0` riêng cho trạng thái chiếu hết thật sự**.
- **Trích xuất giải thích (`active[:3]`)**:
  Lọc các luật có đóng góp tuyệt đối $|\text{strength}_i \times \text{output}_i| \ge 0.1$, sắp xếp giảm dần theo $|\text{strength}_i \times \text{output}_i|$ và trả về **Top 3 luật** quan trọng nhất.

---

## 5. Thuật toán Tìm kiếm: Iterative Deepening Alpha-Beta + Quiescence (`mcts.py`)

Mặc dù file giữ tên `mcts.py` và hàm `search(board, simulations=500, rollout_depth=10, exploration=1.4, time_limit=None, seed=None)` để giữ nguyên giao diện gọi từ `cli.py`, `gui.py` và `api/main.py`, thuật toán bên trong là **Iterative Deepening Alpha-Beta (Negamax) kết hợp Quiescence Search**:

1. **Giới hạn tài nguyên (`limits`)**:
   - Ngân sách số thế cờ tối đa được chấm: `simulations * 10` (ví dụ `simulations=500` tương ứng tối đa `5.000` lần gọi hàm đánh giá lá).
   - Giới hạn thời gian: `time_limit` giây (nếu có).
   - Luôn đảm bảo **tính xong trọn vẹn độ sâu `depth = 1`** (`limits[3] = True` sau khi xong `depth = 1`) rồi mới cho phép ngắt `_Stop` ở các độ sâu tiếp theo (`depth = 2..20`).
2. **Iterative Deepening (Tìm sâu lặp `depth = 1..20`)**:
   - Sau mỗi độ sâu hoàn thành, sắp xếp lại thứ tự nước đi ở gốc (`order.sort`) để độ sâu kế tiếp cắt tỉa Alpha-Beta hiệu quả hơn.
   - Dừng sớm nếu tìm thấy chiếu hết (`abs(alpha) > MATE - 100`, với `MATE = 10_000.0`).
3. **Sắp xếp nước đi (Move Ordering — MVV-LVA)**:
   - Nước ăn quân: ưu tiên `10 × giá_trị(quân_bị_ăn) - giá_trị(quân_ăn) + 20`.
   - Nước phong Hậu: cộng thêm `+90`.
4. **Quiescence Search (Tìm kiếm yên tĩnh khi `depth <= 0`)**:
   - Nếu đang bị chiếu (và `depth > -4`), vẫn mở rộng tất cả nước đỡ chiếu để tránh hiệu ứng đường chân trời (horizon effect).
   - Ngược lại, tính điểm đứng yên (`stand_pat`):
     $$\text{best} = \text{material} + 1.5 \times \text{evaluate}(\text{board}, \text{board.turn})[0]$$
     - Nếu `best >= beta` (fail-high) hoặc `depth <= -6`: cắt và trả về `best`.
     - Nếu không: chỉ mở rộng tiếp các nước ăn quân hoặc phong cấp (`is_capture(m) or m.promotion`).
5. **Quy đổi đầu ra về `SearchResult`**:
   - Điểm trả về được chuẩn hóa về `[-0.95, +0.95]` bằng $0.95 \times \tanh(\text{score} / 4)$ (hoặc `±1.0` nếu là chiếu hết).
   - `candidates` lấy Top 5 nước ở gốc với trọng số giả lập lượt thăm $\max(1, \text{round}(100 \cdot e^{\text{score} - \text{best\_score}}))$ để tương thích với API và CLI.

---

## 6. Giao diện sử dụng & Tích hợp hệ thống

### 6.1. CLI (`chess_expert/cli.py`)
- Phân tích 1 thế cờ FEN:
  ```powershell
  cd "d:\he cc sv\ChessAI\Chess_expertSys"
  python -m chess_expert.cli --simulations 500 --fen "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
  ```
- Chơi trực tiếp trên terminal (hỗ trợ SAN/UCI, `hint`, `quit`):
  ```powershell
  python -m chess_expert.cli --play --human white
  ```

### 6.2. GUI Tkinter (`chess_expert/gui.py`)
- Chạy bằng lệnh `python -m chess_expert.gui`.
- Hỗ trợ chế độ **Người đấu máy** và **Máy đấu máy**, chọn màu quân, chỉnh ngân sách mô phỏng (`50–10000`), **Ván mới**, **Đi lại**, **Gợi ý nước đi** (vẽ mũi tên xanh trên bàn cờ), hiển thị **lịch sử nước đi SAN** và **ô Giải thích luật mờ**.
- Chạy `search()` trên `threading.Thread` nền kết hợp `search_token` để giao diện luôn mượt và không bị ghi đè kết quả cũ khi bấm Ván mới / Đi lại.

### 6.3. Tích hợp REST API (`api/main.py`)
- Endpoint `POST /api/move` và `POST /api/ai-move-first` hỗ trợ:
  - `engine = "expert"`: chạy hoàn toàn bằng `Chess_expertSys`, ánh xạ `difficulty` (`1..4`) sang `simulations = {1: 50, 2: 100, 3: 300, 4: 800}`.
  - `engine = "hybrid"`: kết hợp 50% xếp hạng ứng viên RL và 50% xếp hạng từ hệ chuyên gia; giá trị đánh giá thế cờ là `0.5 * rl_value + 0.5 * expert_root_value`.

---

## 7. Tiến hóa thiết kế: So sánh `DESIGN.md` ban đầu vs Bản hoàn thiện hiện tại

| Tiêu chí | Thiết kế ban đầu (`DESIGN.md`) | Bản cài đặt hiện tại |
|---|---|---|
| **Giải thuật tìm kiếm** | MCTS thuần (UCT + rollout ngẫu nhiên có trọng số) | **Iterative Deepening Alpha-Beta + Quiescence Search + MVV-LVA** (tính chiến thuật sâu, không bỏ sót đòn ăn quân/chiếu hết) |
| **Đánh giá quân treo (`hanging`)** | Đếm `số quân tấn công > số quân bảo vệ` (chưa xét thứ tự quân đắt/rẻ và lượt đi) | **SEE (Static Exchange Evaluation)** xét chuỗi ăn lại bằng quân rẻ nhất và phụ thuộc bên đang có lượt |
| **Số lượng đặc trưng** | 8 đặc trưng cơ bản | **15+ đặc trưng** (bổ sung cấu trúc tốt chồng/cô lập, Mã ở mép, đẩy tốt cánh sớm, nhập thành, Xe cột mở, cặp Tượng, Vua trung tâm tàn cuộc) |
| **Số lượng luật mờ** | ~8–11 luật minh họa đơn giản | **32 luật Sugeno bậc 0** đối xứng 2 bên, phân biệt **Khai cuộc / Trung cuộc / Tàn cuộc** |
| **Hàm thuộc & Giải mờ** | Đề xuất hình thang/tam giác, trung bình chia tổng trọng số | Hàm dốc nửa mở `_trap(..., inf, inf)` + nén tổng đóng góp bằng `0.95 * tanh(...)` |
