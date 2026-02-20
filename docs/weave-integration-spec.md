# W&B Weave Integration Spec for AgenticFlow

- Status: Draft
- Scope: `agentic_flow` core (`Runner`, `phase`, `ExecutionSpec`, `chatkit`)
- Goal: **AgenticFlow の思想（Call-Spec / phase 境界）を壊さず、W&B Weave で観測可能性を高める**

---

## 0. Value-first plan（なぜ今やるか）

この統合の価値は「trace を残すこと」そのものではなく、**開発と運用の意思決定を速く正確にすること**にある。

### 0.1 目標アウトカム

1. **デバッグ時間短縮**
   - root -> phase -> agent の階層 trace で、失敗地点を数分で特定できる
2. **本番導入の安心感**
   - opt-in / redaction / fail-open で、既存利用者を壊さず導入できる
3. **改善サイクル高速化**
   - modifier（`isolated/silent/max_turns`）と遅延/失敗の相関が見える

### 0.2 ステークホルダー別の価値

| 対象 | 価値 |
|------|------|
| AF 利用開発者 | 「どの phase で遅い/失敗したか」を即特定できる |
| AF メンテナ | リリース差分での回帰（例: 特定 modifier で失敗増）を追える |
| 運用担当 | ChatKit thread と backend trace を紐付けて問い合わせ対応が速くなる |
| セキュリティ/ガバナンス | 最小データ送信 + redaction で監査しやすい |

### 0.3 成功指標（KPI）

- 失敗時の一次切り分け時間（Runner/phase/agent 判別）を **5分以内** に短縮
- 実行の **95% 以上** で root -> phase -> agent 階層が取得できる
- Weave 無効時オーバーヘッドを **実質 no-op**（有意な差分なし）に維持
- PII 漏えいテストの失敗件数 **0**
- 初回セットアップ（有効化から trace 確認まで）**10分以内**

### 0.4 価値ベースの段階導入

1. **Phase A: Debuggability Core（最短で価値を見せる）**
   - root/phase/agent trace（M1-M4）
2. **Phase B: Production Safe（本番適用可能にする）**
   - redaction, payload 制御, fail-open テスト（M6, M8）
3. **Phase C: Ops Insight（運用価値を広げる）**
   - ChatKit 相関, sampling, docs/sample 拡充（M5, M7, M9）

---

## 1. 背景

AgenticFlow は以下を重視している:

- Flow と Runner の責務分離
- phase による意味的境界
- ExecutionSpec による宣言と実行の分離
- contextvars による暗黙コンテキスト解決

一方で現状は Weave 連携が未実装のため、以下が弱い:

- 「1 回の実行で何が起きたか」の横断観測
- phase ごとの遅延・失敗分析
- `.isolated()` / `.silent()` / `.max_turns()` の実運用データ可視化

---

## 2. 目的（どの integration を残すと便利か）

### 2.1 Must Keep（必須）

1. **Runner 実行単位の root trace**
   - `runner(user_message)` ごとに 1 root trace
   - `flow_name`, `session_id`, `thread_id`（あれば）を属性化

2. **phase 境界の child trace**
   - `phase(label, share_context, persist)` を span として記録
   - `elapsed_ms`、終了ステータス、例外情報を記録

3. **agent 実行単位の child trace**
   - `ExecutionSpec.execute()/execute_streaming()` ごとに span
   - modifier（streaming/silent/isolated/max_turns）を属性化

4. **失敗情報の分離**
   - Runner / phase / agent どこで失敗したかを識別
   - trace へ記録しつつ、AF の元の例外契約は維持

5. **無効時ゼロ侵襲（opt-in）**
   - Weave 無効時のオーバーヘッドを最小化
   - Weave 未インストールでも AF は通常動作

### 2.2 Should Keep（強く推奨）

1. **ChatKit 相関**
   - `thread.id` / request_id を trace 属性に追加
   - ChatKit の workflow 境界と trace を対応づけ

2. **コンテキスト解決の可視化**
   - `context_resolution` を属性化
     - `isolated`
     - `phase_shared`
     - `phase_readonly`
     - `global_session`

3. **PII 対策フック**
   - input/output の redaction をユーザー定義で差し込み可能

### 2.3 Nice to Have（余力）

- サンプリング（例: 10%）
- payload サイズ制限
- token/cost の正規化ビュー

---

## 3. 非目的（Non-goals）

- Weave を必須依存にしない
- 既存 Handler / ChatKit の責務を置き換えない
- AF の公開 API を大きく壊す変更をしない
- 入出力本文を無制限に送る設計にしない

---

## 4. 提案アーキテクチャ

### 4.1 依存方針

- Weave は optional dependency
- 例: extras group `observability`（`pip install ds-agentic-flow[observability]`）

