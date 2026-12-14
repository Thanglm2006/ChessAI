# Giải thích máy chơi cờ: Alpha-beta và hệ chuyên gia mờ

Tài liệu học cho ba file `mcts.py`, `features.py`, `fuzzy_expert.py`.
Các ví dụ số được tính tay theo công thức, chưa chạy thử trên code.

---

## Mục lục

1. Bức tranh tổng thể
2. Kiến thức nền về thư viện `python-chess`
3. Lý thuyết tìm kiếm: Minimax, Negamax, Alpha-beta
4. Giải thích `mcts.py`
5. Giải thích `features.py`
6. Lý thuyết logic mờ
7. Giải thích `fuzzy_expert.py`
8. Ví dụ tính điểm
9. Hạn chế và hướng cải tiến
10. Câu hỏi tự kiểm tra

---

## 1. Bức tranh tổng thể

Máy chơi cờ phải trả lời hai câu hỏi:

1. **Nên xét những nước nào?** Đây là việc của *thuật toán tìm kiếm* (`mcts.py`).
2. **Thế cờ này tốt hay xấu?** Đây là việc của *hàm đánh giá* (`fuzzy_expert.py` và `features.py`).

```
search()                  thử từng nước ở gốc, sâu dần 1, 2, 3...
  └─ _alphabeta()         đệ quy: mình đi, đối phương đáp, mình đi...
       └─ evaluate()      chấm điểm thế cờ ở cuối nhánh
            └─ extract_features()   đo đặc điểm thế cờ
```

Tên `mcts.py` là viết tắt của Monte Carlo Tree Search, nhưng code bên trong là **alpha-beta**. Tên file và hàm được giữ để giao diện cũ không phải sửa.

---

## 2. Kiến thức nền `python-chess`

| Lệnh | Ý nghĩa |
|---|---|
| `board.turn` | Bên đang đến lượt (`True` là Trắng, `False` là Đen) |
| `board.legal_moves` | Các nước hợp lệ |
| `board.push(m)` / `board.pop()` | Đi thử một nước / hoàn lại |
| `board.piece_map()` | Từ điển `{ô: quân}` |
| `board.piece_at(sq)` | Quân ở ô `sq`, hoặc `None` |
| `board.is_check()` | Bên đang đi có bị chiếu không |
| `board.is_attacked_by(color, sq)` | Phe `color` có khống chế ô `sq` không |
| `board.attacks(sq)` | Các ô mà quân ở `sq` khống chế |
| `board.outcome(claim_draw=True)` | Kết quả ván, `None` nếu chưa kết thúc |

Ô được đánh số 0 đến 63 (a1 = 0, h8 = 63). `square_file` cho cột (0 = a, 7 = h), `square_rank` cho hàng (0 = hàng 1, 7 = hàng 8).

---

## 3. Lý thuyết tìm kiếm

### 3.1. Minimax

Giả sử cả hai bên đều chơi tốt nhất. Mình chọn nước làm điểm **lớn nhất**, đối phương chọn nước làm điểm của mình **nhỏ nhất**.

```
           Mình (lấy max)
          /              \
      Nước A            Nước B
   Đối phương (min)   Đối phương (min)
      /    \             /    \
     3      5           2      9
```

A có giá trị min(3, 5) = 3. B có giá trị min(2, 9) = 2. Mình chọn **A**.

### 3.2. Negamax

Cờ là trò chơi tổng bằng không: điểm của mình bằng âm điểm của đối phương. Vì vậy chỉ cần một hàm luôn lấy max:

```
điểm(thế) = max over mọi nước m của [ -điểm(thế sau m) ]
```

Trong code là dòng:

```python
score = -_alphabeta(board, depth - 1, -beta, -alpha, ply + 1, limits)
```

### 3.3. Cắt tỉa Alpha-beta

- **alpha**: mức điểm bên đang đi đã chắc chắn đạt được.
- **beta**: mức điểm mà đối phương còn chấp nhận để bên đang đi đạt tới.
- Khi **alpha ≥ beta**, đối phương sẽ không để thế này xảy ra, nên bỏ các nước còn lại.

