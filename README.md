# Airレジ連携 デモデータ（API 1:1 生データ）

ラクミー Web経営管理 × **Airレジ 取引情報取得API**（`/api/transactions`）の**レジ連携開発で使う生のデモデータ**。
Airレジ API仕様書 1.1.1版「IF定義書_01 取引情報取得」のレスポンススキーマに **1:1 準拠**し、
複数業態（居酒屋 / カフェ / レストラン）の1ヶ月分（2026-05）の取引を生成する。

> ⚠️ **API仕様書スキーマに基づく架空のデモデータ**。実顧客データではありません（PIIなし）。

---

## 設計方針

- **APIオブジェクト = 1 CSVテーブル**。ネストJSON（`transactions[]` → `orders[]` / `paymentMethods[]`）を正規化分割
- **列はAPIスキーマと完全一致**（分析用の派生集計列は入れない＝コネクタのパース/マッピング検証にそのまま使える生データ）
- 業態ごとに商品マスタ・カテゴリ・税区分（内税/外税・標準10%/軽減8%）・客層を作り分け
- **商品別売上は `orders.csv`（取引明細粒度）が主役**。月次集計等はコネクタ側で行う想定

---

## ファイル構成

```
airregi-demo-data/
├── generate.py               # 決定論的ジェネレータ（seed=20260501・標準ライブラリのみ）
└── data/
    ├── transactions.csv       # 取引ヘッダ（会計/返品） 55列＝API全項目  1行=1取引
    ├── orders.csv             # 注文明細＝商品別売上 33列＝orders[]全項目  1行=1明細 ★主役
    ├── payment_methods.csv    # 支払い情報 11列＝paymentMethods[]全項目  1行=1支払い
    └── stores_reference.csv   # 参考：店舗識別マスタ（APIレスポンス外・多業態の判別用）
```

### 規模（2026-05・生成実測）
```
transactions     5,161行（会計 5,062 / 返品 99 / レジ締め前取消 50）
orders           20,824行
payment_methods  5,161行
商品マスタ        72商品 / 3店舗(業態)
```

### データ整合性（generate.py 実行時に検証可能）
- 会計恒等式 `orderAmount / totalAmount / taxAmount` が明細(orders)から再計算と**全件一致**
- `Σ payment.amount == totalAmount` 全件一致 ／ orders・payment のFK孤立なし
- 返品行は `originalTransactionId / refundType / originalVoucherNo` を充足、会計専用項目は空

---

## テーブル定義（API項目との対応）

CSVの列名・並びは仕様書のレスポンス項目に一致。先頭の `storeNo` / `transactionId` のみ、
ネスト構造をフラット化するための**結合キー**として各行に保持（`storeNo` はレスポンス最上位、`transactionId` は親取引のID）。

### transactions.csv（取引ヘッダ ＝ `transactions[]`）
`transactionType`(0:会計/1:返品), `checkType`, `canceledFlg`, `transactionId`, `transactionGroupId`,
`businessDate`, `transactionDateTime`, `regiId`, `staffId`, `voucherNo`, `customerCount`, `itemCount`,
`orderAmount`(小計), `totalAmount`(合計), 税内訳(`standardTaxTotalAmount`/`reducedTaxTotalAmount`/`noTaxTotalAmount`),
`taxAmount`/`includedTaxAmount`/`excludedTaxAmount`, `change`, 修正系(`fix*`/`fixed*`),
返品系(`originalTransactionId`/`refundType`/`refundMemo`/`checkDate`/`originalVoucherNo`) など **計55項目**。
仕様の「○=常に返却／空欄=条件付き／-=返却しない」に倣い、会計専用・返品専用の項目は該当しない取引種別で空。

### orders.csv（注文明細 ＝ `transactions[].orders[]`）★商品別売上の生データ
`orderId`, `productId`, `productName`, `productIdForReceipt`, `categoryId`, `categoryName`,
`orderCount`(数量), `discountedPrice`(単価), `taxRate`, `taxType`(0内税/1外税), `cost`(原価),
`productCd`(店舗任意設定・**店舗間統一キー**), `consumptionTaxId`(01旧8/02標準10/03軽減8/04非課税),
`variationId`/`variationName1`/`variationName2`, `courseParentMenuId`/`hodaiParentMenuId`,
量り売り系(`sellingByWeightFlg`/`orderQuantity*`/`pricePerUnit`/`salesUnit*`) など **計33項目**。
※本データセットでは バリエーション/コース/放題/量り売り は未使用のため当該列は空（列はスキーマ準拠で保持）。

### payment_methods.csv（支払い ＝ `transactions[].paymentMethods[]`）
`paymentMethodId`, `paymentMethodName`, `paymentType`(000現金/050外部連携/101商品券/102売掛金),
`amount`, `standardTaxAmount`/`reducedTaxAmount`/`noTaxAmount`, `securitiesFlg` の **計11項目**。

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
python3 generate.py     # 依存なし。seed固定で毎回同一出力。整合性サマリを標準出力に表示
```
データ量・期間は `base_tx_per_day` / `PERIOD_START` / `PERIOD_END` で調整。

## 本データセットで未使用の仕様要素（必要なら拡張可）
全体割引(`discounts[]`)・サービス料(`serviceCharges[]`)・会計金額修正(`fix*`)・バリエーション・
コース/放題・量り売り。連携コネクタでこれらのパースも検証したい場合は別途データ追加で対応可能。
