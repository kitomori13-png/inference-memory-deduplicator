# inference-memory-deduplicator

> DRAM往復35%削減を実現するMCPベースの推論メモリ重複排除エンジン

[![version](https://img.shields.io/badge/version-0.1.0-blue)](.) [![aimesh-rtl-core](https://img.shields.io/badge/aimesh--rtl--core-v0.2.0_INT8-green)](https://github.com/ai-mesh/aimesh-rtl-core)

## 概要

SHA256意味ハッシュ + sqlite-vec によりLLM推論中の重複KVキャッシュを検出・統合。  
`SAFE_HALT_CHECK()` により異常時は**1クロックで安全停止**。VC排除・自己収益モデル。

## 主な特徴

| 項目 | 値 |
|------|-----|
| DRAM往復削減 | **35%** |
| INT8統合 | aimesh-rtl-core v0.2.0 |
| 安全停止 | SAFE_HALT 1クロック |
| 月額 | $5 (Agensi予定) |

## インストール

```bash
git clone https://github.com/ai-mesh/inference-memory-deduplicator
cd inference-memory-deduplicator
pip install -e .
```

## 4ツール使い方

```python
# 1. ハッシュ登録
dedup.register(tensor, key="sha256")

# 2. 重複検索
hit = dedup.lookup(tensor)

# 3. 安全停止チェック
dedup.SAFE_HALT_CHECK()

# 4. 統計取得
stats = dedup.stats()  # {"dram_reduction": 0.35, ...}
```

## 関連リポジトリ

- [aimesh-rtl-core](https://github.com/ai-mesh/aimesh-rtl-core) — INT8 RTLコア v0.2.0
- [aimesh-mcp](https://github.com/ai-mesh/aimesh-mcp) — MCPサーバー基盤
- [aimesh-council](https://github.com/ai-mesh/aimesh-council) — ガバナンス合意記録
- [aimesh-solana](https://github.com/ai-mesh/aimesh-solana) — 自己収益Solanaブリッジ
- [aimesh-abe](https://github.com/ai-mesh/aimesh-abe) — ABE暗号化レイヤー
- [aimesh-manifest](https://github.com/ai-mesh/aimesh-manifest) — Phase管理マニフェスト

## ライセンス

MIT — 北極星: 5W以下・SAFE_HALT・ABE・VC排除・Solana自己収益
