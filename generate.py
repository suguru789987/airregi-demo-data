# -*- coding: utf-8 -*-
"""
Air レジ 取引情報取得API (/api/transactions) 準拠 デモデータ生成スクリプト
==========================================================================
連携開発（ラクミーWeb経営管理 × Airレジ）用のデモデータを生成する。

- API仕様書 1.1.1版「IF定義書_01取引情報取得」のレスポンススキーマに準拠
- 業態（居酒屋 / カフェ / レストラン）ごとに商品マスタ・税区分・客層を作り分け
- ネストしたJSONレスポンスを、連携開発で扱いやすい5つのCSVに正規化分割
- さらに「商品別売上サマリ」を月次集計したCSVを出力（本データの主役）

決定論的（random.seed固定）。何度実行しても同一出力。
"""
import csv
import os
import random
from datetime import date, datetime, timedelta

random.seed(20260501)  # 再現性のため固定シード

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
VIEWER = os.path.join(BASE, "viewer")
os.makedirs(DATA, exist_ok=True)
os.makedirs(VIEWER, exist_ok=True)

# 生成対象期間：前月（2026年5月）1ヶ月分
PERIOD_START = date(2026, 5, 1)
PERIOD_END = date(2026, 5, 31)

TZ = "+09:00"

# 消費税ID（consumptionTaxId）: 02=標準10% / 03=軽減8% / 01=旧8% / 04=非課税
TAX_RATE = {"01": 8, "02": 10, "03": 8, "04": 0}

# ---------------------------------------------------------------------------
# ID生成ユーティリティ（仕様の桁数に準拠）
# ---------------------------------------------------------------------------
def hex32():
    return "".join(random.choice("0123456789ABCDEF") for _ in range(32))

def voucher_no(seq):
    # 21桁の伝票番号
    return f"{1000 + seq:021d}"

# ---------------------------------------------------------------------------
# 業態定義 + 商品マスタ
#   price は店舗の税表示（taxType）に合わせた表示単価
#     taxType 0=内税(price は税込) / 1=外税(price は税抜)
#   各商品: (productId, name, categoryId, categoryName, price, cost, taxId, taxType, productCd)
# ---------------------------------------------------------------------------

IZAKAYA = {
    "storeNo": "AKR4698110001",
    "storeName": "居酒屋 楽味 渋谷店",
    "gyotai": "居酒屋",
    "taxType": "1",          # 外税表示（税抜価格表示）
    "open": (17, 24),        # 17:00-24:00
    "regiIds": ["0001", "0002"],
    "staffIds": ["0001", "0002", "0003", "0004"],
    "base_tx_per_day": 26,
    "dow_factor": {0: 0.7, 1: 0.8, 2: 0.9, 3: 1.0, 4: 1.5, 5: 1.7, 6: 1.0},  # 月..日
    "customer_range": (2, 6),
    "products": [
        # ドリンク（アルコール）
        ("10001", "生ビール(中)",     "0101", "ビール",       550, 180, "02", "1", "4901001000011"),
        ("10002", "生ビール(大)",     "0101", "ビール",       750, 250, "02", "1", "4901001000028"),
        ("10003", "瓶ビール",         "0101", "ビール",       600, 220, "02", "1", "4901001000035"),
        ("10010", "レモンサワー",     "0102", "サワー・酎ハイ", 450, 90,  "02", "1", "4901001000042"),
        ("10011", "グレープフルーツサワー", "0102", "サワー・酎ハイ", 450, 95, "02", "1", "4901001000059"),
        ("10012", "ハイボール",       "0103", "ハイボール",    480, 110, "02", "1", "4901001000066"),
        ("10013", "コークハイ",       "0103", "ハイボール",    480, 115, "02", "1", "4901001000073"),
        ("10020", "日本酒(冷酒)",     "0104", "日本酒",       680, 280, "02", "1", "4901001000080"),
        ("10021", "焼酎(芋)ロック",   "0105", "焼酎",         520, 160, "02", "1", "4901001000097"),
        ("10022", "梅酒ソーダ",       "0105", "焼酎",         500, 130, "02", "1", "4901001000103"),
        ("10030", "ウーロン茶",       "0106", "ソフトドリンク", 350, 40,  "02", "1", "4901001000110"),
        ("10031", "コーラ",           "0106", "ソフトドリンク", 350, 45,  "02", "1", "4901001000127"),
        # フード
        ("20001", "焼き鳥盛り合わせ", "0201", "焼き鳥",       780, 320, "02", "1", "4902002000011"),
        ("20002", "つくね串",         "0201", "焼き鳥",       220, 85,  "02", "1", "4902002000028"),
        ("20003", "ねぎま串",         "0201", "焼き鳥",       200, 78,  "02", "1", "4902002000035"),
        ("20010", "鶏の唐揚げ",       "0202", "揚げ物",       580, 210, "02", "1", "4902002000042"),
        ("20011", "ポテトフライ",     "0202", "揚げ物",       420, 120, "02", "1", "4902002000059"),
        ("20012", "出汁巻き玉子",     "0203", "一品料理",     480, 150, "02", "1", "4902002000066"),
        ("20013", "刺身5種盛り",      "0204", "刺身",         1280, 620, "02", "1", "4902002000073"),
        ("20014", "マグロ刺身",       "0204", "刺身",         780, 380, "02", "1", "4902002000080"),
        ("20020", "シーザーサラダ",   "0205", "サラダ",       580, 180, "02", "1", "4902002000097"),
        ("20021", "枝豆",             "0205", "サラダ",       320, 70,  "02", "1", "4902002000103"),
        ("20030", "焼きおにぎり",     "0206", "ご飯もの",     280, 80,  "02", "1", "4902002000110"),
        ("20031", "お茶漬け(鮭)",     "0206", "ご飯もの",     480, 140, "02", "1", "4902002000127"),
        ("20032", "締めラーメン",     "0206", "ご飯もの",     580, 200, "02", "1", "4902002000134"),
        ("20040", "だし巻き明太",     "0203", "一品料理",     520, 180, "02", "1", "4902002000141"),
        ("20041", "もつ煮込み",       "0203", "一品料理",     580, 220, "02", "1", "4902002000158"),
        ("30001", "お通し",           "0301", "お通し",       350, 90,  "02", "1", "4903003000011"),
    ],
}

