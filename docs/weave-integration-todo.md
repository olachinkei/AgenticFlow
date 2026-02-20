# W&B Weave Integration Todo for AgenticFlow

- Scope: `docs/weave-integration-spec.md` に基づく実装タスク
- Priority: P0（必須）/ P1（推奨）/ P2（余力）

---

## Value checkpoints（価値が伝わる節目）

### Checkpoint A: Debuggability Core（最短で価値を体感）

対象マイルストーン: **M1 + M2 + M3 + M4**

期待価値:

- 「遅い/失敗した理由」を root -> phase -> agent で追える
- `.isolated()` や `max_turns` が実行結果とどう関係するか見える

Demo シナリオ:

- [ ] 意図的に phase 内で失敗させ、失敗箇所が 5 分以内に特定できる

### Checkpoint B: Production Safe（本番運用に載せられる）

対象マイルストーン: **M6 + M8（failure/no-op系）**

期待価値:

- Weave 側の障害で本処理が止まらない
- 機密情報をデフォルトで送らない

Demo シナリオ:

- [ ] Weave 側例外を発生させても Flow は成功する
- [ ] redaction 設定で API key が trace に残らない

### Checkpoint C: Ops Insight（運用改善に効く）

対象マイルストーン: **M5 + M7 + M9**

期待価値:

- ChatKit thread と trace の相関で問い合わせ対応が速くなる
- sampling で運用コストをコントロールできる

Demo シナリオ:

- [ ] ChatKit UI の1会話を Weave 側で thread 単位に追える

---

## M0. 合意と前提整理（P0）

- [ ] Weave 連携を **opt-in** にする方針で合意
- [ ] trace に残すデータ最小セットを確定
- [ ] PII/redaction ポリシーを確定
- [ ] `project` 命名規則（`entity/project`）を確定

Done when:

- [ ] Spec のレビュー承認が取れている

---

## M1. 基盤（adapter + no-op）（P0）

- [ ] `src/agentic_flow/observability/` を新設
- [ ] `weave_adapter.py` を追加（有効/無効を吸収）
- [ ] no-op 実装を追加（Weave 未導入でも動作）
- [ ] `WeaveConfig`（dataclass）を定義
- [ ] `enable_weave()` の公開可否を決めて実装

Done when:

- [ ] Weave 無効時、既存 API の挙動差分なし
- [ ] Weave 未インストール環境で ImportError が出ない

---

## M2. Runner 連携（root trace）（P0）

- [ ] `Runner.__call__` の前後で root trace 開始/終了
- [ ] `af.flow.name`, `af.session.id` を属性化
- [ ] 例外時ステータス `error` を属性化

Done when:

- [ ] `await runner("...")` 1 回で root trace 1 件

---

## M3. phase 連携（phase trace）（P0）

- [ ] `phase()` 開始時に phase trace を開始
- [ ] `label/share_context/persist` を属性化
- [ ] `elapsed_ms` と `status` を終了時に記録
- [ ] 例外時でも close されることを保証

Done when:

- [ ] phase ごとに独立 span が見える
- [ ] ネストした phase が階層で見える

---

## M4. ExecutionSpec 連携（agent trace）（P0）

- [ ] `execute()` で agent trace を記録
- [ ] `execute_streaming()` で agent trace を記録
- [ ] modifier 属性を追加
  - [ ] `streaming`
  - [ ] `silent`
  - [ ] `isolated`
  - [ ] `max_turns`
- [ ] `context_resolution` 属性を追加
  - [ ] `isolated`
  - [ ] `phase_shared`
  - [ ] `phase_readonly`
  - [ ] `global_session`

Done when:

- [ ] 1 agent call = 1 span が取れる
- [ ] `.isolated()` が正しく可視化される

---

## M5. ChatKit 相関（P1）

- [ ] `run_with_chatkit_context()` で `thread.id` を属性化
- [ ] request correlation ID（あれば）を属性化
- [ ] phase ラベルと ChatKit workflow 境界の対応を文書化

Done when:

- [ ] ChatKit UI と Weave trace を thread 単位で追える

---

## M6. Data hygiene（P0）

- [ ] `redact_input` / `redact_output` フックを追加
- [ ] payload 最大長制御（`max_payload_chars`）
- [ ] 本文ログの ON/OFF フラグ（デフォルト OFF）を追加

Done when:

- [ ] 秘匿情報がデフォルトで送信されない

---

## M7. Sampling & volume control（P1）

- [ ] `sample_rate` を実装
- [ ] 高頻度イベントの間引き方針を実装
- [ ] サンプリング戦略を docs に明記

Done when:

- [ ] 負荷試験で過剰イベントが抑制される

---

## M8. テスト（P0）

- [ ] Unit: Weave 無効時 no-op
- [ ] Unit: Weave 有効時 root/phase/agent span
- [ ] Unit: `context_resolution` 分岐
- [ ] Unit: `.silent()`（実行はされるが可視化しない）
- [ ] Unit: `.isolated()`（Session 非依存）
- [ ] Integration: ChatKit 連携時の thread 相関
- [ ] Failure test: Weave 例外時に本処理継続

Done when:

- [ ] 主要分岐の回帰テストが追加される

---

## M9. ドキュメント / サンプル（P0）

- [ ] `docs/en/guides/weave.md`（または同等）を追加
- [ ] 最小サンプル（CLI）を追加
- [ ] ChatKit + Weave サンプルを追加
- [ ] 既存 docs からの導線（リンク）を追加

Done when:

- [ ] ユーザーが 10 分以内に trace を確認できる

---

## M10. リリース準備（P1）

- [ ] CHANGELOG 追記
- [ ] バージョン方針確認（minor 目安）
- [ ] backward compatibility note 記載

---

## 依存関係（順序）

1. M0 -> M1
2. M1 -> M2/M3/M4
3. M2/M3/M4 -> M8
4. M5/M6/M7 -> M8
5. M8 -> M9 -> M10

---

## 最小リリース線（MVP）

以下が完了すれば MVP として出せる:

- [ ] M0
- [ ] M1
- [ ] M2
- [ ] M3
- [ ] M4
- [ ] M6
- [ ] M8（P0 テストのみ）
- [ ] M9（最小ドキュメント）

これで「壊さず使える opt-in Weave tracing」の最低線を満たす。

MVP 完了時に伝えられる value:

- **「障害時に、どの flow/phase/agent で何が起きたかを短時間で説明できる」状態になる。**
