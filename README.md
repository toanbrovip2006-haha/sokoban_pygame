# SOKOBAN · Trò chơi & AI giải bằng A* (pygame)

Phiên bản làm lại từ dự án `python-skb` (Tkinter): giao diện **pygame** đẹp và mượt hơn, bộ giải A* được viết lại
đúng bản chất thuật toán, tách rõ **lõi game – bộ giải – giao diện** để dễ viết báo cáo / mở rộng.

## Cài đặt & chạy

```bash
pip install pygame            # bắt buộc
python main.py                # chạy game
```

## Điều khiển

| Phím / chuột | Chức năng |
| --- | --- |
| `← ↑ → ↓` hoặc `W A S D` | Di chuyển (giữ phím để đi liên tục) |
| Click chuột lên ô sàn | Tự động đi bộ tới ô đó (BFS) |
| `Z` / `Y` | Hoàn tác / Tiến lại (không giới hạn) |
| `R` | Chơi lại màn |
| `Space` | AI (A*) giải từ **trạng thái hiện tại** / tạm dừng - tiếp tục khi đang phát |
| `H` | Gợi ý: AI đi đúng một lần đẩy tiếp theo |
| `E` | Sửa màn hiện tại trong trình soạn thảo |
| `N` / `P` | Màn kế / màn trước |
| `M`, `F11`, `Esc` | Tắt/bật âm thanh, toàn màn hình, hủy/quay lại |

## Có gì mới so với bản gốc

* **Giao diện pygame**: hoạt ảnh trượt mượt cho người và hộp, hiệu ứng hạt khi hộp vào đích, confetti khi thắng,
  sprite vẽ bằng code (không cần file ảnh), âm thanh tổng hợp bằng code, cửa sổ co giãn / toàn màn hình.
* **Chơi tốt hơn**: hoàn tác/tiến lại không giới hạn, click-để-đi, lưu tiến trình + kỷ lục (`progress.json`),
  màn chọn có xem trước thu nhỏ, màn ngẫu nhiên luôn có lời giải.
* **Bộ giải A\* đúng bản chất**: bản gốc xếp hàng đợi theo `(h, g)` nên thực chất là *Greedy Best-First* chứ không phải A\*.
  Bản mới dùng đúng A\*: ưu tiên `f = g + h` (hòa thì chọn `h` nhỏ hơn) → **tối ưu số lần đẩy**.
  `g` = số lần đẩy; `h` = tổng khoảng cách đẩy tối thiểu từ mỗi hộp tới đích gần nhất (BFS ngược từ các đích),
  chấp nhận được và nhất quán.
  Cắt tỉa: ô chết, freeze deadlock, 2×2 deadlock. Trạng thái = (vị trí các hộp, ô chuẩn của vùng người đi được).
* **AI giải từ thế hiện tại** (không buộc phải đặt lại màn), chạy ở luồng riêng có hiển thị số nút đã mở, hủy bằng `Esc`.
* **Trình soạn thảo**: vẽ bằng chuột, kiểm tra hợp lệ, *Giải thử bằng A\** để biết màn có nghiệm không, lưu vào
  `levels/custom/`.

## Cấu trúc

```
main.py                chạy game
sokopy/core.py         Level, Game (luật chơi, undo/redo) - không phụ thuộc pygame
sokopy/solver.py       bộ giải A* + deadlock
sokopy/generator.py    sinh màn bằng cách kéo hộp ngược (luôn có nghiệm)
sokopy/ui.py, board.py sprite, nút, hạt hiệu ứng, vẽ bàn chơi
sokopy/*_screen.py     màn chơi / soạn thảo;  app.py: menu, chọn màn, vòng lặp chính
sokopy/cli.py          chạy bộ giải trên terminal
levels/                màn chơi (.txt chuẩn Sokoban);  levels/custom/ màn tự tạo
tests/                 unit test
```

Định dạng màn: `#` tường · ` ` sàn · `.` đích · `$` hộp · `@` người · `*` hộp trên đích · `+` người trên đích.
Lời giải dạng chuỗi: chữ thường = đi bộ, **CHỮ HOA** = đẩy hộp (`u d l r`).

## Dòng lệnh & kiểm thử

```bash
python -m sokopy.cli levels/3.txt              # A* giải 1 màn
python -m sokopy.cli -s                         # A* cho mọi màn, in lời giải
python -m unittest discover -s tests           # chạy test
```