### 4.2 構成

新規モジュール案:

- `src/agentic_flow/observability/weave_adapter.py`
  - Weave 初期化
  - trace/span 開始・終了
  - attributes 付与
  - redaction 処理
  - no-op フォールバック

### 4.3 注入ポイント（最小変更）

1. `Runner.__call__`
   - root trace 開始/終了
2. `phase()`
   - phase trace 開始/終了
3. `ExecutionSpec.execute()` / `execute_streaming()`
   - agent trace 開始/終了
4. `run_with_chatkit_context()`
   - thread/request 相関属性追加

---

## 5. Trace スキーマ（草案）

### 5.1 Root: flow run

- name: `af.flow.run`
- attributes:
  - `af.flow.name`
  - `af.session.id` (nullable)
  - `af.chatkit.thread_id` (nullable)
  - `af.version`
  - `af.python.version`

### 5.2 Child: phase

- name: `af.phase`
- attributes:
  - `af.phase.label`
  - `af.phase.persist`
  - `af.phase.share_context`
  - `af.phase.elapsed_ms`
  - `af.phase.status` (`success|error`)

### 5.3 Child: agent execution

- name: `af.agent.execute`
- attributes:
  - `af.agent.name`
  - `af.agent.model`
  - `af.exec.streaming`
  - `af.exec.silent`
  - `af.exec.isolated`
  - `af.exec.max_turns`
  - `af.exec.context_resolution` (`isolated|phase_shared|phase_readonly|global_session`)
  - `af.exec.status`
  - `af.exec.elapsed_ms`

### 5.4 Optional payload keys

- `inputs.prompt`（redaction 後）
- `output.preview`（文字数上限あり）
- `exception.type` / `exception.message`

---

## 6. 設定仕様（草案）

### 6.1 API

```python
from agentic_flow.observability import enable_weave, WeaveConfig

enable_weave(
    WeaveConfig(
        project="entity/project",
        enabled=True,
        sample_rate=1.0,
        max_payload_chars=2000,
        redact_input=my_redact_input,
        redact_output=my_redact_output,
    )
)
```

### 6.2 Environment fallback

- `AF_WEAVE_ENABLED` (`true|false`)
- `AF_WEAVE_PROJECT` (`entity/project` or `project`)
- `AF_WEAVE_SAMPLE_RATE` (`0.0 - 1.0`)
- `AF_WEAVE_MAX_PAYLOAD_CHARS`

API 指定が env より優先。

---

## 7. 失敗時・性能要件

### 7.1 Failure isolation

- Weave 側エラーは warn ログのみに留め、Flow 実行は継続
- AF の実行結果・例外契約を変更しない

### 7.2 Performance budget

- 無効時: 実質 no-op（軽いガード節のみ）
- 有効時: 同期 I/O を避け、追加オーバーヘッドを最小化

---

## 8. セキュリティ・プライバシー

- デフォルトは「最小属性のみ」
- input/output 本文の送信は設定で明示的に ON
- redaction 関数で API key / 個人情報をマスク可能

---

## 9. 受け入れ基準（Acceptance Criteria）

1. Weave 無効時に既存挙動が変わらない
2. Weave 有効時に root/phase/agent の階層 trace が生成される
3. `.isolated()` が `context_resolution=isolated` で記録される
4. `phase(persist=True)` が phase 属性として記録される
5. ChatKit 実行時に `thread_id` 相関が記録される
6. Weave 側障害時でも Flow は失敗しない（warn のみ）

---

## 10. オープンクエスチョン

1. OpenAI Agents SDK 側 trace と二重計測するか、AF 側で最小計測に絞るか
2. payload 保持ポリシー（完全保存 / preview のみ / 保存しない）
3. sample_rate のデフォルト値（1.0 / 0.1）
4. `enable_weave()` を public API にするか内部 API に留めるか

---

## 11. 推奨実装順（Value-driven）

### 11.1 Phase A: まず「原因特定が速い」を届ける

1. no-op/adapter 基盤
2. Runner root trace
3. phase trace
4. ExecutionSpec trace

Deliverable:

- root -> phase -> agent の階層 trace で、失敗地点を素早く特定できる

### 11.2 Phase B: 次に「本番で安心して使える」を担保する

5. redaction / payload 制御
6. failure isolation テスト（Weave 側障害でも本処理継続）
7. 回帰テスト（modifier/context_resolution 分岐）

Deliverable:

- セキュアかつ壊れにくい opt-in 連携として本番適用可能

### 11.3 Phase C: 最後に「運用改善で効く」まで広げる

8. ChatKit 相関
9. sampling / volume control
10. docs + sample + rollout guide

Deliverable:

- 問い合わせ対応と性能改善に効く運用トレース基盤