Ở cây trên: xét xong A, mình đã chắc được 3. Sang B, thấy đáp trả đầu tiên cho điểm 2. B chỉ có thể ≤ 2, kém A, nên **không cần xét số 9**.

Kết quả giống hệt minimax nhưng ít việc hơn. Với b nước mỗi lượt và độ sâu d:

| Thuật toán | Số lá |
|---|---|
| Minimax | khoảng b^d |
| Alpha-beta, thứ tự nước tốt nhất | khoảng b^(d/2) |

Vì thế **thứ tự thử nước** rất quan trọng.

---

## 4. Giải thích `mcts.py`

### 4.1. Cấu trúc dữ liệu

```python
MATE = 10_000.0

@dataclass
class SearchResult:
    move: chess.Move      # nước được chọn
    score: float          # điểm trong [-1, 1]
    simulations: int      # số lần chấm thế cờ
    elapsed: float        # thời gian đã dùng (giây)
    candidates: list      # tối đa 5 nước: (nước, "lượt thử", điểm)

class _Stop(Exception):   # tín hiệu "hết ngân sách, dừng ngay"
    pass
```

Ném ngoại lệ là cách thoát nhanh khỏi nhiều tầng đệ quy.

`_terminal_value` trả về 1, -1 hoặc 0 cho thế đã kết thúc. Trong ba file này không thấy chỗ nào gọi nó.

### 4.2. `_alphabeta`: trái tim của chương trình

Tham số:

| Tên | Ý nghĩa |
|---|---|
| `depth` | Số nửa nước còn phải tính |
| `alpha`, `beta` | Cửa sổ cắt tỉa |
| `ply` | Đã đi cách gốc bao nhiêu nửa nước |
| `limits` | `[số lần chấm, ngân sách, hạn giờ, được dừng]` |

**Bước 1: kiểm tra giới hạn**

```python
if limits[3] and (limits[0] >= limits[1] or time.monotonic() >= limits[2]):
    raise _Stop
```

**Bước 2: thế kết thúc**

```python
moves = list(board.legal_moves)
if not moves:
    return -MATE + ply if board.is_check() else 0.0
```

Hết nước mà đang bị chiếu là thua, không bị chiếu là hòa (hết nước đi).

`-MATE + ply` giúp phân biệt nhanh chậm. Bị chiếu hết ở ply 2 cho -9998, ở ply 6 cho -9994. Máy chọn số lớn hơn, tức là **kéo dài khi thua** và **chiếu hết nhanh khi thắng**.

**Bước 3: hòa**

```python
if board.is_insufficient_material() or board.halfmove_clock >= 100 or board.is_repetition(2):
    return 0.0
```

Gồm: không đủ quân chiếu hết, luật 50 nước (100 nửa nước), và thế lặp lại lần thứ hai.

**Bước 4: hết độ sâu thì tính tiếp nước ăn quân (quiescence)**

```python
if depth <= 0 and (not board.is_check() or depth <= -4):
```

*Hiệu ứng đường chân trời*: nếu dừng ngay sau khi Hậu ăn Tốt, máy tưởng lời 1 điểm và không thấy Hậu bị ăn lại ở nước sau. Cách chữa là tiếp tục tính cho tới khi thế cờ "yên".

```python
limits[0] += 1
best = material + 1.5 * evaluate(board, board.turn)[0]
if best >= beta or depth <= -6:
    return best
alpha = max(alpha, best)
moves = [m for m in moves if board.is_capture(m) or m.promotion]
```

- Điểm `best` gọi là **stand pat**: bên đang đi có quyền không ăn gì.
- Sau đó chỉ xét **ăn quân** và **phong cấp**.
- Khi đang bị chiếu thì xét mọi nước đỡ chiếu, cho tới `depth = -4`.
- `depth <= -6` là giới hạn cứng.

