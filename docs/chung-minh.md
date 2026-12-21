# Chứng minh toán học của CoverCity

Tài liệu này chứng minh T1–T4 và nêu phạm vi kết luận (M5). Mỗi mệnh đề ghi rõ là **chứng minh tại đây**, **kiểm chứng bằng Lean** hay **trích dẫn**.

## 0. Ký hiệu và giả thiết

| Ký hiệu | Nghĩa |
| --- | --- |
| $I$, $J$ | tập ô nhu cầu, tập vị trí ứng viên (hữu hạn) |
| $w_i^{(s)} \ge 0$ | nhu cầu của ô $i$ trong kịch bản $s \in \mathcal S$, $\mathcal S \neq \emptyset$ |
| $c_j > 0$, $B \ge 0$ | chi phí trạm $j$, ngân sách; $c(S) = \sum_{j\in S} c_j$ |
| $d(i,j)$ | thời gian ngắn nhất **từ ô $i$ tới trạm $j$** trên mạng đường có hướng, gồm cả thời gian tiếp cận hai đầu |
| $P_j = \{i : d(i,j) \le R\}$ | vùng phục vụ; $a_{ij} = \mathbb 1[i \in P_j]$ |
| $m_i(S) = \sum_{j \in S} a_{ij}$ | số trạm trong $S$ phủ ô $i$ |
| $F_s(S) = \sum_i w_i^{(s)}\, \mathbb 1[m_i(S) \ge 1]$ | nhu cầu được phủ ở kịch bản $s$ |
| $o_{jk} = \lvert P_j\cap P_k\rvert / \lvert P_j \cup P_k\rvert$ | chồng lấn Jaccard, quy ước 0 khi hợp rỗng |
| $\Delta_f(j \mid S) = f(S\cup\{j\}) - f(S)$ | lợi ích biên |

Bài toán tổng quát, với $\beta \in [0,1]$ và $\lambda \ge 0$:

$$\max_{S \subseteq J,\ c(S) \le B}\ \min_{s\in\mathcal S} \sum_i w_i^{(s)}\bigl(\mathbb 1[m_i \ge 1] + \beta\,\mathbb 1[m_i \ge 2]\bigr) - \lambda \sum_{j<k \in S} o_{jk}. \tag{P}$$

Bài toán **danh định** có $|\mathcal S| = 1$, $\beta = \lambda = 0$; khi đó viết $F$ thay cho $F_s$.

## T1. Độ khó, tính dưới môđun và bảo đảm $1 - 1/e$

### T1.1. NP-khó *(chứng minh tại đây)*

**Mệnh đề 1.** Bài toán danh định là NP-khó, kể cả khi mọi chi phí và trọng số bằng 1 và các $P_j$ bắt buộc sinh ra từ một mạng đường.

*Chứng minh.* Quy dẫn từ Set Cover: cho vũ trụ $U$, họ $A_1,\dots,A_m \subseteq U$ và số $k$; hỏi có $k$ tập phủ hết $U$ không. Dựng đồ thị có hướng gồm một nút cho mỗi $u \in U$, một nút cho mỗi $A_j$, và cung $u \to A_j$ với thời gian $R$ khi và chỉ khi $u \in A_j$. Các nút $A_j$ không có cung ra nên mọi đường đi từ $u$ tới $A_j$ chỉ gồm một cung; do đó $d(u, A_j) \le R \iff u\in A_j$, tức $P_j = A_j$. Đặt $w \equiv 1$, $c \equiv 1$, $B = k$. Có $k$ tập phủ hết $U$ khi và chỉ khi giá trị tối ưu bằng $|U|$. Phép dựng có kích thước đa thức. ∎

### T1.2. Đơn điệu và dưới môđun *(chứng minh tại đây; kiểm chứng bằng Lean)*

**Định lý 1.** $F(\emptyset) = 0$; $A \subseteq B \Rightarrow F(A) \le F(B)$; và $A \subseteq B \Rightarrow \Delta_F(x\mid A) \ge \Delta_F(x \mid B)$ với mọi $x$.

