import os, sys, tempfile

# point to a fresh temp DB before importing server
_tmp = tempfile.mktemp(suffix=".db")
os.environ["DEDUP_DB"] = _tmp

import server
server.set_db_path(_tmp)
server.set_safe_halt(False)

def fresh():
    server.set_db_path(tempfile.mktemp(suffix=".db"))
    server.set_safe_halt(False)

# Verify that the two near-duplicate strings actually produce a small hamming
# distance under our simhash, so the test is meaningful.
def _debug_simhash():
    base = "the quick brown fox jumps over the lazy dog"
    near = "the quick brown fox jumps over the lazy cat"
    far  = "completely different text about machine learning and neural networks"
    h_base = server._simhash(base)
    h_near = server._simhash(near)
    h_far  = server._simhash(far)
    d_near = server._hamming(h_base, h_near)
    d_far  = server._hamming(h_base, h_far)
    print(f"[debug] hamming(base, near)={d_near}  hamming(base, far)={d_far}  threshold={server.SIMHASH_THRESHOLD}")
    assert d_near <= server.SIMHASH_THRESHOLD, (
        f"SimHash threshold too tight: hamming(base,near)={d_near} > {server.SIMHASH_THRESHOLD}. "
        f"Increase SIMHASH_THRESHOLD in server.py."
    )
    assert d_far > server.SIMHASH_THRESHOLD, (
        f"SimHash threshold too loose: hamming(base,far)={d_far} <= {server.SIMHASH_THRESHOLD}. "
        f"Decrease SIMHASH_THRESHOLD in server.py."
    )

_debug_simhash()

# (1) exact HIT
fresh()
r1 = server.deduplicate_inference_state("hello world", "result_A")
assert r1["status"] == "MISS", f"Expected MISS got {r1}"
r2 = server.deduplicate_inference_state("hello world", "result_A")
assert r2["status"] == "HIT" and r2["type"] == "exact", f"Expected exact HIT got {r2}"
assert r2["hit_count"] == 1

# (2) semantic HIT (hamming <= SIMHASH_THRESHOLD)
fresh()
base = "the quick brown fox jumps over the lazy dog"
near = "the quick brown fox jumps over the lazy cat"
s1 = server.deduplicate_inference_state(base, "base_result")
assert s1["status"] == "MISS"
s2 = server.deduplicate_inference_state(near, "near_result")
assert s2["status"] == "HIT" and s2["type"] == "semantic", f"Expected semantic HIT got {s2}"

# (3) RTL INT8 feedback
fresh()
m = server.deduplicate_inference_state("rtl test input", "rtl_result")
sid = m["state_id"]
fb = server.record_rtl_int8_feedback(sid, -42)
assert fb["status"] == "ok"
assert fb["int8_val"] == -42
bad = server.record_rtl_int8_feedback(sid, 200)
assert bad["status"] == "error"

# (4) SAFE_HALT blocks writes
fresh()
server.trigger_safe_halt("test halt")
assert server.SAFE_HALT is True
try:
    server.deduplicate_inference_state("blocked input", "x")
    assert False, "Should have raised"
except RuntimeError as e:
    assert "SAFE_HALT" in str(e)
try:
    server.record_rtl_int8_feedback(1, 5)
    assert False, "Should have raised"
except RuntimeError:
    pass
server.set_safe_halt(False)

# (5) DRAM reduction rate >= 35%
fresh()
server.deduplicate_inference_state("unique_seed", "r0")
for i in range(6):
    server.deduplicate_inference_state("unique_seed", "r0")
stats = server.get_energy_savings_stats()
assert stats["dram_reduction_pct"] >= 35.0, f"Rate too low: {stats}"
assert stats["target_35pct_met"] is True

print("ALL_TESTS_PASSED")