**Công thức điểm**

```
material = Σ quân mình - Σ quân đối phương
điểm     = material + 1.5 × 0.95 × tanh(S) = material + 1.425 × tanh(S)
```

**Bước 5: sắp thứ tự nước**

```
khóa = (10 × giá quân bị ăn - giá quân đi ăn + 20)   nếu là nước ăn
     = 0                                             nếu không
     + 90                                            nếu phong Hậu
```

Đây là ý tưởng MVV-LVA (nạn nhân giá trị nhất, kẻ tấn công rẻ nhất).

| Nước | Khóa |
|---|---|
| Tốt ăn Hậu | 90 - 1 + 20 = 109 |
| Hậu ăn Tốt | 10 - 9 + 20 = 21 |
| Nước thường | 0 |

**Bước 6: đệ quy và cắt tỉa**

```python
for move in moves:
    board.push(move)
    score = -_alphabeta(board, depth - 1, -beta, -alpha, ply + 1, limits)
    board.pop()
    best = max(best, score)
    alpha = max(alpha, score)
    if alpha >= beta:
        break
return best
```

### 4.3. `search`: điều khiển việc tìm kiếm

```python
if board.is_game_over(claim_draw=True):
    return None
if simulations < 1:
    raise ValueError(...)
deadline = start + time_limit if time_limit is not None else math.inf
limits = [0, simulations * 10, deadline, False]
```

Mặc định `simulations = 500`, nên chấm tối đa khoảng 5000 thế (độ sâu 1 luôn được tính xong dù vượt).

**Đào sâu dần**

```python
for depth in range(1, 21):
    work = board.copy()
    current, alpha = {}, -MATE
    try:
        for move in order:
            ...
            current[move] = score if score > alpha else min(score, alpha - 0.01)
            alpha = max(alpha, score)
    except _Stop:
        break
    scores = current
    order.sort(key=scores.get, reverse=True)
    limits[3] = True
    if abs(alpha) > MATE - 100:
        break
```

- Tính độ sâu 1, rồi 2, rồi 3... Độ sâu đang dở bị bỏ, dùng kết quả độ sâu trước.
- Nước tốt nhất của vòng trước được thử đầu tiên ở vòng sau, giúp cắt tỉa mạnh.
- `work` là bản sao, nên khi ngắt giữa chừng bàn cờ gốc không bị hỏng.
- Nước không vượt alpha chỉ biết là "không hơn mức này", nên bị ép xuống dưới nước tốt nhất.
- Thấy chiếu hết thì dừng sớm.

**Đổi điểm cho giao diện**

```
value = ±1                      nếu là điểm chiếu hết
value = 0.95 × tanh(score / 4)  trường hợp khác
```

| score (tốt) | value |
|---|---|
| 0 | 0.00 |
| 1 | 0.23 |
| 3 | 0.60 |
| 9 | 0.93 |

**Danh sách ứng viên**

```
lượt thử = max(1, round(100 × e^(điểm - điểm tốt nhất)))
```

Đây là con số giả lập cho giống MCTS. Nước tốt nhất được 100, nước kém 1 tốt được khoảng 37.

---

## 5. Giải thích `features.py`

`extract_features(board, side)` trả về 7 số, nhìn từ phe `side`. Số dương thường là có lợi, riêng `king_danger` dương là nguy hiểm.

### 5.1. `material`

| Tốt | Mã | Tượng | Xe | Hậu | Vua |
|---|---|---|---|---|---|
| 1.0 | 3.2 | 3.3 | 5.0 | 9.0 | 0 |

### 5.2. `mobility`

```
mobility = (N_mình - N_địch) / max(1, N_mình + N_địch)
```

N là số nước hợp lệ. Code sao chép bàn cờ rồi đổi `turn` để đếm cho từng phe. Ví dụ 30 nước so với 20 nước: (30 - 20) / 50 = 0.2.

### 5.3. `center`

Với mỗi ô d4, e4, d5, e5:

- Quân mình đứng đó +1, quân địch -1.
- Mình khống chế +0.25, địch khống chế -0.25.

### 5.4. `king_danger` (của một phe)

```
+2                                   nếu Vua đang bị tấn công
+0.35 × min(4, số ô bị tấn công)     trong ô Vua và các ô kề
-0.25 × số Tốt che ngay phía trước   (tối đa 3 Tốt)
```

Ví dụ: không bị chiếu, 2 ô quanh Vua bị khống chế, còn 3 Tốt che: 0 + 0.7 - 0.75 = -0.05.

### 5.5. `development`

Số Mã và Tượng đã rời hàng xuất phát của mình, trừ đi con số đó của đối phương.

### 5.6. `passed_pawn`

**Tốt thông** là Tốt không còn Tốt địch nào ở phía trước trên cùng cột hoặc hai cột bên.

```
tiến độ = (8 - khoảng cách tới hàng phong cấp) / 8
```

| Tốt Trắng ở hàng | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|
| Tiến độ | 0.25 | 0.375 | 0.5 | 0.625 | 0.75 | 0.875 |

Mỗi phe chỉ lấy tốt thông **tiến xa nhất**.

### 5.7. `activity`

Mỗi Mã, Tượng, Xe, Hậu được `min(8, số ô khống chế) / 8`. Cộng quân mình, trừ quân địch.

---

## 6. Lý thuyết logic mờ

Logic thường chỉ có đúng (1) hoặc sai (0). **Logic mờ** cho phép đúng một phần: "Vua khá nguy hiểm" có thể đúng ở mức 0.5.

Một luật có dạng: **NẾU** điều kiện **THÌ** kết luận.

- **Độ mạnh** (`strength`): điều kiện đúng tới mức nào, từ 0 đến 1.
- **Đầu ra** (`output`): một hằng số. Luật có kết luận là hằng số gọi là kiểu **Sugeno bậc 0**.

Sugeno chuẩn lấy trung bình có trọng số `Σ(w×z) / Σw`. Code này chỉ **cộng dồn** rồi nén bằng `tanh`, nên là một biến thể đơn giản hóa.

### Hàm thuộc hình thang `_trap(x, a, b, c, d)`

```
  1 |        ________
    |       /        \
  0 |______/          \______
           a    b    c    d
```

Code đặt `c = d = vô cực`, nên hình thang thành **đường dốc**:

```
x ≤ a       → 0
a < x < b   → (x - a) / (b - a)
x ≥ b       → 1
```

Ví dụ `_trap(1.5, 0, 3, ∞, ∞) = 0.5`.

`_triangle` là hàm thuộc hình tam giác, có khai báo nhưng không dùng.

---

## 7. Giải thích `fuzzy_expert.py`

`Rule(name, strength, output)` là một luật. `frozen=True` nghĩa là tạo xong không sửa được.

### 7.1. Thế đã kết thúc

Nếu `board.outcome(claim_draw=True)` có kết quả, hàm trả ngay 0, 1 hoặc -1.

### 7.2. Bỏ `hanging` (quân treo) và hai luật vật chất

Trước đây `fuzzy_expert.py` có phần tính SEE (`hanging`) và hai luật vật chất (`Hơn quân` / `Kém quân`), nhưng đã được bỏ để tránh trùng lặp với `mcts.py`:

- **Vật chất** đã được `mcts.py` cộng trực tiếp một lần trong công thức `best = material + 1.5 * evaluate(...)`.
- **Quân treo** đã được giải quyết bởi **quiescence search** trong `mcts.py` (tiếp tục xét chuỗi ăn quân và phong cấp ở nút lá), đồng thời bỏ vòng lặp SEE giúp hàm `evaluate()` chạy nhanh hơn đáng kể.

Vì vậy, `fuzzy_expert.py` hiện tập trung hoàn toàn vào **đánh giá thế trận (positional)** và **an toàn vua**.

### 7.3. Các đặc trưng bổ sung

