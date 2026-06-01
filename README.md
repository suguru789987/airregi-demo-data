# Airレジ連携 デモデータ（API 1:1 生データ）

ラクミー Web経営管理 × **Airレジ 取引情報取得API**（`/api/transactions`）の**レジ連携開発で使う生のデモデータ**。
Airレジ API仕様書 1.1.1版「IF定義書_01 取引情報取得」のレスポンススキーマに **1:1 準拠**し、
複数業態（居酒屋 / カフェ / レストラン）の1ヶ月分（2026-05）の取引を生成する。

> ⚠️ **API仕様書スキーマに基づく架空のデモデータ**。実顧客データではありません（PIIなし）。

---

## 設計方針

- **APIオブジェクト = 1 CSVテーブル**。ネストJSON（`transactions[]` → `orders[]` / `paymentMethods[]` / `discounts[]` / `serviceCharges[]`）を正規化分割
- **列はAPIスキーマと完全一致**（分析用の派生集計列は入れない＝コネクタのパース/マッピング検証にそのまま使える生データ）
- 業態ごとに商品マスタ・カテゴリ・税区分（内税/外税・標準10%/軽減8%）・客層を作り分け
- **仕様要素を網羅**：バリエーション / 量り売り / コース料理 / 放題 / 全体割引 / サービス料 / 会計修正
- **商品別売上は `orders.csv`（取引明細粒度）が主役**。月次集計等はコネクタ側で行う想定

---

## ファイル構成

```
airregi-demo-data/
├── generate.py               # 決定論的ジェネレータ（seed=20260501・標準ライブラリのみ）
└── data/
    ├── transactions.csv       # 取引ヘッダ（会計/返品/会計修正） 55列＝API全項目  1行=1取引
    ├── orders.csv             # 注文明細＝商品別売上 33列＝orders[]全項目  1行=1明細 ★主役
    ├── payment_methods.csv    # 支払い情報 11列＝paymentMethods[]全項目
    ├── discounts.csv          # 全体割引 ＝discounts[]全項目
    ├── service_charges.csv    # サービス料 ＝serviceCharges[]全項目
    └── stores_reference.csv   # 参考：店舗識別マスタ（APIレスポンス外・多業態の判別用）
```

### 規模（2026-05・生成実測）
```
transactions     5,212行（会計 5,112 / 返品 100 / レジ締め前取消 64 / 会計修正(checkType=2) 94）
orders          24,540行
payment_methods  5,212行 ／ discounts 170行 ／ service_charges 310行
商品マスタ        72商品＋特殊SKU / 3店舗(業態)
```

### 仕様要素カバレッジ（orders 明細）
| 要素 | 行数 | 実装 |
|---|---|---|
| バリエーション（`variationId`/`variationName1/2`） | 1,703 | カフェ=ドリンクのサイズS/M/L(価格変動)、居酒屋=焼酎の飲み方 |
| 量り売り（`sellingByWeightFlg=1` + `pricePerUnit`/`orderQuantity`等） | 253 | 鮮魚/コーヒー豆/塊肉。単価=`pricePerUnit×数量/基準` |
| コース料理（`courseParentMenuId`） | 719 | 親=コース料金(人数分)、子=料理(金額0) |
| 放題（`hodaiParentMenuId`） | 319 | 親=飲み放題(人数分)、子=ドリンク(金額0) |
| 全体割引（`discounts[]`） | 170 | クーポン値引(円)・会員割引(%)。内税・標準税率の取引に適用 |
| サービス料（`serviceCharges[]`） | 310 | レストランのディナー10%。標準税率に内包 |
| 会計修正（`checkType=2` + `fix*`/`fixed*`） | 94 | 金額マイナス修正。`fixedTotalAmount=totalAmount+fixAmount` |

### データ整合性（generate.py 実行＋付属検算で全件確認済）
- 会計恒等式 `orderAmount / totalAmount / taxAmount` を明細(orders)＋割引＋サービス料から再計算し**全件一致**
- `Σ payment.amount == totalAmount`（会計修正は `fixedTotalAmount`）全件一致
- 割引linkage `orderAmount − totalAmount == ΣdiscountAmount` / サービス料linkage `totalAmount − orderAmount == ΣserviceChargeAmount` 全件一致
- orders・payment・discounts・serviceCharges のFK孤立なし
- 返品行は `originalTransactionId / refundType / originalVoucherNo` を充足、会計専用項目は空