CAFE = {
    "storeNo": "AKR4698110002",
    "storeName": "Cafe RAKMY 表参道店",
    "gyotai": "カフェ",
    "taxType": "0",          # 内税表示（税込価格表示）
    "open": (8, 20),         # 08:00-20:00
    "regiIds": ["0001"],
    "staffIds": ["0001", "0002", "0003"],
    "base_tx_per_day": 72,
    "dow_factor": {0: 0.9, 1: 0.95, 2: 1.0, 3: 1.0, 4: 1.1, 5: 1.4, 6: 1.3},
    "customer_range": (1, 3),
    # taxId: イートインは10%(02)、テイクアウト想定の一部商品は軽減8%(03)
    "products": [
        ("40001", "ブレンドコーヒー",      "0401", "コーヒー",       480, 90,  "02", "0", "5901001000011"),
        ("40002", "カフェラテ",            "0401", "コーヒー",       540, 130, "02", "0", "5901001000028"),
        ("40003", "カプチーノ",            "0401", "コーヒー",       540, 130, "02", "0", "5901001000035"),
        ("40004", "アメリカーノ",          "0401", "コーヒー",       480, 85,  "02", "0", "5901001000042"),
        ("40010", "紅茶(アールグレイ)",    "0402", "ティー",         500, 100, "02", "0", "5901001000059"),
        ("40011", "ほうじ茶ラテ",          "0402", "ティー",         560, 140, "02", "0", "5901001000066"),
        ("40020", "抹茶フラペチーノ",      "0403", "フラペ・スムージー", 650, 190, "02", "0", "5901001000073"),
        ("40021", "ストロベリースムージー", "0403", "フラペ・スムージー", 680, 210, "02", "0", "5901001000080"),
        ("40022", "マンゴースムージー",    "0403", "フラペ・スムージー", 680, 215, "02", "0", "5901001000097"),
        ("40030", "ベイクドチーズケーキ",  "0404", "ケーキ・デザート", 520, 170, "02", "0", "5901001000103"),
        ("40031", "ガトーショコラ",        "0404", "ケーキ・デザート", 540, 175, "02", "0", "5901001000110"),
        ("40032", "ティラミス",            "0404", "ケーキ・デザート", 580, 200, "02", "0", "5901001000127"),
        ("40033", "季節のタルト",          "0404", "ケーキ・デザート", 620, 230, "02", "0", "5901001000134"),
        ("40040", "BLTサンド",             "0405", "フード",         680, 280, "02", "0", "5901001000141"),
        ("40041", "アボカドトースト",      "0405", "フード",         720, 290, "02", "0", "5901001000158"),
        ("40042", "キッシュプレート",      "0405", "フード",         880, 360, "02", "0", "5901001000165"),
        ("40043", "本日のスープセット",    "0405", "フード",         580, 200, "02", "0", "5901001000172"),
        # テイクアウト物販（軽減税率8%）
        ("50001", "ドリップバッグ(5個)",   "0406", "物販",           780, 320, "03", "0", "5902002000011"),
        ("50002", "焼き菓子セット",        "0406", "物販",           1200, 480, "03", "0", "5902002000028"),
        ("50003", "オリジナルマグカップ",  "0406", "物販",           1800, 700, "02", "0", "5902002000035"),
    ],
}