| Tên | Cách tính (trước khi lấy hiệu hai phe) |
|---|---|
| `king` | `king_danger` của mình trừ của địch |
| `structure` | Số Tốt chồng cộng số Tốt cô lập. Dấu được đảo để dương là mình tốt hơn |
| `rim` | Mã ở cột a hoặc h (10 nước đầu) |
| `wing` | Tốt cột a hoặc h đã rời chỗ (10 nước đầu) |
| `castled` | Vua đứng ở g1/c1 hoặc g8/c8 (10 nước đầu) |
| `rooks` | Xe ở cột không có Tốt phe mình |
| `bishops` | Có từ 2 Tượng |
| `central` | `3.5 - max(\|cột - 3.5\|, \|hàng - 3.5\|)`, chỉ khi tàn cuộc |

**Tàn cuộc**: tổng giá trị quân (trừ Tốt) của **cả hai bên** ≤ 13. Khi đó `king` và `development` bị đặt về 0.

### 7.4. Bộ luật: giải thích từng luật

Hiện có **28 luật**: 4 luật viết riêng và 12 cặp đối xứng (đã bỏ 2 luật vật chất và cặp luật `hanging`).

**Cách đọc mỗi luật**

```
strength = điều kiện đúng bao nhiêu (0 đến 1)
tích     = strength × output          (cộng vào S)
```

Cột "≈ tốt" là `1.425 × tanh(tích)`: giá trị khi **chỉ có luật đó** hoạt động. Khi nhiều luật cùng đúng, không được cộng thẳng các số này, phải cộng tích thành S rồi mới lấy tanh.

**Mẫu chung của 12 cặp**

```python
for key, low, high, weight, plus, minus in paired:
    rules.append(Rule(plus,  _trap( f[key], low, high, inf, inf),  weight))
    rules.append(Rule(minus, _trap(-f[key], low, high, inf, inf), -weight))
```

`f[key]` là hiệu "mình trừ địch". Nếu dương thì luật thứ nhất hoạt động, nếu âm thì luật thứ hai hoạt động, nên mỗi cặp chỉ có tối đa một luật khác 0.

---

#### Luật 1 và 2: "Vua mình bị đe dọa nhiều hơn" / "Vua đối phương bị đe dọa nhiều hơn"

- **Ý nghĩa:** Vua hở dễ bị tấn công.
- **Đầu vào:** `king = nguy hiểm của mình - nguy hiểm của địch` (cách tính ở mục 5.4).
- **Công thức:** `strength = min(|king| / 3, 1)`, đầu ra -0.82 (Vua mình) hoặc +0.82 (Vua địch).

| Chênh lệch | strength | độ lớn tích | ≈ tốt |
|---|---|---|---|
| 1 | 0.33 | 0.27 | 0.38 |
| 1.5 | 0.5 | 0.41 | 0.55 |
| ≥ 3 | 1 | 0.82 | 0.96 |

- **Ví dụ:** Vua mình nguy hiểm 1.2, Vua địch -0.3, nên king = 1.5 và tích = -0.41.
- **Lưu ý:** bị tắt ở tàn cuộc.

#### Luật 3: "Đang bị chiếu"

- **Điều kiện:** `check and board.turn == side`. Đúng thì strength = 1, sai thì 0.
- **Đầu ra:** -0.35 (≈ -0.48 tốt).
- **Ý nghĩa:** đang bị chiếu thì phải lo đỡ, mất quyền chủ động.
- **Lưu ý:** `king_danger` cũng đã phạt việc bị chiếu, nên bị tính chồng.

#### Luật 4: "Đang chiếu đối phương"

- **Điều kiện:** `check and board.turn != side`.
- **Đầu ra:** +0.35 (≈ +0.48 tốt).
- **Lưu ý:** khi tìm kiếm, `side` luôn là bên đang đi nên luật này **không bao giờ bật**. Nó chỉ bật nếu nơi khác gọi `evaluate` cho bên vừa đi.

