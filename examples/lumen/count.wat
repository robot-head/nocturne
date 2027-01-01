;; A closed Wasm guest. Load the number of iterations from initialized
;; memory, compute a running sum and send it through a checked table call.
(module
  (type $finish (func (param i32) (result i32)))
  (memory 1 1)
  (table 1 1 funcref)
  (func $answer (type $finish) (param i32) (result i32)
    local.get 0)
  (elem (i32.const 0) $answer)
  (data (i32.const 0) "\06")
  (func (export "main") (param $step i32) (result i32)
    (local $remaining i32)
    i32.const 0 i32.load8_u local.set $remaining
    (loop $add
      i32.const 8
      i32.const 8 i32.load
      local.get $step i32.add i32.store
      local.get $remaining i32.const 1 i32.sub local.tee $remaining
      br_if $add)
    i32.const 8 i32.load
    i32.const 0 call_indirect (type $finish)))
