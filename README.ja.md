# AnatomyGuard

[English](README.md) | **日本語**

**生成AI・リギング・2D/3Dアバター向けの、特定ツール非依存な「解剖学的・可動域（ROM）仕様」＆純粋関数ポーズ検証エンジン。**

AnatomyGuard は、「肘を肩の高さまで上げて前腕を垂らしているのに、手のひらが完全に正面を向いている矛盾」や「肩甲骨が連動しないまま腕だけが上がる脱臼ポーズ」といった解剖学的破綻を、Blender / Live2D / ComfyUI などの特定ソフトに依存せず検知・修正提案するためのオープンソースプロジェクトです。

---

## 特徴

* **言語・ツール非依存の仕様（`spec/`）**: 可動域ルールを JSON Schema で厳密検証された YAML として分離。Python だけでなく将来の Rust / WASM や Unity / Live2D / ComfyUI からもそのまま参照できます。
* **単体軸のクランプを超えた複合チェック**: 単一関節のハード／快適リミットやロック軸（自由度制約）に加え、**条件付き可動域（`IF 親関節角度 THEN 子関節の許容範囲を再計算`）** や **運動連鎖（肩甲上腕リズム・複数関節の合算ねじれ上限）** を判定します。
* **純粋関数 ＆ AI自己修正ループ対応**: `validate(pose, ruleset)` は副作用ゼロの純粋関数として動作し、破綻箇所・解剖学的理由（`rationale`）・推奨修正ポーズ（`suggested_pose`）を返します。
* **運用コスト $0 のローカル MCP サーバー同梱**: オフライン・読み取り専用・パストラバーサル防止設計のローカル stdio MCP サーバー（`anatomy-guard-mcp`）を備え、Claude Desktop / Cursor / Antigravity 等のAIエージェントからそのままポーズ検証できます。
* **改造しやすい拡張ポイント**: `extends` + `overrides` によるYAMLカスタマイズ（アニメ調・デフォルメ向け調整）、部位モジュールの追加、`EvaluatorRegistry` への独自制約プラグイン登録に対応しています。

---

## クイックスタート

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -e ".[dev]"
```

### CLI でポーズを検証する

```bash
# 組み込みルールセットの関節・制約一覧を表示
anatomy-guard rules

# ポーズJSONを検証（pass / warn / fail）
anatomy-guard check tests/golden/upper_limb/pass/relaxed_wave.json
anatomy-guard check tests/golden/upper_limb/fail/raised_elbow_palm_forward_dislocation.json --json

# Layer 1 の全YAMLルールを JSON Schema で検証
anatomy-guard validate-spec

# ブラウザ / 2Dアプリ向けの腕姿勢 × 手のひら/甲 早見表JSONを出力
anatomy-guard export-lut -r human_standard -o arm_lut.json --compact
anatomy-guard export-lut -r anime_stylized -o arm_lut_anime.json --compact
```

### ローカル MCP サーバーとして使う（AIエージェント連携）

```bash
pip install -e ".[mcp]"
anatomy-guard-mcp
# または: anatomy-guard mcp
```

完全オフラインの `stdio` 方式で動作するためサーバー維持費はかかりません。クライアント設定例やセキュリティモデルは [docs/mcp.md](docs/mcp.md) を参照してください。

### Python API から使う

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

---

## ディレクトリ構成（3層分離アーキテクチャ）

```text
AnatomyGuard/
├── spec/                       # Layer 1: 言語非依存の仕様・データ
│   ├── schemas/                #   JSON Schema (ruleset / pose / report)
│   └── rules/                  #   全身モジュールYAML (`spine_neck`, `upper_limb`, `hand`, `lower_limb`)
├── src/anatomy_guard/          # Layer 2: 純粋関数コア検証エンジン + CLI
│   ├── evaluators/             #   プラガブル評価器 (`hard_limit`, `conditional_limit`, `kinematic_coupling`, `polygon_envelope`, `self_collision`)
│   ├── adapters/               #   Layer 3 アダプター (`PoseAdapter` プロトコル + ローカル `mcp_server.py`)
│   ├── engine.py               #   純粋関数 `validate()`
│   ├── loader.py               #   `extends` / `includes` / `overrides` ローダー
│   └── cli.py                  #   `anatomy-guard` CLI
├── tests/
│   ├── golden/                 #   言語非依存の Pass / Warn / Fail Golden Test データ
│   └── python/                 #   Schema・Golden・拡張性・CLI・MCPセキュリティテスト
├── docs/                       # アーキテクチャ・解剖学規約・MCPガイド
└── examples/                   # すぐ試せるカスタマイズ実例
```

---

## 改造・カスタマイズの例

* **アニメ調・デフォルメ向けにルールを緩める**: [examples/custom_ruleset_override.yaml](examples/custom_ruleset_override.yaml)
* **独自の制約評価器をプラグイン追加する**: [examples/custom_evaluator.py](examples/custom_evaluator.py)
* **基本の検証スクリプト**: [examples/basic_validation.py](examples/basic_validation.py)

---

## ドキュメント

* [解剖学的規約・座標軸仕様 (English)](docs/conventions.md)
* [アーキテクチャ・拡張ガイド (English)](docs/architecture.md)
* [ローカル MCP サーバーガイド (English)](docs/mcp.md)
* [2D腕姿勢・早見表（LUT）ガイド (English)](docs/lut.md)
* [コントリビュートガイド (English)](CONTRIBUTING.md)
* [変更履歴 (CHANGELOG)](CHANGELOG.md)

## テストの実行

```bash
pytest -v
ruff check src tests examples
mypy src
```

## ライセンス

[Apache License 2.0](LICENSE) の下で公開されています。