#### Luật 5 và 6: "Kiểm soát trung tâm" / "Đối phương kiểm soát trung tâm"

- **Ý nghĩa:** quân ở trung tâm với tới được nhiều hướng.
- **Công thức:** `strength = min(|center| / 3, 1)`, trọng số 0.34.
- **Ví dụ:** có 1 quân ở e4 (+1) và khống chế d5 (+0.25), địch không có gì. center = 1.25, strength = 0.42, tích = 0.14.
- **Phạm vi tác động:** center = 1 ≈ 0.16 tốt, từ 3 trở lên ≈ 0.47 tốt.

#### Luật 7 và 8: "Có nhiều nước đi cơ động" / "Bị hạn chế nước đi"

- **Ý nghĩa:** nhiều lựa chọn hơn thì linh hoạt hơn.
- **Công thức:** `strength = min(|mobility| / 0.5, 1)`, trọng số 0.22.
- **Ví dụ:** 30 nước so với 20 nước. mobility = 0.2, strength = 0.4, tích = 0.088 (≈ 0.13 tốt).
- **Mức tối đa:** đạt khi số nước gấp 3 lần đối phương (≈ 0.31 tốt).

#### Luật 9 và 10: "Quân hoạt động tích cực" / "Quân đối phương tích cực hơn"

- **Ý nghĩa:** Mã, Tượng, Xe, Hậu khống chế càng nhiều ô càng có ích.
- **Công thức:** `strength = min(|activity| / 4, 1)`, trọng số 0.26.
- **Ví dụ:** Tượng khống chế 8 ô được 1.0, Tượng bị kẹt 2 ô được 0.25. Chênh 0.75 cho tích 0.049.
- **Lưu ý:** hơi trùng với mobility và center.

#### Luật 11 và 12: "Phát triển quân tốt" / "Chậm phát triển quân"

- **Ý nghĩa:** khai cuộc cần sớm đưa Mã, Tượng ra trận.
- **Công thức:** `strength = min(|development| / 3, 1)`, trọng số 0.20.
- **Ví dụ:** mình ra 2 quân, địch ra 1. Hiệu = 1, tích = 0.067 (≈ 0.095 tốt).
- **Lưu ý:** bị tắt ở tàn cuộc.

#### Luật 13 và 14: "Tốt thông có khả năng phong cấp" / "Tốt thông đối phương nguy hiểm"

- **Ý nghĩa:** Tốt thông càng tiến xa càng dễ thành Hậu.
- **Công thức:** `strength = (|passed_pawn| - 0.1) / 0.775`, giới hạn trong 0 đến 1, trọng số 0.62.

| Hiệu tiến độ | strength | tích | ≈ tốt |
|---|---|---|---|
| 0.25 | 0.19 | 0.12 | 0.17 |
| 0.5 | 0.52 | 0.32 | 0.44 |
| 0.75 | 0.84 | 0.52 | 0.68 |
| 0.875 | 1 | 0.62 | 0.79 |

- **Lưu ý:** đầu vào là hiệu giữa tốt thông xa nhất của hai phe. Hai bên ngang tiến độ thì triệt tiêu nhau.

#### Luật 15 và 16: "Cấu trúc tốt vững hơn" / "Cấu trúc tốt yếu hơn"

- **Ý nghĩa:** Tốt chồng (cùng cột) và Tốt cô lập (không có Tốt ở cột bên) khó bảo vệ.
- **Công thức:** `strength = min(|structure| / 3, 1)`, trọng số 0.25.
- **Ví dụ:** Tốt ở c2, c3, a2, b2 có 1 Tốt chồng, không Tốt nào cô lập. Tốt ở a2 và c2 có 2 Tốt cô lập.
- **Tác động:** mỗi điểm yếu chênh lệch ≈ 0.12 tốt.

#### Luật 17 và 18: "Mã của mình ở mép bàn" / "Mã đối phương ở mép bàn"

