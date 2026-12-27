# AnatomyGuard

[English](README.md) | **日本語**

**「その腕・手・指・体の角度は、人間の体で本当に可能か？」を判定し、無理なら近い自然な角度を返すオープンソースのポーズ検査エンジン。**

Blender / Live2D / ComfyUI / カメラトラッキング / 生成 AI など、特定のソフトに依存せず、以下のような「解剖学的な破綻」を防ぎます。

* **腕の不自然な折れ方**: 肘を真横に上げて肘から先を真下に垂らしているのに、手のひらが正面を向いている（人体の構造上できないねじれ）
* **肩の脱臼ポーズ**: 肩甲骨が連動しないまま腕だけを真上に上げる
* **指の破綻**: 第二関節だけ深く曲げて第一関節がピンと反っている／グーで指が横に大きく開いている

> **できること・できないこと**
> * **できること**: 関節角度の妥当性判定（全身 52 関節・32 制約）、自然な角度への自動補正提案、2D アプリ向けの「腕姿勢早見表 JSON」出力、MediaPipe Hands 21 点からの指角度変換。
> * **できないこと**: 絵の自動描画、髪や服のレイヤー分け、画像単体からの関節角度推定（角度やランドマークを入力として受け取ります）。

---

## まずは触ってみる・用途別の入口