*Chứng minh.* Với $S = \emptyset$, không ô nào được phủ. Đặt $U(S) = \bigcup_{j\in S} P_j$. Nếu $A \subseteq B$ thì $U(A) \subseteq U(B)$, và $w \ge 0$ cho tính đơn điệu. Lợi ích biên là
$\Delta_F(x\mid S) = \sum_{i \in P_x \setminus U(S)} w_i$. Vì $P_x \setminus U(B) \subseteq P_x\setminus U(A)$ và $w\ge 0$, ta có $\Delta_F(x\mid B) \le \Delta_F(x \mid A)$. ∎

Bản Lean: `F_empty`, `F_mono`, `F_submodular` trong [`Coverage.lean`](../lean/CoverCity/Coverage.lean).

**Hệ quả 1 (phủ kép và phạt).** Với $0\le\beta\le1$, hàm $F^\beta(S) = \sum_i w_i(\mathbb 1[m_i\ge1] + \beta \mathbb 1[m_i\ge2])$ đơn điệu và dưới môđun. Với $\lambda\ge0$, $F^\beta - \lambda\sum_{j<k}o_{jk}$ vẫn dưới môđun nhưng có thể không đơn điệu.

*Chứng minh.* $F^\beta = \sum_i w_i\, g(m_i)$ với các bước tăng của $g$ lần lượt là $1, \beta, 0, 0, \dots$, không âm và không tăng vì $0 \le \beta\le 1$. Thêm $x$ phủ ô $i$ làm $g(m_i)$ tăng một bước; $m_i(A) \le m_i(B)$ nên bước tại $B$ không lớn hơn bước tại $A$. Lợi ích biên của phần phạt là $-\lambda\sum_{k\in S}o_{xk}$, không tăng theo $S$. Với hai trạm trùng vùng phục vụ, $\beta=0$ và $\lambda > 0$, thêm trạm thứ hai làm mục tiêu giảm $\lambda$, nên tính đơn điệu mất. ∎

### T1.3. Tham lam với ràng buộc số lượng *(chứng minh tại đây; Nemhauser–Wolsey–Fisher 1978)*

**Định lý 2.** Cho $f$ đơn điệu, dưới môđun, $f(\emptyset)=0$. Tham lam chọn $K \ge 1$ phần tử theo lợi ích biên lớn nhất cho $f(S_K) \ge \bigl(1-(1-\tfrac1K)^K\bigr)\mathrm{OPT} \ge (1-\tfrac1e)\,\mathrm{OPT}$.

*Chứng minh.* Gọi $O$ là nghiệm tối ưu, $|O|\le K$. Đơn điệu và dưới môđun cho
$$\mathrm{OPT} \le f(S_t\cup O) \le f(S_t) + \sum_{o\in O\setminus S_t}\Delta_f(o\mid S_t) \le f(S_t) + K\,[f(S_{t+1}) - f(S_t)].$$
Đặt $\delta_t = \mathrm{OPT} - f(S_t)$ thì $\delta_{t+1} \le (1-\tfrac1K)\delta_t$, suy ra $\delta_K \le (1-\tfrac1K)^K\,\mathrm{OPT} \le e^{-1}\mathrm{OPT}$. Nếu tham lam dừng sớm vì mọi lợi ích biên bằng 0 thì bất đẳng thức trên cho $f(S_t) \ge \mathrm{OPT}$. ∎

Hằng số này không cải thiện được bằng thuật toán đa thức trừ khi P = NP *(trích dẫn: Feige 1998)*.

**Phạm vi.** Chương trình chỉ gắn nhãn `1-1/e` khi có một kịch bản, $\lambda=0$, và ngân sách hoặc không ràng buộc, hoặc tương đương một giới hạn số lượng (mọi chi phí bằng nhau).