- **Ý nghĩa:** Mã ở cột a, h khống chế được ít ô.
- **Công thức:** `strength = min(|rim|, 1)`. Đầu ra -0.20 cho Mã mình, +0.20 cho Mã địch.
- **Ví dụ:** Mã đi g1 đến h3 cho rim = 1, tích = -0.20 (≈ -0.28 tốt).
- **Lưu ý:** chỉ xét 10 nước đầu. Hai Mã ở mép bị phạt bằng một Mã.

#### Luật 19 và 20: "Đẩy tốt cánh quá sớm" / "Đối phương đẩy tốt cánh sớm"

- **Ý nghĩa:** đẩy Tốt a, h ở khai cuộc ít giúp phát triển quân.
- **Công thức:** `strength = min(|wing|, 1)`. Đầu ra -0.20 hoặc +0.20.
- **Ví dụ:** khai cuộc bằng a4 cho wing = 1, tích = -0.20.
- **Lưu ý:** chỉ xét 10 nước đầu.

#### Luật 21 và 22: "Đã nhập thành" / "Đối phương đã nhập thành"

- **Ý nghĩa:** nhập thành giúp Vua an toàn và đưa Xe ra.
- **Công thức:** strength = 1 nếu chỉ một bên có Vua ở g hoặc c (hàng nhà), trọng số 0.30 (≈ 0.42 tốt).
- **Lưu ý:** cả hai cùng nhập thành thì bằng 0. Chỉ xét vị trí Vua, và chỉ trong 10 nước đầu.

#### Luật 23 và 24: "Xe trên cột mở" / "Đối phương có Xe trên cột mở"

- **Ý nghĩa:** Xe mạnh khi không bị Tốt nhà cản đường.
- **Công thức:** `strength = min(|rooks| / 2, 1)`, trọng số 0.20.
- **Ví dụ:** mình có 1 Xe trên cột không có Tốt nhà, địch không có: tích = 0.10 (≈ 0.14 tốt).
- **Lưu ý:** cột còn Tốt địch (cột nửa mở) cũng được tính.

#### Luật 25 và 26: "Có cặp Tượng" / "Đối phương có cặp Tượng"

- **Ý nghĩa:** hai Tượng phối hợp được cả ô trắng lẫn ô đen.
- **Công thức:** strength = 1 nếu chỉ một bên có từ 2 Tượng, trọng số 0.15 (≈ 0.21 tốt).
- **Lưu ý:** không kiểm tra hai Tượng có khác màu ô hay không.

#### Luật 27 và 28: "Vua tích cực ở tàn cuộc" / "Vua đối phương tích cực hơn"

- **Ý nghĩa:** tàn cuộc ít nguy cơ bị chiếu hết, Vua nên ra giữa để hỗ trợ.
- **Công thức:** điểm mỗi Vua = `3.5 - max(|cột - 3.5|, |hàng - 3.5|)`, `strength = min(|central| / 3, 1)`, trọng số 0.30.
- **Ví dụ:** Vua ở e4 được 3 điểm, Vua ở g8 được 0. central = 3, tích = 0.30 (≈ 0.42 tốt).
- **Lưu ý:** chỉ bật ở tàn cuộc.

---

### Ví dụ nhiều luật cùng bật

Mình đã nhập thành, có cặp Tượng, nhưng có 1 Mã ở mép (đang trong 10 nước đầu):

```
S    = 0.30 + 0.15 - 0.20 = 0.25
điểm = 1.425 × tanh(0.25) ≈ +0.35 tốt
```

### 7.5. Tổng hợp

```
S     = Σ strength × output
score = 0.95 × tanh(S)
```

| S | 0 | 0.1 | 0.5 | 1 | 2 | 3 |
|---|---|---|---|---|---|---|
| tanh(S) | 0 | 0.10 | 0.46 | 0.76 | 0.96 | 0.995 |

Hàm cũng trả về tối đa **3 luật** đóng góp mạnh nhất (độ lớn ≥ 0.1) để giải thích điểm. Đây là ưu điểm của hệ chuyên gia: biết *vì sao* máy chấm như vậy.