| やりたいこと | 使うもの | 必要な環境 |
| :--- | :--- | :--- |
| **ブラウザで腕の可・不可を動かして試したい** | [2D 腕ポーズチェッカー（ブラウザデモ）](docs/demo/index.html) | ブラウザだけ（オフライン動作） |
| **2D アプリ / Live2D / カメラに組み込みたい** | `arm_lut_*.json`（[Releases](https://github.com/tsukushi-mebuki/AnatomyGuard/releases)）＋ [examples/cotolie_arm_lut.mjs](examples/cotolie_arm_lut.mjs) | JavaScript / TypeScript のみ |
| **Claude / Cursor 等の AI にチェックさせたい** | ローカル MCP サーバー（`anatomy-guard-mcp`） | Python 3.10+ |
| **Python / カメラ（MediaPipe Hands 等）から使いたい** | `validate()` / `MediaPipeHandAdapter` / CLI | Python 3.10+ |

---

## よく出てくる角度用語（日本語早見表）

AnatomyGuard のルールや JSON では解剖学の英語名を使います。よく使うものだけ押さえれば OK です。

| 用語（英語） | 意味（日本語の感覚） |
| :--- | :--- |
| `flexion` / `extension` | **屈曲 / 伸展**：腕を前に上げる・肘や指を曲げる（＋）／後ろへ引く・反らす（−） |
| `abduction` / `adduction` | **外転 / 内転**：腕を体の真横へ上げる・指を横に開く（＋）／体側へ閉じる（−） |
| `axial_rotation` | **軸回旋**：上腕そのものを外へひねる（＋）／内へひねる（−） |
| `pronation` / `supination` | **回内 / 回外**：前腕（手首から先）を内側にひねる（＋）／外側にひねる（−） |
| `palm` / `back` / `edge` | **手の向き**：カメラから見て「手のひら正面」/「手の甲正面」/「親指・小指の側面」 |

---

## 特徴

* **言語・ツール非依存の仕様（`spec/`）**: 可動域ルールを JSON Schema で厳密検証された YAML として分離。Python だけでなく将来の Rust / WASM や Unity / Live2D / ComfyUI からもそのまま参照できます。
* **単体軸のクランプを超えた複合チェック**: 単一関節のハード／快適リミットやロック軸（自由度制約）に加え、**条件付き可動域（`IF 親関節角度 THEN 子関節の許容範囲を再計算`）**、**運動連鎖（肩甲上腕リズム・指の PIP-DIP 連動・テノデーシス）**、**3D 自己衝突** を判定します。
* **純粋関数 ＆ AI自己修正ループ対応**: `validate(pose, ruleset)` は副作用ゼロの純粋関数として動作し、破綻箇所・解剖学的理由（`rationale`）・推奨修正ポーズ（`suggested_pose`）を返します。
* **運用コスト $0 のローカル MCP サーバー同梱**: オフライン・読み取り専用・パストラバーサル防止設計のローカル stdio MCP サーバー（`anatomy-guard-mcp`）を備え、AI エージェントからそのままポーズ検証できます。
* **アニメ調プリセット同梱・改造しやすい構成**: `human_standard`（現実の人間基準）に加え、アニメ・VTuber 向けに肩・手首周りを少し緩めた `anime_stylized` を同梱。`extends` + `overrides` で独自ルールも簡単に作れます。

---

## インストール（Python 版）

### GitHub Releases からホイール（`.whl`）を入れる場合

[Releases](https://github.com/tsukushi-mebuki/AnatomyGuard/releases) から最新の `anatomy_guard-*.whl` をダウンロードしてインストールできます（開発ツール不要）。

```bash
pip install anatomy_guard-0.2.4-py3-none-any.whl
```

### リポジトリから開発環境ごと入れる場合

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -e ".[dev]"
```

---

## 使い方

### 1. CLI でポーズ検証・2D 早見表出力

```bash
# 組み込みルールセットの関節・制約一覧を表示
anatomy-guard rules

# ポーズJSONを検証（pass / warn / fail）
anatomy-guard check tests/golden/upper_limb/pass/relaxed_wave.json
anatomy-guard check tests/golden/upper_limb/fail/raised_elbow_palm_forward_dislocation.json --json

# Layer 1 の全YAMLルールを JSON Schema・意味検証でチェック
anatomy-guard validate-spec

# ブラウザ / 2Dアプリ向けの腕姿勢 × 手のひら/甲 早見表JSONを出力
anatomy-guard export-lut -r human_standard -o arm_lut_human.json --compact
anatomy-guard export-lut -r anime_stylized -o arm_lut_anime.json --compact
```

### 2. ローカル MCP サーバーとして使う（AIエージェント連携）

```bash
pip install -e ".[mcp]"
anatomy-guard-mcp
# または: anatomy-guard mcp
```

完全オフラインの `stdio` 方式で動作するためサーバー維持費はかかりません。クライアント設定例やセキュリティモデルは [docs/mcp.md](docs/mcp.md) を参照してください。

### 3. Python API（全身・指1本ずつのチェック）

```python
from anatomy_guard import load_ruleset, validate

ruleset = load_ruleset("human_standard")
pose = {
    "schema_version": "0.1.0",
    "joints": {
        "right_scapula": {"upward_rotation": 30.0},
        "right_shoulder": {"abduction": 90.0, "axial_rotation": -70.0},
        "right_elbow": {"flexion": 90.0},
        "right_forearm": {"pronation": -180.0},
    },
}

report = validate(pose, ruleset)
print(report.status, report.passed)       # fail False
print(report.violations[0].rule_id)       # hard_limit:right_forearm.pronation
print(report.suggested_pose)              # 修正推奨ポーズ（そのまま再検証・適用可能）
```

MediaPipe Hands の 21 個の 3D ランドマークから指の角度へ変換する `MediaPipeHandAdapter` / `landmarks_to_hand_pose()` も同梱しています（`mediapipe` / `numpy` 依存なし）。

---

## ディレクトリ構成（3層分離アーキテクチャ）

```text
AnatomyGuard/
├── spec/                       # Layer 1: 言語非依存の仕様・データ
│   ├── schemas/                #   JSON Schema (ruleset / pose / report)
│   └── rules/                  #   全身モジュール (`spine_neck`, `upper_limb`, `hand`, `lower_limb`) & プリセット (`anime_stylized`)
├── src/anatomy_guard/          # Layer 2: 純粋関数コア検証エンジン + CLI
│   ├── evaluators/             #   評価器 (`hard_limit`, `conditional_limit`, `kinematic_coupling`, `polygon_envelope`, `self_collision`)
│   ├── adapters/               #   Layer 3 アダプター (`mcp_server.py`, `lut_exporter.py`, `mediapipe_hands.py`)
│   ├── engine.py               #   純粋関数 `validate()`
│   ├── loader.py               #   `extends` / `includes` / `overrides` ローダー
│   └── cli.py                  #   `anatomy-guard` CLI
├── tests/
│   ├── golden/                 #   言語非依存の Pass / Warn / Fail Golden Test データ
│   └── python/                 #   Schema・Golden・整合性・LUT・MediaPipe Hands・MCP セキュリティテスト
├── docs/                       # アーキテクチャ・解剖学規約・MCP・LUT ガイド・ブラウザデモ
└── examples/                   # カスタマイズ例・ブラウザ用 ES モジュール (`cotolie_arm_lut.mjs`)
```

---

## 改造・カスタマイズの例

* **ブラウザ用 2D 早見表ヘルパー**: [examples/cotolie_arm_lut.mjs](examples/cotolie_arm_lut.mjs)
* **アニメ調・デフォルメ向けにルールを緩める**: [examples/custom_ruleset_override.yaml](examples/custom_ruleset_override.yaml)
* **独自の制約評価器をプラグイン追加する**: [examples/custom_evaluator.py](examples/custom_evaluator.py)
* **基本の検証スクリプト**: [examples/basic_validation.py](examples/basic_validation.py)

---

## ドキュメント

* [2D 腕ポーズチェッカー（ブラウザデモ）](docs/demo/index.html)
* [2D腕姿勢・早見表（LUT）ガイド (English)](docs/lut.md)
* [ローカル MCP サーバーガイド (English)](docs/mcp.md)
* [解剖学的規約・座標軸仕様 (English)](docs/conventions.md)
* [アーキテクチャ・拡張ガイド (English)](docs/architecture.md)

---

## ライセンス

Apache License 2.0（詳細は [LICENSE](LICENSE) を参照）