---

## テーブル定義（API項目との対応）

CSVの列名・並びは仕様書のレスポンス項目に一致。先頭の `storeNo` / `transactionId` のみ、
ネスト構造をフラット化するための**結合キー**として各行に保持（`storeNo` はレスポンス最上位、`transactionId` は親取引のID）。

### transactions.csv（取引ヘッダ ＝ `transactions[]`）
`transactionType`(0:会計/1:返品), `checkType`(0:会計/1:個別/2:訂正), `canceledFlg`, `transactionId`, `transactionGroupId`,
`businessDate`, `transactionDateTime`, `regiId`, `staffId`, `voucherNo`, `customerCount`, `itemCount`,
`orderAmount`(小計), `totalAmount`(合計), 税内訳(`standardTaxTotalAmount`/`reducedTaxTotalAmount`/`noTaxTotalAmount`),
`taxAmount`/`includedTaxAmount`/`excludedTaxAmount`, `change`,
**会計修正系**(`fixAmount`/`standardTaxFixAmount`…/`fixedTotalAmount`/`standardTaxFixedTotalAmount`…),
**返品系**(`originalTransactionId`/`refundType`/`refundMemo`/`checkDate`/`originalVoucherNo`) など **計55項目**。
仕様の「○=常に返却／空欄=条件付き／-=返却しない」に倣い、該当しない取引種別の項目は空。

### orders.csv（注文明細 ＝ `transactions[].orders[]`）★商品別売上の生データ
`orderId`, `productId`, `productName`, `productIdForReceipt`, `categoryId`, `categoryName`,
`orderCount`(数量), `discountedPrice`(変更後単価), `taxRate`, `taxType`(0内税/1外税), `cost`(原価),
`productCd`(店舗任意設定・**店舗間統一キー**), `consumptionTaxId`(01旧8/02標準10/03軽減8/04非課税),
**バリエーション**(`variationId`/`variationName1`/`variationName2`),
**コース/放題**(`courseParentMenuId`/`hodaiParentMenuId`),
**量り売り**(`sellingByWeightFlg`/`orderQuantityStandard`/`salesUnitName`/`salesUnitNameShort`/`pricePerUnit`/`orderQuantity`/`orderQuantityScale`) など **計33項目**。

### payment_methods.csv（支払い ＝ `paymentMethods[]`）
`paymentMethodId`, `paymentMethodName`, `paymentType`(000現金/050外部連携/101商品券/102売掛金),
`amount`, `standardTaxAmount`/`reducedTaxAmount`/`noTaxAmount`, `securitiesFlg`。

### discounts.csv（全体割引 ＝ `discounts[]`）
`discountId`, `discountName`, `discountType`(0:値引/値増(円)/1:割引/割増(%)), `discountAmount`(全体割引適用金額・内税込)。

### service_charges.csv（サービス料 ＝ `serviceCharges[]`）
`serviceChargeId`, `serviceChargeName`, `serviceChargeRate`(0〜99), `serviceChargeAmount`。

---

## 業態と税区分

| 業態 | storeNo | 税表示 | 税率 | 特徴 / 主な仕様要素 |
|---|---|---|---|---|
| 居酒屋 | AKR4698110001 | 外税 | 一律10% | 客単価高・週末ピーク。コース/放題/量り売り(鮮魚)/バリエーション |
| カフェ | AKR4698110002 | 内税 | 10%＋物販に軽減8% | 高回転・低単価。サイズバリエーション/量り売り(豆)/全体割引 |
| レストラン | AKR4698110003 | 内税 | 一律10% | ランチ/ディナー二部制・高単価。コース/サービス料/量り売り(塊肉)/全体割引/会計修正 |

税額計算：内税 `tax = round(税込 × rate/(100+rate))` ／ 外税 `tax = round(税抜 × rate/100)`。

---

## 再生成

```bash
python3 generate.py     # 依存なし。seed固定で毎回同一出力。整合性サマリを標準出力に表示
```
データ量・期間は `base_tx_per_day` / `PERIOD_START` / `PERIOD_END` で調整。