### T1.4. Khi nào bảo đảm mất hiệu lực *(chứng minh tại đây)*

**Phản ví dụ 1 (chi phí khác nhau, xếp theo lợi ích).** Lấy số nguyên $B$. Trạm $0$ có chi phí $B$, phủ một ô trọng số $1+\varepsilon$. Trạm $1,\dots,B$ có chi phí 1, mỗi trạm phủ một ô riêng trọng số 1. Tham lam theo lợi ích chọn trạm 0 rồi hết tiền: tỷ số $(1+\varepsilon)/B \to 0$.

**Phản ví dụ 2 (chi phí khác nhau, xếp theo tỷ số).** Trạm $a$: chi phí 1, lợi ích 2. Trạm $b$: chi phí $M$, lợi ích $M$. Với $B=M$, tham lam theo tỷ số chọn $a$ rồi không đủ tiền cho $b$: tỷ số $2/M\to0$. Đây là lý do T2 cần so với phần tử đơn tốt nhất.

**Phản ví dụ 3 (max–min).** Hai ô, hai trạm với $P_1=\{1\}$, $P_2=\{2\}$; kịch bản 1 chỉ có nhu cầu ở ô 1, kịch bản 2 chỉ có ở ô 2, đều bằng 1. Với $G=\min(F_1,F_2)$: $\Delta_G(1\mid\emptyset)=0 < 1 = \Delta_G(1\mid\{2\})$, nên $G$ không dưới môđun.

**Mệnh đề 2.** Nếu số kịch bản là một phần của đầu vào thì, trừ khi P = NP, không thuật toán đa thức nào xấp xỉ bài toán max–min với bất kỳ tỷ số dương nào.

*Chứng minh.* Từ một thể hiện Set Cover như ở Mệnh đề 1, tạo cho mỗi $u\in U$ một kịch bản chỉ có nhu cầu 1 tại $u$. Khi đó $\min_s F_s(S) = 1$ nếu $S$ phủ hết $U$, và bằng 0 nếu không. Thuật toán có tỷ số dương sẽ trả về giá trị dương đúng khi có $k$ tập phủ hết, tức giải được Set Cover. ∎

Vì vậy tham lam bền vững của CoverCity **không** kèm bảo đảm tiên nghiệm; chất lượng chỉ được chứng nhận hậu nghiệm bằng cận trên (T3.4).

## T2. Tham lam có ngân sách

**Thuật toán.** Lặp: trong các trạm còn đủ tiền, thêm trạm có $\Delta_F(j\mid X)/c_j$ lớn nhất, tới khi không trạm nào còn lợi ích dương. Trả về tập tốt hơn giữa $X$ và phần tử đơn tốt nhất có $c_j\le B$.

**Định lý 3** *(chứng minh tại đây)*. Với $f$ đơn điệu, dưới môđun, $f(\emptyset) = 0$, thuật toán đạt ít nhất $\tfrac12(1-\tfrac1e)\,\mathrm{OPT}$.

*Chứng minh.* Có thể giả sử $B>0$ và $\mathrm{OPT}>0$. Gọi $O$ là nghiệm tối ưu, $X_i$ là tập sau $i$ bước. Tại mỗi bước, xét $o^*$ là phần tử của $O\setminus X_{i}$ có tỷ số lợi ích/chi phí lớn nhất.

*Trường hợp 1: $o^*$ luôn đủ tiền cho tới khi dừng.* Khi dừng, hoặc $O\subseteq X$, hoặc $o^*$ đủ tiền mà lợi ích bằng 0, kéo theo mọi phần tử của $O\setminus X$ có lợi ích 0. Dưới môđun cho $\mathrm{OPT}\le f(X\cup O) \le f(X)$.

