/-!
# Định lý 1: hàm bao phủ có trọng số đơn điệu và dưới môđun

`I` là danh sách ô nhu cầu, `w i ≥ 0` là trọng số, `P j i` nghĩa là "ô `i` thuộc vùng phục vụ
của trạm `j`". Tập trạm là vị từ `S : J → Prop`, nên không cần giả thiết hữu hạn trên `J`.
-/
namespace CoverCity

open Lean.Grind Classical

variable {α : Type _} [CommRing α] [LE α] [LT α] [Std.LawfulOrderLT α] [Std.IsLinearOrder α]
  [OrderedRing α] {I J : Type _}

/-- Ô `i` được phủ bởi tập trạm `S`. -/
def Covered (P : J → I → Prop) (S : J → Prop) (i : I) : Prop := ∃ j, S j ∧ P j i

/-- `S ∪ {x}`. -/
def insertS (S : J → Prop) (x : J) : J → Prop := fun j => S j ∨ j = x

/-- `F(S) = ∑_{i ∈ I} w_i · 1[∃ j ∈ S, i ∈ P_j]`. -/
noncomputable def F (w : I → α) (P : J → I → Prop) (cells : List I) (S : J → Prop) : α :=
  match cells with
  | [] => 0
  | i :: rest => (if Covered P S i then w i else 0) + F w P rest S

theorem covered_insert (P : J → I → Prop) (S : J → Prop) (x : J) (i : I) :
    Covered P (insertS S x) i ↔ Covered P S i ∨ P x i := by
  constructor
  · rintro ⟨j, hj | rfl, hp⟩
    · exact Or.inl ⟨j, hj, hp⟩
    · exact Or.inr hp
  · rintro (⟨j, hj, hp⟩ | hp)
    · exact ⟨j, Or.inl hj, hp⟩
    · exact ⟨x, Or.inr rfl, hp⟩

theorem covered_mono {P : J → I → Prop} {A B : J → Prop} (h : ∀ j, A j → B j) {i : I} :
    Covered P A i → Covered P B i := fun ⟨j, hj, hp⟩ => ⟨j, h j hj, hp⟩

omit [LE α] [LT α] [Std.LawfulOrderLT α] [Std.IsLinearOrder α] [OrderedRing α] in
/-- `F(∅) = 0`. -/
theorem F_empty (w : I → α) (P : J → I → Prop) (cells : List I) :
    F w P cells (fun _ => False) = 0 := by
  induction cells with
  | nil => rfl
  | cons i rest ih =>
    have : ¬ Covered P (fun _ => False) i := fun ⟨_, h, _⟩ => h
    simp only [F, this, ite_false, ih]
    grind

/-- Đơn điệu: `A ⊆ B → F(A) ≤ F(B)`. -/
theorem F_mono {w : I → α} (hw : ∀ i, 0 ≤ w i) (P : J → I → Prop) (cells : List I)
    {A B : J → Prop} (h : ∀ j, A j → B j) : F w P cells A ≤ F w P cells B := by
  induction cells with
  | nil => simp only [F]; grind
  | cons i rest ih =>
    have hc := @covered_mono I J P A B h i
    have := hw i
    simp only [F]
    by_cases ha : Covered P A i <;> by_cases hb : Covered P B i <;> simp only [ha, hb, ite_true, ite_false]
    all_goals grind

/-- Dưới môđun: `A ⊆ B → F(A ∪ {x}) - F(A) ≥ F(B ∪ {x}) - F(B)`. -/
theorem F_submodular {w : I → α} (hw : ∀ i, 0 ≤ w i) (P : J → I → Prop) (cells : List I)
    {A B : J → Prop} (h : ∀ j, A j → B j) (x : J) :
    F w P cells (insertS B x) - F w P cells B ≤ F w P cells (insertS A x) - F w P cells A := by
  induction cells with
  | nil => simp only [F]; grind
  | cons i rest ih =>
    have hc := @covered_mono I J P A B h i
    have := hw i
    simp only [F, covered_insert]
    by_cases ha : Covered P A i <;> by_cases hb : Covered P B i <;> by_cases hx : P x i <;>
      simp only [ha, hb, hx, or_true, or_false, ite_true, ite_false]
    all_goals grind

end CoverCity
