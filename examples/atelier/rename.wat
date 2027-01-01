;; Rename only the selected UTF-8 token "old" to "sum". Return -1 for no edit.
(module
  (func (export "edit_v1") (param i64 i64 i64 i64 i64 i64 i64 i64 i64) (result i64)
    i64.const 0x03000000006d7573
    i64.const -1
    local.get 0 i64.const 3 i64.eq
    local.get 1 i64.const 0x646c6f i64.eq
    i32.and select))
