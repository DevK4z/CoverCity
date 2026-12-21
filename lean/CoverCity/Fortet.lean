/-!
# Định lý 2: tuyến tính hóa Fortet và tuyến tính hóa phép hợp

Phát biểu trên vành giao hoán có thứ tự toàn phần bất kỳ `α`, nên áp dụng được cho ℤ, ℚ
và cho ℝ (khi dùng cùng một thư viện có định nghĩa ℝ, ví dụ Mathlib).
-/
namespace CoverCity

open Lean.Grind

section
variable {α : Type _} [CommRing α] [LE α] [LT α] [Std.LawfulOrderLT α] [Std.IsLinearOrder α]
  [OrderedRing α]

/-- Với `x, y ∈ {0, 1}`: bốn bất đẳng thức Fortet tương đương với `t = x * y`. -/
theorem fortet {x y t : α} (hx : x = 0 ∨ x = 1) (hy : y = 0 ∨ y = 1) :
    (x + y - 1 ≤ t ∧ t ≤ x ∧ t ≤ y ∧ 0 ≤ t) ↔ t = x * y := by
  rcases hx with rfl | rfl <;> rcases hy with rfl | rfl <;> constructor <;> grind

/-- Tổng của một danh sách, định nghĩa trực tiếp để không phụ thuộc thư viện ngoài. -/
def total : List α → α
  | [] => 0
  | x :: xs => x + total xs

omit [LE α] [LT α] [Std.LawfulOrderLT α] [Std.IsLinearOrder α] [OrderedRing α] in
theorem total_eq_zero {xs : List α} (h : ∀ x ∈ xs, x = 0) : total xs = 0 := by
  induction xs with
  | nil => rfl
  | cons a xs ih =>
    have ha := h a (by simp)
    have := ih fun x hx => h x (by simp [hx])
    simp only [total]; grind

theorem total_nonneg {xs : List α} (h : ∀ x ∈ xs, x = 0 ∨ x = 1) : 0 ≤ total xs := by
  induction xs with
  | nil => simp only [total]; grind
  | cons a xs ih =>
    have ha := h a (by simp)
    have := ih fun x hx => h x (by simp [hx])
    simp only [total]; rcases ha with rfl | rfl <;> grind

theorem one_le_total {xs : List α} (h : ∀ x ∈ xs, x = 0 ∨ x = 1) (h1 : (1 : α) ∈ xs) :
    1 ≤ total xs := by
  induction xs with
  | nil => simp at h1
  | cons a xs ih =>
    have hr : ∀ x ∈ xs, x = 0 ∨ x = 1 := fun x hx => h x (by simp [hx])
    have h0 := total_nonneg hr
    have ha := h a (by simp)
    simp only [total]
    rcases List.mem_cons.mp h1 with e | e
    · subst e; grind
    · have := ih hr e
      rcases ha with rfl | rfl <;> grind

open Classical in
/-- Tuyến tính hóa phép hợp với số trạm bất kỳ: `xs` là các giá trị `x_j` của những trạm phủ
ô `i`. Các ràng buộc `z ≥ x_j`, `z ≤ ∑ x_j`, `0 ≤ z ≤ 1` xác định duy nhất `z = 1[∃ j, x_j = 1]`. -/
theorem union_linearization {xs : List α} {z : α} (h : ∀ x ∈ xs, x = 0 ∨ x = 1) :
    ((∀ x ∈ xs, x ≤ z) ∧ z ≤ total xs ∧ 0 ≤ z ∧ z ≤ 1) ↔ z = if (1 : α) ∈ xs then 1 else 0 := by
  by_cases h1 : (1 : α) ∈ xs
  · have ht := one_le_total h h1
    simp only [h1, ite_true]
    constructor
    · rintro ⟨a, _, _, d⟩
      have := a 1 h1
      grind
    · rintro rfl
      refine ⟨fun x hx => ?_, ht, ?_, ?_⟩
      · rcases h x hx with rfl | rfl <;> grind
      all_goals grind
  · have h0 : ∀ x ∈ xs, x = 0 := fun x hx => (h x hx).resolve_right fun e => h1 (e ▸ hx)
    have ht := total_eq_zero h0
    simp only [h1, ite_false]
    constructor
    · rintro ⟨_, b, c, _⟩; grind
    · rintro rfl
      refine ⟨fun x hx => ?_, ?_, ?_, ?_⟩
      · have := h0 x hx; grind
      all_goals grind
end

/-- Trường hợp hữu tỉ, phát biểu cụ thể. -/
theorem fortet_rat {x y t : Rat} (hx : x = 0 ∨ x = 1) (hy : y = 0 ∨ y = 1) :
    (x + y - 1 ≤ t ∧ t ≤ x ∧ t ≤ y ∧ 0 ≤ t) ↔ t = x * y := fortet hx hy

end CoverCity
