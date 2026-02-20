# Code Review Automation Tool

C++ソースコードの2フォルダ間差分を自動検出し、**静的解析** + **AIレビュー**による詳細なコードレビューレポート(.md)とPlantUML図(.puml)を生成するGUIツール。

## 機能

- **フォルダ比較**: 変更前・変更後フォルダの差分を自動検出
- **静的解析**: パターンベースのC/C++コード品質チェック(バッファオーバーフロー、メモリリーク、スレッド安全性等)
- **AIレビュー**: OpenRouter/Ollama経由でAIによる詳細コードレビュー
- **PlantUML図生成**: 状態遷移図・シーケンス図・クラス図の自動生成
- **GUI**: customtkinter + tkinterdnd2による操作しやすいインターフェース
- **ドラッグ&ドロップ**: フォルダの指定がD&Dで可能
- **色分けログ**: 警告(オレンジ)、エラー(赤)、成功(緑)、AI応答(青)の色分け表示

## 必要要件

- Python 3.10+
- `openai` >= 1.0
- `python-dotenv`
- `customtkinter` >= 5.2
- `tkinterdnd2` >= 0.4 (オプション: D&D機能)

## セットアップ

```bash
pip install openai python-dotenv customtkinter tkinterdnd2
```

`.env.sample` を `.env` にコピーして設定:

```bash
cp .env.sample .env
# .envを編集してAPI Key、フォルダパス等を設定
```

## 使い方

```bash
python run_review.py
```

1. GUIが起動します
2. 変更前・変更後・出力先フォルダを指定(D&Dまたは参照ボタン)
3. AI Provider/Model/Endpointを設定
4. 「実行」ボタンをクリック
5. プログレスバーとログで進捗を確認
6. 出力先に `.md` レビューと `diagrams/*.puml` が生成されます

## AI Provider設定

### OpenRouter
- Endpoint: `https://openrouter.ai/api/v1/chat/completions`
- API Key: OpenRouterで取得
- Model: `qwen/qwen3.5-plus-02-15` (推奨)

### Ollama (ローカル)
- Endpoint: `http://localhost:11434`
- Model: `qwen2.5-coder:32b`
- API Key: 不要(自動設定)

## ファイル構成

```
code_review_tool/
├── __init__.py          # パッケージ
├── app.py               # GUI (customtkinter)
├── config.py            # 設定管理
├── diff_engine.py       # フォルダ比較・diff生成
├── ai_client.py         # AI API クライアント
├── review_generator.py  # 2フェーズレビュー生成
├── prompts.py           # 日本語プロンプト
├── static_analyzer.py   # 静的解析エンジン
├── markdown_writer.py   # .mdレポート出力
├── plantuml_writer.py   # .puml図出力
├── token_manager.py     # トークン推定・チャンキング
└── models.py            # データモデル
run_review.py            # エントリポイント
.env                     # 設定ファイル
.env.sample              # 設定テンプレート
```

## 静的解析ルール

| カテゴリ | 検出内容 |
|---------|---------|
| buffer-overflow | sprintf/vsprintf/strcpy/strcat/gets使用 |
| stack-overflow | 4KB以上のスタックバッファ |
| memory-leak | malloc/new使用箇所 |
| thread-safety | static変数の使用 |
| error-handling | catch(...)使用 |
| type-safety | reinterpret_cast/Cスタイルキャスト |
| code-quality | goto使用、マジックナンバー |
| performance | Sleep使用 |

## 出力フォーマット

生成される `.md` ファイルには以下が含まれます:

1. **変更概要**: 変更ファイル一覧テーブル
2. **静的解析結果**: パターンベース検出の指摘一覧
3. **詳細レビュー**: ファイル毎のAIレビュー(重要度タグ付き)
4. **全体評価**: アーキテクチャ影響・リスク評価・改善提案
5. **PlantUML図**: 状態遷移図・シーケンス図・クラス図
