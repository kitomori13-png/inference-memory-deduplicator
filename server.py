import sqlite3, hashlib, json, os, time, struct

DB_PATH = os.environ.get("DEDUP_DB", "dedup.db")
SAFE_HALT = False

try:
    from mcp.server.fastmcp import FastMCP
    mcp = FastMCP("inference-memory-deduplicator")
    tool = mcp.tool
except ImportError:
    class _MCP:
        def tool(self, f): return f
    mcp = _MCP()
    tool = mcp.tool

def set_db_path(path: str):
    global DB_PATH
    DB_PATH = path

def _conn():
    c = sqlite3.connect(DB_PATH, isolation_level=None, check_same_thread=False)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA synchronous=NORMAL")
    c.execute("""CREATE TABLE IF NOT EXISTS states(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sha256 TEXT NOT NULL,
        simhash INTEGER NOT NULL,
        input_text TEXT NOT NULL,
        result TEXT,
        rtl_int8 INTEGER,
        hit_count INTEGER DEFAULT 0,
        created_at REAL NOT NULL
    )""")
    c.execute("CREATE INDEX IF NOT EXISTS idx_sha ON states(sha256)")
    c.execute("""CREATE TABLE IF NOT EXISTS rtl_feedback(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        state_id INTEGER,
        int8_val INTEGER,
        ts REAL
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS halt_log(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        reason TEXT,
        ts REAL
    )""")
    return c

def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()

def _simhash(text: str) -> int:
    """
    64-bit SimHash using word-level and bigram features.
    Returns a signed 64-bit integer so it fits in SQLite INTEGER.
    """
    v = [0] * 64
    text_lower = text.lower()

    tokens = text_lower.split()

    # Word-level features
    for tok in tokens:
        h = int(hashlib.md5(tok.encode()).hexdigest(), 16) & ((1 << 64) - 1)
        for i in range(64):
            v[i] += 1 if (h >> i) & 1 else -1

    # Word bigram features
    for i in range(len(tokens) - 1):
        bigram = tokens[i] + "_" + tokens[i+1]
        h = int(hashlib.md5(bigram.encode()).hexdigest(), 16) & ((1 << 64) - 1)
        for j in range(64):
            if (h >> j) & 1:
                v[j] += 1
            else:
                v[j] -= 1

    # Build unsigned 64-bit integer
    bits = sum(1 << i for i in range(64) if v[i] > 0)
    bits &= 0xFFFFFFFFFFFFFFFF

    # Convert to signed 64-bit integer for SQLite compatibility
    if bits >= (1 << 63):
        bits -= (1 << 64)
    return bits

def _hamming(a: int, b: int) -> int:
    # XOR then count bits; handle negative (signed) values by masking to 64 bits
    return bin((a & 0xFFFFFFFFFFFFFFFF) ^ (b & 0xFFFFFFFFFFFFFFFF)).count('1')

# Semantic similarity threshold: number of differing bits allowed.
SIMHASH_THRESHOLD = 15

def SAFE_HALT_CHECK():
    if SAFE_HALT:
        raise RuntimeError("SAFE_HALT active: write blocked")

def set_safe_halt(state: bool):
    global SAFE_HALT
    SAFE_HALT = state

@tool
def deduplicate_inference_state(input_text: str, result: str = "") -> dict:
    SAFE_HALT_CHECK()
    sha = _sha256(input_text)
    sim = _simhash(input_text)
    c = _conn()
    row = c.execute("SELECT id,result,hit_count FROM states WHERE sha256=?", (sha,)).fetchone()
    if row:
        c.execute("BEGIN IMMEDIATE")
        c.execute("UPDATE states SET hit_count=hit_count+1 WHERE id=?", (row[0],))
        c.execute("COMMIT")
        return {"status":"HIT","type":"exact","state_id":row[0],"result":row[1],"hit_count":row[2]+1}
    rows = c.execute("SELECT id,simhash,result,hit_count FROM states").fetchall()
    for r in rows:
        if _hamming(sim, r[1]) <= SIMHASH_THRESHOLD:
            c.execute("BEGIN IMMEDIATE")
            c.execute("UPDATE states SET hit_count=hit_count+1 WHERE id=?", (r[0],))
            c.execute("COMMIT")
            return {"status":"HIT","type":"semantic","state_id":r[0],"result":r[2],"hit_count":r[3]+1}
    c.execute("BEGIN IMMEDIATE")
    cur = c.execute(
        "INSERT INTO states(sha256,simhash,input_text,result,hit_count,created_at) VALUES(?,?,?,?,0,?)",
        (sha, sim, input_text, result, time.time())
    )
    sid = cur.lastrowid
    c.execute("COMMIT")
    return {"status":"MISS","type":"none","state_id":sid,"result":result,"hit_count":0}

@tool
def record_rtl_int8_feedback(state_id: int, int8_val: int) -> dict:
    SAFE_HALT_CHECK()
    if not (-128 <= int8_val <= 127):
        return {"status":"error","msg":"int8 out of range"}
    c = _conn()
    c.execute("BEGIN IMMEDIATE")
    c.execute("UPDATE states SET rtl_int8=? WHERE id=?", (int8_val, state_id))
    c.execute("INSERT INTO rtl_feedback(state_id,int8_val,ts) VALUES(?,?,?)",
              (state_id, int8_val, time.time()))
    c.execute("COMMIT")
    return {"status":"ok","state_id":state_id,"int8_val":int8_val}

@tool
def trigger_safe_halt(reason: str = "manual") -> dict:
    set_safe_halt(True)
    c = _conn()
    c.execute("BEGIN IMMEDIATE")
    c.execute("INSERT INTO halt_log(reason,ts) VALUES(?,?)", (reason, time.time()))
    c.execute("COMMIT")
    return {"status":"HALTED","reason":reason}

@tool
def get_energy_savings_stats() -> dict:
    c = _conn()
    total = c.execute("SELECT COUNT(*) FROM states").fetchone()[0]
    hits  = c.execute("SELECT COALESCE(SUM(hit_count),0) FROM states").fetchone()[0]
    total_req = total + hits
    rate = round(hits / total_req * 100, 2) if total_req else 0.0
    target_met = rate >= 35.0
    return {"total_unique":total,"total_hits":hits,"total_requests":total_req,
            "dram_reduction_pct":rate,"target_35pct_met":target_met}

if __name__ == "__main__":
    mcp.run()
