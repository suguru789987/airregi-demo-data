# Airレジ連携 デモデータ（商品別売上）

ラクミー Web経営管理 × **Airレジ 取引情報取得API**（`/api/transactions`）の連携開発用デモデータ一式。
Airレジ API仕様書 1.1.1版「IF定義書_01 取引情報取得」のレスポンススキーマに準拠し、
**複数業態（居酒屋 / カフェ / レストラン）** の1ヶ月分（2026-05）の売上を生成する。

> ⚠️ 本データは**API仕様書スキーマに基づく架空のデモデータ**であり、実顧客データではありません。

---

## 何ができるか

- Airレジ取引APIのネストしたJSONレスポンスを、連携開発で扱いやすい **5つのCSVに正規化分割**
- 業態ごとに **商品マスタ・カテゴリ・価格帯・税区分（内税/外税・10%/軽減8%）・客層** を作り分け
- **商品別売上サマリ（月次集計）** を出力 ← 本データの主役
- 単独HTMLの **商品別売上ビューア** で業態別ランキング・カテゴリ構成・日次推移を可視化

```
月商（税込・デモ）   居酒屋 ¥5,456,407 ／ カフェ ¥4,291,070 ／ レストラン ¥11,535,940
取引 5,217件（うち返品100・レジ締め前取消50） ／ 注文明細 20,818行 ／ 商品 72
```

---

## ファイル構成

```
airregi-demo-data/
├── generate.py                 # 決定論的ジェネレータ（seed固定・再実行で同一出力）
├── data/
│   ├── stores.csv              # 店舗マスタ（3業態）
│   ├── product_master.csv      # 商品マスタ（72商品）
│   ├── transactions.csv        # 取引ヘッダ（会計/返品） 1行=1取引
│   ├── order_lines.csv         # 注文明細＝商品別売上の元データ 1行=1注文明細 ★
│   ├── payments.csv            # 支払い情報 1行=1支払い
│   └── product_sales_summary.csv # 商品別売上サマリ（月次集計） ★主役
└── viewer/
    ├── index.html              # 商品別売上ビューア（単独HTML・file://で動作）
    └── viewer-data.js          # ↑用データ（generate.pyが出力・CSVと同一ソース）
```

`★` が連携開発／商品別売上分析の中心ファイル。

---

## CSV項目定義（API仕様書との対応）

### order_lines.csv（注文明細 ＝ 商品別売上の元データ）
Airレジ取引API `transactions[].orders[]` 配下に相当。明細単位の売上・原価・粗利を付与済み。

| 列 | API項目 | 説明 |
|---|---|---|
| storeNo | storeNo | 店舗番号（13桁） |
| transactionId | transactionId | 取引ID（32桁・ヘッダFK） |
| businessDate | businessDate | 営業日 YYYYMMDD |
| transactionDateTime | transactionDateTime | 取引日時 ISO8601 |
| transactionType | transactionType | 0:会計 / 1:返品 |
| orderId | orderId | 注文ID（32桁） |
| productId | productId | 商品ID |
| productName | productName | 商品名 |
| productIdForReceipt | productIdForReceipt | 商品名(レシート用) |
| categoryId / categoryName | categoryId / categoryName | カテゴリ |
| orderCount | orderCount | 数量 |
| discountedPrice | discountedPrice | 変更後単価（表示単価） |
| taxRate | taxRate | 税率 8 / 10 |
| taxType | taxType | 0:内税 / 1:外税 |
| cost | cost | 原価（単価あたり） |
| productCd | productCd | 商品コード（店舗任意設定・店舗間統一キー） |
| consumptionTaxId | consumptionTaxId | 01:旧8% / 02:標準10% / 03:軽減8% / 04:非課税 |
| printIntendedFlg / displayOrder / sellingByWeightFlg | 同名 | 印刷対象 / 表示順 / 量り売り |
| **lineSalesInclTax** | （導出） | 明細 税込売上 |
| **lineSalesExclTax** | （導出） | 明細 税抜売上 |
| **lineTaxAmount** | （導出） | 明細 消費税 |
| **lineCost** | （導出） | 明細 原価合計（cost×orderCount） |
| **lineGrossProfit** | （導出） | 明細 粗利（税抜売上−原価） |

> `line*` 列はAPI素の項目ではなく、連携・分析を容易にするため本ジェネレータが算出した派生列。

### product_sales_summary.csv（商品別売上サマリ・月次）
`order_lines` を **(storeNo, productId)** 単位で集計。
**会計(+)から返品(−)を控除**し、**レジ締め前取消（canceledFlg=1）は除外**した純売上。

| 列 | 説明 |
|---|---|
| period | 集計期間 2026-05 |
| storeNo / productId / productName / categoryId / categoryName / unitPrice | 商品属性 |
| qty | 純販売数（返品控除後） |
| refundQty | 返品数 |
| salesExclTax / salesInclTax | 売上（税抜 / 税込） |
| taxAmount | 消費税 |
| cost | 原価合計 |
| grossProfit | 粗利（税抜売上−原価） |
| grossProfitRate | 粗利率(%) |

### transactions.csv（取引ヘッダ）
`transactions[]` 直下に相当。`orderAmount`(小計)・`totalAmount`(合計)・税内訳・釣り・`originalTransactionId`(返品元) 等。

### payments.csv（支払い）
`paymentMethods[]` 配下に相当。`paymentType` … 000:現金 / 050:外部連携決済(Airペイ等) / 101:商品券 / 102:売掛金。

### product_master.csv / stores.csv
商品マスタ・店舗マスタ（業態・税表示・営業時間）。

---

## 業態と税区分

| 業態 | storeNo | 税表示 | 税率 | 特徴 |
|---|---|---|---|---|
| 居酒屋 | AKR4698110001 | 外税 | 一律10% | 客単価高・ドリンク多点・週末ピーク |
| カフェ | AKR4698110002 | 内税 | 10%＋物販に軽減8% | 高回転・低単価・テイクアウト物販 |
| レストラン | AKR4698110003 | 内税 | 一律10% | ランチ/ディナー二部制・高単価 |

税額計算：内税 `tax = round(税込 × rate/(100+rate))` ／ 外税 `tax = round(税抜 × rate/100)`。

---

## 再生成

```bash
python3 generate.py          # 依存なし・標準ライブラリのみ。seed=20260501 固定で毎回同一出力
```
データ量を変えるには `generate.py` の `base_tx_per_day` / `PERIOD_START` / `PERIOD_END` を編集。

## ビューア

`viewer/index.html` をブラウザで開く（`file://` でも動作。`viewer-data.js` を同梱）。
業態タブ切替・KPI・カテゴリ別構成・日次推移・**商品別売上ランキング（列ソート可）** を表示。
GitHub Pages 公開時は `viewer/` を配信すればそのまま動く。