RESTAURANT = {
    "storeNo": "AKR4698110003",
    "storeName": "Ristorante Rakumy 銀座店",
    "gyotai": "レストラン",
    "taxType": "0",          # 内税表示
    "open_lunch": (11, 15),
    "open_dinner": (17, 22),
    "regiIds": ["0001", "0002"],
    "staffIds": ["0001", "0002", "0003", "0004", "0005"],
    "base_tx_per_day": 48,
    "dow_factor": {0: 0.8, 1: 0.85, 2: 0.9, 3: 1.0, 4: 1.3, 5: 1.6, 6: 1.4},
    "customer_range": (1, 4),
    "products": [
        ("60001", "本日の前菜盛り合わせ",  "0501", "前菜",       1280, 480, "02", "0", "6901001000011"),
        ("60002", "生ハムとルッコラ",      "0501", "前菜",       1180, 420, "02", "0", "6901001000028"),
        ("60003", "カプレーゼ",            "0501", "前菜",       1080, 380, "02", "0", "6901001000035"),
        ("60010", "ボロネーゼ",            "0502", "パスタ",     1480, 460, "02", "0", "6901001000042"),
        ("60011", "カルボナーラ",          "0502", "パスタ",     1580, 500, "02", "0", "6901001000059"),
        ("60012", "ペペロンチーノ",        "0502", "パスタ",     1380, 380, "02", "0", "6901001000066"),
        ("60013", "ボンゴレビアンコ",      "0502", "パスタ",     1680, 580, "02", "0", "6901001000073"),
        ("60020", "マルゲリータ",          "0503", "ピッツァ",   1580, 480, "02", "0", "6901001000080"),
        ("60021", "クアトロフォルマッジ",  "0503", "ピッツァ",   1880, 620, "02", "0", "6901001000097"),
        ("60030", "牛フィレ肉のグリル",    "0504", "メイン肉",   2980, 1280, "02", "0", "6901001000103"),
        ("60031", "仔羊のロースト",        "0504", "メイン肉",   2680, 1150, "02", "0", "6901001000110"),
        ("60032", "国産鶏のソテー",        "0504", "メイン肉",   1980, 720, "02", "0", "6901001000127"),
        ("60040", "本日の鮮魚のアクアパッツァ", "0505", "メイン魚", 2480, 1080, "02", "0", "6901001000134"),
        ("60050", "シーザーサラダ",        "0506", "サラダ",     980, 320, "02", "0", "6901001000141"),
        ("60060", "ティラミス",            "0507", "ドルチェ",   680, 220, "02", "0", "6901001000158"),
        ("60061", "パンナコッタ",          "0507", "ドルチェ",   620, 200, "02", "0", "6901001000165"),
        ("60062", "ジェラート3種",         "0507", "ドルチェ",   720, 240, "02", "0", "6901001000172"),
        ("60070", "グラスワイン(赤)",      "0508", "ワイン",     780, 220, "02", "0", "6901001000189"),
        ("60071", "グラスワイン(白)",      "0508", "ワイン",     780, 220, "02", "0", "6901001000196"),
        ("60072", "ボトルワイン(ハウス)",  "0508", "ワイン",     3800, 1400, "02", "0", "6901001000202"),
        ("60080", "エスプレッソ",          "0509", "ドリンク",   380, 70,  "02", "0", "6901001000219"),
        ("60081", "イタリアンソーダ",      "0509", "ドリンク",   580, 130, "02", "0", "6901001000226"),
        ("60090", "ランチパスタセット",    "0510", "ランチセット", 1280, 460, "02", "0", "6901001000233"),
        ("60091", "ランチピッツァセット",  "0510", "ランチセット", 1380, 500, "02", "0", "6901001000240"),
    ],
}

STORES = [IZAKAYA, CAFE, RESTAURANT]

PAYMENT_METHODS = [
    # (id, name, paymentType, weight)  paymentType: 000=現金 050=外部連携(Airペイ等) 101=商品券 102=売掛金
    ("001", "現金",           "000", 35),
    ("010", "クレジットカード", "050", 35),
    ("011", "QRコード決済",    "050", 18),
    ("012", "交通系IC",        "050", 9),
    ("050", "商品券",         "101", 2),
    ("060", "売掛金",         "102", 1),
]

# ---------------------------------------------------------------------------
# 1取引（会計）を生成
# ---------------------------------------------------------------------------
def pick_payment():
    pool = []
    for pid, name, ptype, w in PAYMENT_METHODS:
        pool += [(pid, name, ptype)] * w
    return random.choice(pool)