---

## 8. Ví dụ tính điểm

### Ví dụ 1: bằng quân, hơn về thế

Giả sử mình đã nhập thành, hơn 1 quân phát triển, các đặc trưng khác bằng 0.

| Luật | strength | output | tích |
|---|---|---|---|
| castled | 1 | 0.30 | 0.300 |
| development | 1/3 | 0.20 | 0.067 |

S = 0.367, tanh(S) ≈ 0.351, điểm = 0 + 1.425 × 0.351 ≈ **+0.50**.

### Ví dụ 2: hơn một Mã nhưng Vua hở

Giả sử material = +3.2, king = +1.5, các đặc trưng khác bằng 0.

| Luật | strength | output | tích |
|---|---|---|---|
| Vua mình bị đe dọa nhiều hơn | 1.5/3 = 0.5 | -0.82 | -0.410 |

S = -0.410, tanh(-0.410) ≈ -0.388, điểm = 3.2 + 1.425 × (-0.388) ≈ **+2.65**.

Vật chất (`+3.2`) vẫn được cộng một lần duy nhất ở `mcts.py`, còn hệ mờ điều chỉnh trừ khoảng `0.55` tốt vì Vua hở (không bị tính vật chất hai lần).

---

## 9. Hạn chế và hướng cải tiến

| Hạn chế | Trạng thái / Hướng sửa |
|---|---|
| Vật chất tính hai lần | **Đã sửa** — đã bỏ hai luật vật chất khỏi `fuzzy_expert.py` |
| `hanging` chồng lên quiescence | **Đã sửa** — đã bỏ cặp luật `hanging` và phần tính SEE khỏi `fuzzy_expert.py` |
| Ngưỡng tàn cuộc tắt an toàn vua khi còn Hậu + Tượng | Xét thêm điều kiện còn Hậu |
| Điểm khai cuộc mất đột ngột ở nước 11 | Giảm dần theo giai đoạn ván |
| Chấm lá tốn kém | Tính các đặc trưng một lần, dùng lại |
| Không nhớ thế đã tính | Thêm bảng băm (transposition table) |
| Trọng số chỉnh tay | **Đã thêm công cụ thử nghiệm (`tournament.py`)** — cho 4 bộ trọng số (`baseline`, `king_passed`, `center_active`, `balanced_tuned`) đấu vòng tròn đổi màu Trắng/Đen qua `python -m chess_expert.tournament` để đối chiếu điểm số mà vẫn giữ nguyên bộ trọng số gốc trong `fuzzy_expert.py` |

### Cách chạy đấu vòng tròn các bộ trọng số

Script độc lập `chess_expert/tournament.py` thử nghiệm 4 phiên bản trọng số trên 4 thế khai cuộc (`Khởi đầu chuẩn`, `Italian`, `Sicilian`, `Queen's Gambit`), mỗi cặp đấu 2 ván đổi màu (tổng 48 ván, chạy song song đa tiến trình):

```powershell
cd "d:\he cc sv\ChessAI\Chess_expertSys"
python -m chess_expert.tournament
```

Có thể chỉnh nhanh tốc độ/độ sâu bằng tham số `--simulations`, `--time-limit`, `--max-plies` và `--workers`.

---

## 10. Câu hỏi tự kiểm tra

1. Vì sao có dấu trừ trước lời gọi đệ quy `_alphabeta`?
2. Khi nào được cắt nhánh?
3. Quiescence giải quyết vấn đề gì?
4. Vì sao thứ tự nước ảnh hưởng đến tốc độ?
5. `tanh` dùng để làm gì?

**Đáp án**

1. Điểm của đối phương bằng âm điểm của mình (negamax).
2. Khi alpha ≥ beta.
3. Hiệu ứng đường chân trời.
4. Thử nước tốt trước thì cắt được sớm hơn.
5. Nén tổng điểm luật vào khoảng -1 đến 1.