*Trường hợp 2.* Gọi $r$ là bước đầu tiên mà $o^*$ không đủ tiền: $c(X_{r-1}) + c_{o^*} > B$. Đặt $X' = X_{r-1}\cup\{o^*\}$, coi $o^*$ là phần tử thứ $r$. Với mọi $i \le r$, phần tử thứ $i$ có tỷ số $\rho_i$ không nhỏ hơn tỷ số của mọi phần tử trong $O\setminus X_{i-1}$: khi $i<r$ vì $o^*$ của bước đó đủ tiền nên là một lựa chọn của thuật toán; khi $i=r$ theo định nghĩa của $o^*$. Do đó
$$\mathrm{OPT} - f(X_{i-1}) \le \sum_{o\in O\setminus X_{i-1}}\Delta_f(o\mid X_{i-1}) \le \rho_i\, c(O) \le \rho_i B = \frac{B}{c_i}\,[f(X_i)-f(X_{i-1})],$$
với $c_i$ là chi phí phần tử thứ $i$ và $X_r = X'$. Suy ra $\mathrm{OPT}-f(X_i) \le (1-\tfrac{c_i}{B})(\mathrm{OPT}-f(X_{i-1}))$, trong đó $0 < c_i\le B$. Nhân dồn, dùng $1-x\le e^{-x}$ và $c(X') > B$:
$$\mathrm{OPT}-f(X') \le e^{-c(X')/B}\,\mathrm{OPT} \le e^{-1}\,\mathrm{OPT}.$$
Dưới môđun cho $f(X')\le f(X_{r-1})+f(\{o^*\})$, và $\{o^*\}$ khả thi vì $o^*\in O$. Vậy một trong hai số hạng không nhỏ hơn $\tfrac12(1-\tfrac1e)\,\mathrm{OPT}$; thuật toán trả về giá trị không kém số lớn hơn. ∎

**Hằng số tốt hơn** *(trích dẫn, không chứng minh lại)*:

- Khuller–Moss–Naor (1999) phát biểu tỷ số $1-1/\sqrt e \approx 0{,}393$ cho chính thuật toán này. Tang và cộng sự (2021, [arXiv:2008.05391](https://arxiv.org/abs/2008.05391)) cho biết chứng minh gốc của hằng số này có lỗ hổng, và chứng minh lại với hằng số lớn hơn, $0{,}405$, cho mọi hàm dưới môđun đơn điệu. Nhãn `1-1/sqrt(e)` của chương trình dựa trên kết quả đó.
- Duyệt mọi tập khởi đầu gồm 3 phần tử rồi tham lam đạt $1-1/e$: Khuller–Moss–Naor (1999) cho hàm bao phủ, Sviridenko (2004) cho hàm dưới môđun đơn điệu tổng quát. Chi phí thêm một thừa số $O(|J|^3)$, nên chương trình chỉ cho phép khi $|J|\le 40$.

**Phạm vi.** Cần một kịch bản, $\lambda=0$, $\beta\in[0,1]$ và không có thêm giới hạn số trạm $K$. Ngoài phạm vi này chương trình không gắn nhãn bảo đảm.

## T3. Tính đúng của mô hình MILP và các cận

Biến $x_j\in\{0,1\}$, $z_i\in[0,1]$, $t_{jk}\in[0,1]$, $\eta\in\mathbb R$:

$$\begin{aligned}
\max\ \eta \quad \text{s.t.}\quad & \eta \le \textstyle\sum_i w_i^{(s)}z_i - \lambda\sum_{j<k}o_{jk}t_{jk} && \forall s\\
& z_i \le \textstyle\sum_j a_{ij}x_j,\qquad z_i\ge x_j\ (i\in P_j)\\
& t_{jk}\ge x_j+x_k-1,\quad t_{jk}\le x_j,\quad t_{jk}\le x_k\\
& \textstyle\sum_j c_jx_j\le B
\end{aligned}$$

### T3.1. Tuyến tính hóa *(chứng minh tại đây; kiểm chứng bằng Lean)*

**Mệnh đề 3 (phép hợp).** Với $x\in\{0,1\}^J$, các ràng buộc trên $z_i$ tương đương $z_i = \mathbb 1[m_i\ge1]$.

*Chứng minh.* Nếu có $j$ với $a_{ij}x_j=1$ thì $1 = x_j\le z_i\le1$. Nếu không thì $0\le z_i\le\sum_j a_{ij}x_j=0$. Chiều ngược lại thay trực tiếp. ∎ (Lean: `union_linearization`.)

**Mệnh đề 4 (Fortet).** Với $x,y\in\{0,1\}$: $\{t\ge x+y-1,\ t\le x,\ t\le y,\ t\ge0\} \iff t=xy$.

*Chứng minh.* Nếu $x=y=1$ thì $1\le t\le1$. Nếu một trong hai bằng 0 thì $0\le t\le0$. Cả hai trường hợp $t=xy$; chiều ngược lại thay trực tiếp. ∎ (Lean: `fortet`.)

Vậy với mỗi $x$ khả thi, $\eta$ lớn nhất đúng bằng mục tiêu của (P). Hệ quả: $z,t$ tự động nguyên nên khai báo liên tục là đủ.

### T3.2. Các ràng buộc có thể bỏ *(chứng minh tại đây)*

**Mệnh đề 5.** Bỏ $z_i\ge x_j$, $t_{jk}\le x_j$, $t_{jk}\le x_k$ không làm đổi giá trị tối ưu.

*Chứng minh.* Cố định $x$. Vế phải của ràng buộc $\eta$ không giảm theo $z$ (vì $w\ge0$) và không tăng theo $t$ (vì $\lambda o\ge0$), **đồng thời với mọi $s$**. Lựa chọn tốt nhất là $z_i=\min(1,m_i)=\mathbb 1[m_i\ge1]$ và $t_{jk}=\max(0,x_j+x_k-1)=x_jx_k$, đúng bằng giá trị trong mô hình đầy đủ. ∎

Chương trình dùng bản đầy đủ khi $|J|\le40$ và bản rút gọn ở quy mô quận. Test đối chứng chạy cả hai.

### T3.3. Phủ kép và gộp ô *(chứng minh tại đây)*

**Mệnh đề 6.** Với $0\le\beta\le1$ và ràng buộc $z^{(1)}_i+z^{(2)}_i\le m_i$, $0 \le z^{(2)}_i\le z^{(1)}_i\le1$, giá trị lớn nhất của $z^{(1)}_i+\beta z^{(2)}_i$ là $\mathbb 1[m_i\ge1]+\beta\mathbb 1[m_i\ge2]$, kể cả khi $z$ liên tục.

*Chứng minh.* $m_i=0$: giá trị 0. $m_i=1$: $z^{(1)}+\beta z^{(2)}\le z^{(1)}+z^{(2)}\le1$, đạt tại $(1,0)$. $m_i\ge2$: cận $1+\beta$ đạt tại $(1,1)$. ∎

Khi có ràng buộc phủ kép tối thiểu $\sum_iw_iz^{(2)}_i\ge\rho\sum_iw_i$, mệnh đề này **không còn đủ**: với $m_i=1$, điểm $(\tfrac12,\tfrac12)$ được tính nửa đơn vị phủ kép dù ô chỉ có một trạm. Vì vậy chương trình khai báo $z$ nguyên trong trường hợp đó.

**Mệnh đề 7.** Gộp các ô có cùng tập $\{j: i\in P_j\}$ và cộng trọng số theo từng kịch bản cho bài toán tương đương. *Chứng minh.* Các ô đó có cùng $m_i(S)$ với mọi $S$, nên phần đóng góp gộp được bằng tính phân phối; Jaccard được tính trước khi gộp. ∎

### T3.4. LB, UB, gap (M4) *(chứng minh tại đây)*

- **LB** luôn là $f(S)$ tính lại từ định nghĩa cho tập trạm trả về, sau khi kiểm tra tính khả thi; không lấy từ bộ giải. Vì $S$ khả thi nên $\mathrm{LB}\le\mathrm{OPT}$.
- **UB của MILP** là cận đối ngẫu của HiGHS, đúng trong sai số số học dấu phẩy động của bộ giải.
- **UB của tham lam và nhánh cận** dùng mệnh đề sau.

**Mệnh đề 8.** Với mọi $S\subseteq J$, đặt $\Delta_s(j) = F^\beta_s(S\cup\{j\})-F^\beta_s(S)$. Khi đó
$$\mathrm{OPT}\le\min_s\Bigl[F^\beta_s(S)+\max\Bigl\{\textstyle\sum_j\Delta_s(j)y_j:\ \sum_jc_jy_j\le B,\ 0\le y\le1\Bigr\}\Bigr].$$

*Chứng minh.* Với nghiệm tối ưu $O$ và mọi $s$: $\mathrm{OPT}\le F^\beta_s(O)\le F^\beta_s(S\cup O)\le F^\beta_s(S)+\sum_{o\in O}\Delta_s(o)$, bước đầu vì phạt không âm và min không vượt từng thành phần, bước cuối theo Hệ quả 1. Véctơ chỉ thị của $O$ khả thi cho bài ba lô liên tục. ∎

Có giới hạn $K$ trạm thì cũng được thay bằng tổng $K$ giá trị $\Delta_s$ lớn nhất. Trong nhánh cận, áp dụng cho phần ngân sách và số trạm còn lại, trừ phần phạt đã phát sinh (phạt chỉ tăng khi thêm trạm).

Khoảng cách: $\mathrm{gap}=(\mathrm{UB}-\mathrm{LB})/\max(10^{-9},|\mathrm{LB}|)$. Vì $\mathrm{LB}\le\mathrm{OPT}\le\mathrm{UB}$ nên khi $\mathrm{LB}>0$, nghiệm trả về cách tối ưu không quá gap tính theo LB.

## T4. Độ phức tạp bước tính vùng phục vụ

Gọi $V_R, E_R$ là số nút và số cung được xét trong bán kính $R$ (lấy cỡ lớn nhất qua các nguồn), $V_J$ là tập nút đường có trạm, $V_I$ là tập nút đường có ô gắn vào.

**Chiều trạm.** $d(i,j)$ đi **tới** trạm, nên chạy Dijkstra từ $j$ trên đồ thị chuyển vị, dừng ở $R$. Trọng số không âm nên nhãn lấy ra khỏi hàng đợi không giảm; bỏ nhãn vượt $R$ không ảnh hưởng tới nút có khoảng cách $\le R$, vì mọi nút trung gian trên đường ngắn nhất tới nút đó cũng có khoảng cách $\le R$.

- Với đống Fibonacci: $O\bigl(|V_J|(|E_R|+|V_R|\log|V_R|)\bigr)$.
- Bản cài đặt dùng `heapq` với xóa trễ: $O\bigl(|V_J|\,|E_R|\log|E_R|\bigr)$, kém hơn về tiệm cận nhưng nhanh trong thực tế vì đồ thị đường thưa ($|E_R| = O(|V_R|)$).

Thêm $O(|V|+|E|)$ để dựng đồ thị chuyển vị và $O(\sum_j|P_j|\log|P_j|)$ để ghi kết quả.

**Chiều nhu cầu (Dijkstra ngược).** Chạy từ mỗi nút trong $V_I$ trên đồ thị gốc: cùng biểu thức với $|V_I|$ thay cho $|V_J|$, cộng $O(|V_I||V_J|)$ để tra nhãn tại các nút trạm. Cả hai chiều tính cùng quan hệ $d(i,j)\le R$ nên cho cùng ma trận phủ.

**Khi nào chiều nhu cầu nhanh hơn.** Hai chiều có chi phí mỗi lần chạy cùng cỡ khi hình cầu thuận và ngược bán kính $R$ có kích thước tương đương, nên chiều nhu cầu thắng khi $|V_I|<|V_J|$. Gom ô theo nút đường làm giảm số nguồn từ $|I|$ xuống $|V_I|$, nhưng tự nó chưa đủ: cần $|V_I|<|V_J|$ chứ không chỉ $|V_I| < |I|$. Chương trình chọn chiều theo đúng tiêu chí này.

Ở ca nghiên cứu, $|V_I| = 5070 \gg |V_J| = 306$ nên chiều trạm được chọn. Số đo ở [`r8_routing_perf.md`](../benchmarks/results/r8_routing_perf.md).

## M5. Phạm vi kết luận

| Loại | Nội dung |
| --- | --- |
| **(a) Đã chứng minh** | Mệnh đề 1–8, Định lý 1–3. Định lý 1, Mệnh đề 3 và 4 có thêm bản Lean 4 không dùng `sorry`. Hằng số $1-1/\sqrt e$, $1-1/e$ (duyệt bộ 3) và cận của Feige là kết quả trích dẫn. |
| **(b) Đo trên dữ liệu thử** | Tỷ số tham lam/tối ưu, mức lợi của nghiệm bền vững, thời gian chạy. Chỉ đúng cho bộ dữ liệu, bán kính, ngân sách và máy đã ghi trong `benchmarks/results/`. |
| **(c) Giới hạn dữ liệu** | Xem dưới. |

- **Dân số** là ước lượng mô hình của WorldPop, không phải điều tra. Pixel khoảng 100 m được chia đều thành bốn ô khoảng 50 m; việc này làm mịn hình học của vùng phục vụ nhưng **không** thêm thông tin về phân bố dân số. Số pixel độc lập là 1.545.
- **Thời gian đi lại** là tĩnh, suy từ cấp đường với tốc độ giả định, không có dữ liệu tắc đường, đèn tín hiệu hay cấm rẽ. Kịch bản giờ cao điểm chỉ đổi *nhu cầu*, không đổi tốc độ.
- **Trọng số kịch bản và chi phí** là giả định có tham số công khai trong `meta.json`, không phải số khảo sát.
- **Bền vững** chỉ có nghĩa với các kịch bản đã liệt kê (N3). Không suy ra điều gì cho kịch bản khác.
- **Tối ưu** là tối ưu của mô hình trong sai số MIP đã khai báo, không phải tối ưu ngoài thực địa.

### Phạm vi của bản Lean

Các định lý được phát biểu trên vành giao hoán có thứ tự toàn phần bất kỳ (các lớp `Lean.Grind`), và có bản cụ thể trên ℚ (`fortet_rat`). Gói không phụ thuộc Mathlib nên không chứa kiểu ℝ; áp dụng cho ℝ cần các thể hiện lớp tương ứng từ Mathlib, việc này chưa được biên dịch ở đây. Tính đúng của **mã Python** không được chứng minh bằng Lean mà được kiểm thử.

## Tài liệu tham khảo

1. R. Church, C. ReVelle. *The maximal covering location problem.* Papers of the Regional Science Association 32, 1974.
2. G. Nemhauser, L. Wolsey, M. Fisher. *An analysis of approximations for maximizing submodular set functions—I.* Mathematical Programming 14, 1978.
3. U. Feige. *A threshold of ln n for approximating set cover.* Journal of the ACM 45(4), 1998.
4. S. Khuller, A. Moss, J. Naor. *The budgeted maximum coverage problem.* Information Processing Letters 70(1), 1999.
5. M. Sviridenko. *A note on maximizing a submodular set function subject to a knapsack constraint.* Operations Research Letters 32(1), 2004.
6. J. Tang, X. Tang, A. Lim, K. Han, C. Li, J. Yuan. *Revisiting modified greedy algorithm for monotone submodular maximization with a knapsack constraint.* Proc. ACM Meas. Anal. Comput. Syst. 5(1), 2021.
7. R. Fortet. *Applications de l'algèbre de Boole en recherche opérationnelle.* Revue Française de Recherche Opérationnelle 4, 1960.