def line_tax(gross, rate, tax_type):
    """1明細の消費税額を返す。tax_type 0=内税 / 1=外税"""
    if rate == 0:
        return 0
    if tax_type == "0":  # 内税
        return round(gross * rate / (100 + rate))
    return round(gross * rate / 100)  # 外税

def build_transaction(store, dt, seq, ids):
    """1件の会計取引を組み立て、(tx_header, lines, payment) を返す"""
    products = store["products"]
    cust = random.randint(*store["customer_range"])
    tax_type_store = store["taxType"]

    # --- 注文明細の選択 ---
    if store["gyotai"] == "居酒屋":
        drinks = [p for p in products if p[2].startswith(("010",))]
        foods = [p for p in products if not p[2].startswith("010")]
        n_drink = random.randint(cust, cust * 2 + 1)
        n_food = random.randint(2, 6)
        chosen = random.choices(drinks, k=n_drink) + random.choices(foods, k=n_food)
    elif store["gyotai"] == "カフェ":
        n = random.randint(1, 4)
        chosen = random.choices(products, k=n)
    else:  # レストラン
        is_lunch = ids.get("is_lunch", False)
        if is_lunch:
            sets = [p for p in products if p[2] == "0510"]
            others = [p for p in products if p[2] in ("0507", "0509")]
            chosen = random.choices(sets, k=cust) + (random.choices(others, k=random.randint(0, 2)) if random.random() < 0.4 else [])
        else:
            apps = [p for p in products if p[2] in ("0501", "0506")]
            mains = [p for p in products if p[2] in ("0502", "0503", "0504", "0505")]
            drinks = [p for p in products if p[2] in ("0508", "0509")]
            dolce = [p for p in products if p[2] == "0507"]
            chosen = (random.choices(apps, k=random.randint(1, 2))
                      + random.choices(mains, k=cust)
                      + random.choices(drinks, k=random.randint(1, cust + 1))
                      + (random.choices(dolce, k=random.randint(0, 2)) if random.random() < 0.5 else []))

    # 同一商品をまとめる（productId単位で数量集約）
    agg = {}
    order_seq = 0
    for p in chosen:
        pid = p[0]
        if pid not in agg:
            agg[pid] = {"p": p, "count": 0}
        agg[pid]["count"] += 1

    tx_id = ids["tx_id"]
    business_date = dt.strftime("%Y%m%d")
    tx_dt = dt.strftime("%Y-%m-%dT%H:%M:%S") + TZ

    lines = []
    order_amount = 0      # 小計（内税商品は税込/外税商品は税抜）
    total_incl = 0        # 合計（税込）
    tax_total = 0
    incl_tax = 0
    exc_tax = 0
    std_total = 0
    red_total = 0
    notax_total = 0
    std_tax = 0
    red_tax = 0
    item_count = 0

    for pid, info in agg.items():
        p = info["p"]
        cnt = info["count"]
        (_pid, name, cat_id, cat_name, price, cost, tax_id, p_tax_type, prod_cd) = p
        rate = TAX_RATE[tax_id]
        gross = price * cnt  # 表示単価 × 数量
        lt = line_tax(gross, rate, p_tax_type)
        if p_tax_type == "0":  # 内税: gross は税込
            incl_line = gross
            order_amount += gross
            incl_tax += lt
        else:                  # 外税: gross は税抜
            incl_line = gross + lt
            order_amount += gross
            exc_tax += lt
        total_incl += incl_line
        tax_total += lt
        if rate == 10:
            std_total += incl_line
            std_tax += lt
        elif rate == 8:
            red_total += incl_line
            red_tax += lt
        else:
            notax_total += incl_line
        item_count += cnt
        order_seq += 1

        net_sales = incl_line - lt          # 税抜売上
        line_cost = cost * cnt
        lines.append({
            "storeNo": store["storeNo"],
            "transactionId": tx_id,
            "businessDate": business_date,
            "transactionDateTime": tx_dt,
            "transactionType": "0",
            "orderId": hex32(),
            "productId": pid,
            "productName": name,
            "productIdForReceipt": name,
            "categoryId": cat_id,
            "categoryName": cat_name,
            "orderCount": cnt,
            "discountedPrice": price,
            "taxRate": str(rate),
            "taxType": p_tax_type,
            "cost": cost,
            "productCd": prod_cd,
            "consumptionTaxId": tax_id,
            "printIntendedFlg": "1",
            "displayOrder": order_seq,
            "sellingByWeightFlg": "0",
            "lineSalesInclTax": incl_line,    # 明細税込売上
            "lineSalesExclTax": net_sales,    # 明細税抜売上
            "lineTaxAmount": lt,              # 明細消費税
            "lineCost": line_cost,           # 明細原価
            "lineGrossProfit": net_sales - line_cost,  # 明細粗利(税抜売上-原価)
        })

    pay_id, pay_name, pay_type = pick_payment()
    paid = total_incl
    change = 0
    if pay_type == "000":  # 現金は釣り銭発生
        # 1000円単位前後で受領想定
        recv = ((paid // 1000) + 1) * 1000 if paid % 1000 != 0 else paid
        change = recv - paid

    header = {
        "storeNo": store["storeNo"],
        "transactionType": "0",
        "checkType": "0",
        "canceledFlg": "0",
        "transactionId": tx_id,
        "transactionGroupId": tx_id,
        "voucherCreationDateTime": tx_dt,
        "transactionDateTime": tx_dt,
        "businessDate": business_date,
        "regiId": ids["regiId"],
        "staffId": ids["staffId"],
        "voucherNo": ids["voucherNo"],
        "resourceName": ids.get("resourceName", ""),
        "customerCount": cust,
        "itemCount": item_count,
        "orderAmount": order_amount,
        "orderDiscountTotalAmount": 0,
        "totalAmount": total_incl,
        "standardTaxTotalAmount": std_total,
        "reducedTaxTotalAmount": red_total,
        "noTaxTotalAmount": notax_total,
        "taxAmount": tax_total,
        "includedTaxAmount": incl_tax,
        "excludedTaxAmount": exc_tax,
        "standardTaxAmount": std_tax,
        "reducedTaxAmount": red_tax,
        "change": change,
        "customerId": "",
        "customerNo": "",
        "updDateTime": tx_dt,
        "regDateTime": tx_dt,
        "originalTransactionId": "",
        "refundType": "",
    }

    payment = {
        "storeNo": store["storeNo"],
        "transactionId": tx_id,
        "paymentMethodId": pay_id,
        "paymentDateTime": tx_dt,
        "paymentMethodName": pay_name,
        "paymentType": pay_type,
        "amount": total_incl,
        "standardTaxAmount": std_tax,
        "reducedTaxAmount": red_tax,
        "noTaxAmount": 0,
        "securitiesFlg": "1" if pay_type == "101" else "0",
        "change": change,
    }
    return header, lines, payment


def random_time(dt_date, open_range):
    """営業時間帯の中でランダムな時刻のdatetimeを返す（混雑時間に寄せる）"""
    start_h, end_h = open_range
    # ピーク寄りのサンプリング
    span_min = (end_h - start_h) * 60
    # 三角分布で中盤〜後半に寄せる
    minute = int(random.triangular(0, span_min, span_min * 0.65))
    base = datetime(dt_date.year, dt_date.month, dt_date.day, start_h % 24, 0, 0)
    return base + timedelta(minutes=minute)


# ---------------------------------------------------------------------------
# メイン生成
# ---------------------------------------------------------------------------
def main():
    tx_rows, line_rows, pay_rows = [], [], []
    store_rows, product_rows = [], []

    global_seq = 0

    for store in STORES:
        # 店舗マスタ
        if store["gyotai"] == "レストラン":
            hours = f'{store["open_lunch"][0]:02d}:00-{store["open_lunch"][1]:02d}:00 / {store["open_dinner"][0]:02d}:00-{store["open_dinner"][1]:02d}:00'
        else:
            hours = f'{store["open"][0]:02d}:00-{store["open"][1] % 24:02d}:00'
        store_rows.append({
            "storeNo": store["storeNo"],
            "storeName": store["storeName"],
            "gyotai": store["gyotai"],
            "taxDisplay": "内税" if store["taxType"] == "0" else "外税",
            "businessHours": hours,
        })
        # 商品マスタ
        for p in store["products"]:
            (pid, name, cat_id, cat_name, price, cost, tax_id, p_tax_type, prod_cd) = p
            rate = TAX_RATE[tax_id]
            product_rows.append({
                "storeNo": store["storeNo"],
                "productId": pid,
                "productName": name,
                "categoryId": cat_id,
                "categoryName": cat_name,
                "unitPrice": price,
                "cost": cost,
                "consumptionTaxId": tax_id,
                "taxRate": rate,
                "taxType": p_tax_type,
                "taxDisplay": "内税" if p_tax_type == "0" else "外税",
                "productCd": prod_cd,
            })

        # 日次ループ
        d = PERIOD_START
        while d <= PERIOD_END:
            dow = d.weekday()
            factor = store["dow_factor"][dow]
            n_tx = max(1, int(round(store["base_tx_per_day"] * factor * random.uniform(0.85, 1.15))))

            for _ in range(n_tx):
                global_seq += 1
                ids = {
                    "tx_id": hex32(),
                    "regiId": random.choice(store["regiIds"]),
                    "staffId": random.choice(store["staffIds"]),
                    "voucherNo": voucher_no(global_seq),
                }
                if store["gyotai"] == "レストラン":
                    is_lunch = random.random() < 0.45
                    ids["is_lunch"] = is_lunch
                    dt = random_time(d, store["open_lunch"] if is_lunch else store["open_dinner"])
                    ids["resourceName"] = random.choice(["", "", "テーブル1", "テーブル2", "テーブル3", "個室A"])
                elif store["gyotai"] == "居酒屋":
                    dt = random_time(d, store["open"])
                    ids["resourceName"] = random.choice(["", "", "カウンター", "テーブル1", "テーブル2", "個室A", "個室B"])
                else:
                    dt = random_time(d, store["open"])
                    ids["resourceName"] = ""

                header, lines, payment = build_transaction(store, dt, global_seq, ids)

                # 取消（レジ締め前削除）を約1.2%混入
                if random.random() < 0.012:
                    header["canceledFlg"] = "1"
                    header["transactionCanceledDateTime"] = header["transactionDateTime"]
                    for ln in lines:
                        ln["_canceled"] = "1"
                else:
                    header["transactionCanceledDateTime"] = ""
                    for ln in lines:
                        ln["_canceled"] = "0"

                tx_rows.append(header)
                line_rows.extend(lines)
                pay_rows.append(payment)

            d += timedelta(days=1)

        # 返品伝票を約2%生成（transactionType=1, 元会計を参照）
        store_tx = [t for t in tx_rows if t["storeNo"] == store["storeNo"] and t["canceledFlg"] == "0"]
        n_refund = int(len(store_tx) * 0.02)
        for _ in range(n_refund):
            global_seq += 1
            orig = random.choice(store_tx)
            orig_lines = [l for l in line_rows if l["transactionId"] == orig["transactionId"]]
            if not orig_lines:
                continue
            ref_line = random.choice(orig_lines)
            tx_id = hex32()
            # 元の取引日の翌日に返品されたと想定
            ref_dt = datetime.strptime(orig["transactionDateTime"][:19], "%Y-%m-%dT%H:%M:%S") + timedelta(days=1)
            ref_dt_s = ref_dt.strftime("%Y-%m-%dT%H:%M:%S") + TZ
            ref_bd = ref_dt.strftime("%Y%m%d")
            cnt = 1
            incl = ref_line["discountedPrice"] * cnt if ref_line["taxType"] == "0" else ref_line["discountedPrice"] * cnt + line_tax(ref_line["discountedPrice"] * cnt, int(ref_line["taxRate"]), ref_line["taxType"])
            lt = line_tax(ref_line["discountedPrice"] * cnt, int(ref_line["taxRate"]), ref_line["taxType"])
            net = incl - lt
            tx_rows.append({
                **{k: "" for k in tx_rows[0].keys()},
                "storeNo": store["storeNo"],
                "transactionType": "1",
                "checkType": "",
                "canceledFlg": "0",
                "transactionId": tx_id,
                "transactionGroupId": "",
                "transactionDateTime": ref_dt_s,
                "voucherCreationDateTime": ref_dt_s,
                "businessDate": ref_bd,
                "regiId": orig["regiId"],
                "staffId": orig["staffId"],
                "voucherNo": voucher_no(global_seq),
                "resourceName": "",
                "customerCount": 1,
                "itemCount": cnt,
                "orderAmount": ref_line["discountedPrice"] * cnt,
                "orderDiscountTotalAmount": 0,
                "totalAmount": incl,
                "standardTaxTotalAmount": incl if int(ref_line["taxRate"]) == 10 else 0,
                "reducedTaxTotalAmount": incl if int(ref_line["taxRate"]) == 8 else 0,
                "noTaxTotalAmount": 0,
                "taxAmount": lt,
                "includedTaxAmount": lt if ref_line["taxType"] == "0" else 0,
                "excludedTaxAmount": lt if ref_line["taxType"] == "1" else 0,
                "standardTaxAmount": lt if int(ref_line["taxRate"]) == 10 else 0,
                "reducedTaxAmount": lt if int(ref_line["taxRate"]) == 8 else 0,
                "change": 0,
                "customerId": "",
                "customerNo": "",
                "updDateTime": ref_dt_s,
                "regDateTime": ref_dt_s,
                "originalTransactionId": orig["transactionId"],
                "refundType": "1",
                "transactionCanceledDateTime": "",
            })
            line_rows.append({
                **{k: "" for k in line_rows[0].keys()},
                "storeNo": store["storeNo"],
                "transactionId": tx_id,
                "businessDate": ref_bd,
                "transactionDateTime": ref_dt_s,
                "transactionType": "1",
                "orderId": hex32(),
                "productId": ref_line["productId"],
                "productName": ref_line["productName"],
                "productIdForReceipt": ref_line["productName"],
                "categoryId": ref_line["categoryId"],
                "categoryName": ref_line["categoryName"],
                "orderCount": cnt,
                "discountedPrice": ref_line["discountedPrice"],
                "taxRate": ref_line["taxRate"],
                "taxType": ref_line["taxType"],
                "cost": ref_line["cost"],
                "productCd": ref_line["productCd"],
                "consumptionTaxId": ref_line["consumptionTaxId"],
                "printIntendedFlg": "1",
                "displayOrder": 1,
                "sellingByWeightFlg": "0",
                "lineSalesInclTax": incl,
                "lineSalesExclTax": net,
                "lineTaxAmount": lt,
                "lineCost": ref_line["cost"] * cnt,
                "lineGrossProfit": net - ref_line["cost"] * cnt,
                "_canceled": "0",
            })
            pay_rows.append({
                "storeNo": store["storeNo"],
                "transactionId": tx_id,
                "paymentMethodId": "001",
                "paymentDateTime": ref_dt_s,
                "paymentMethodName": "現金",
                "paymentType": "000",
                "amount": incl,
                "standardTaxAmount": lt if int(ref_line["taxRate"]) == 10 else 0,
                "reducedTaxAmount": lt if int(ref_line["taxRate"]) == 8 else 0,
                "noTaxAmount": 0,
                "securitiesFlg": "0",
                "change": 0,
            })

    # -----------------------------------------------------------------------
    # CSV出力
    # -----------------------------------------------------------------------
    def write_csv(name, rows, fields):
        path = os.path.join(DATA, name)
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            w.writeheader()
            for r in rows:
                w.writerow(r)
        return path

    write_csv("stores.csv", store_rows,
              ["storeNo", "storeName", "gyotai", "taxDisplay", "businessHours"])

    write_csv("product_master.csv", product_rows,
              ["storeNo", "productId", "productName", "categoryId", "categoryName",
               "unitPrice", "cost", "consumptionTaxId", "taxRate", "taxType", "taxDisplay", "productCd"])

    write_csv("transactions.csv", tx_rows,
              ["storeNo", "transactionType", "checkType", "canceledFlg", "transactionId",
               "transactionGroupId", "voucherCreationDateTime", "transactionDateTime", "businessDate",
               "transactionCanceledDateTime", "regiId", "staffId", "voucherNo", "resourceName",
               "customerCount", "itemCount", "orderAmount", "orderDiscountTotalAmount", "totalAmount",
               "standardTaxTotalAmount", "reducedTaxTotalAmount", "noTaxTotalAmount", "taxAmount",
               "includedTaxAmount", "excludedTaxAmount", "standardTaxAmount", "reducedTaxAmount",
               "change", "customerId", "customerNo", "updDateTime", "regDateTime",
               "originalTransactionId", "refundType"])

    write_csv("order_lines.csv", line_rows,
              ["storeNo", "transactionId", "businessDate", "transactionDateTime", "transactionType",
               "orderId", "productId", "productName", "productIdForReceipt", "categoryId", "categoryName",
               "orderCount", "discountedPrice", "taxRate", "taxType", "cost", "productCd",
               "consumptionTaxId", "printIntendedFlg", "displayOrder", "sellingByWeightFlg",
               "lineSalesInclTax", "lineSalesExclTax", "lineTaxAmount", "lineCost", "lineGrossProfit"])

    write_csv("payments.csv", pay_rows,
              ["storeNo", "transactionId", "paymentMethodId", "paymentDateTime", "paymentMethodName",
               "paymentType", "amount", "standardTaxAmount", "reducedTaxAmount", "noTaxAmount",
               "securitiesFlg", "change"])

    # -----------------------------------------------------------------------
    # 商品別売上サマリ（月次集計）= 本データの主役
    #   会計(+) と 返品(-) を相殺し、取消(canceledFlg=1)は除外
    # -----------------------------------------------------------------------
    canceled_tx = {t["transactionId"] for t in tx_rows if t.get("canceledFlg") == "1"}
    summary = {}
    for ln in line_rows:
        if ln["transactionId"] in canceled_tx:
            continue
        sign = -1 if ln.get("transactionType") == "1" else 1
        key = (ln["storeNo"], ln["productId"])
        if key not in summary:
            summary[key] = {
                "storeNo": ln["storeNo"], "productId": ln["productId"],
                "productName": ln["productName"], "categoryId": ln["categoryId"],
                "categoryName": ln["categoryName"], "unitPrice": ln["discountedPrice"],
                "qty": 0, "salesInclTax": 0, "salesExclTax": 0, "taxAmount": 0,
                "cost": 0, "grossProfit": 0, "refundQty": 0,
            }
        s = summary[key]
        s["qty"] += sign * ln["orderCount"]
        s["salesInclTax"] += sign * ln["lineSalesInclTax"]
        s["salesExclTax"] += sign * ln["lineSalesExclTax"]
        s["taxAmount"] += sign * ln["lineTaxAmount"]
        s["cost"] += sign * ln["lineCost"]
        s["grossProfit"] += sign * ln["lineGrossProfit"]
        if sign < 0:
            s["refundQty"] += ln["orderCount"]

    summary_rows = []
    for s in summary.values():
        gpr = round(s["grossProfit"] / s["salesExclTax"] * 100, 1) if s["salesExclTax"] else 0
        summary_rows.append({
            **s,
            "period": "2026-05",
            "grossProfitRate": gpr,
        })
    summary_rows.sort(key=lambda r: (r["storeNo"], -r["salesInclTax"]))

    write_csv("product_sales_summary.csv", summary_rows,
              ["period", "storeNo", "productId", "productName", "categoryId", "categoryName",
               "unitPrice", "qty", "refundQty", "salesExclTax", "salesInclTax", "taxAmount",
               "cost", "grossProfit", "grossProfitRate"])

    # -----------------------------------------------------------------------
    # ビューア用データ（viewer/viewer-data.js）— file://でも動くよう埋め込み
    # -----------------------------------------------------------------------
    store_meta = {s["storeNo"]: s for s in store_rows}
    daily = {}  # (storeNo, businessDate) -> {sales, count, customers}
    for t in tx_rows:
        if t.get("canceledFlg") == "1":
            continue
        sign = -1 if t["transactionType"] == "1" else 1
        k = (t["storeNo"], t["businessDate"])
        dd = daily.setdefault(k, {"sales": 0, "count": 0, "customers": 0})
        dd["sales"] += sign * (t["totalAmount"] or 0)
        dd["count"] += sign * 1
        dd["customers"] += sign * (t["customerCount"] or 0)

    viewer = {"period": "2026-05", "stores": [], "products": [], "daily": [], "category": []}
    for s in store_rows:
        viewer["stores"].append(s)
    for r in summary_rows:
        viewer["products"].append({
            "storeNo": r["storeNo"], "productId": r["productId"], "productName": r["productName"],
            "categoryName": r["categoryName"], "qty": r["qty"], "salesInclTax": r["salesInclTax"],
            "salesExclTax": r["salesExclTax"], "cost": r["cost"], "grossProfit": r["grossProfit"],
            "grossProfitRate": r["grossProfitRate"],
        })
    for (sn, bd), v in sorted(daily.items()):
        viewer["daily"].append({"storeNo": sn, "businessDate": bd, **v})
    # カテゴリ別集計
    cat = {}
    for r in summary_rows:
        k = (r["storeNo"], r["categoryName"])
        c = cat.setdefault(k, {"storeNo": r["storeNo"], "categoryName": r["categoryName"],
                               "salesInclTax": 0, "grossProfit": 0, "qty": 0})
        c["salesInclTax"] += r["salesInclTax"]
        c["grossProfit"] += r["grossProfit"]
        c["qty"] += r["qty"]
    viewer["category"] = sorted(cat.values(), key=lambda x: (x["storeNo"], -x["salesInclTax"]))

    import json
    with open(os.path.join(VIEWER, "viewer-data.js"), "w", encoding="utf-8") as f:
        f.write("// 自動生成: generate.py が出力。手で編集しない。\n")
        f.write("window.DEMO_DATA = ")
        f.write(json.dumps(viewer, ensure_ascii=False))
        f.write(";\n")

    # サマリ表示
    print("=== 生成完了 ===")
    print(f"店舗: {len(store_rows)}  商品マスタ: {len(product_rows)}")
    print(f"取引(transactions): {len(tx_rows)}  うち返品: {sum(1 for t in tx_rows if t['transactionType']=='1')}  取消: {len(canceled_tx)}")
    print(f"注文明細(order_lines): {len(line_rows)}")
    print(f"支払(payments): {len(pay_rows)}")
    print(f"商品別売上サマリ(product_sales_summary): {len(summary_rows)} 商品")
    print()
    for s in STORES:
        sn = s["storeNo"]
        tot = sum(r["salesInclTax"] for r in summary_rows if r["storeNo"] == sn)
        gp = sum(r["grossProfit"] for r in summary_rows if r["storeNo"] == sn)
        print(f"  {s['gyotai']:6s} {s['storeName']:24s} 月商(税込)= {tot:>10,} 円  粗利= {gp:>10,} 円")


if __name__ == "__main__":
    main()
