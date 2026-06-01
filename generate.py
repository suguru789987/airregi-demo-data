# -*- coding: utf-8 -*-
"""
Air レジ 取引情報取得API (/api/transactions) 準拠 デモデータ生成スクリプト
==========================================================================
ラクミーWeb経営管理 × Airレジ の「レジ連携開発」で使用する生のデモデータを生成する。

方針:
  - API仕様書 1.1.1版「IF定義書_01 取引情報取得」のレスポンススキーマに 1:1 準拠
  - ネストしたJSONレスポンス(transactions[].orders[] / .paymentMethods[]) を
    APIオブジェクト＝1CSVテーブルに正規化分割。列はスキーマと完全一致（派生集計列なし）
  - 業態(居酒屋/カフェ/レストラン)ごとに商品マスタ・税区分・客層を作り分け
  - 連携開発のコネクタ側がそのままパース／マッピング検証に使える「生データ」

決定論的（random.seed固定）。何度実行しても同一出力。
"""
import csv
import os
import random
from datetime import date, datetime, timedelta

random.seed(20260501)

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
os.makedirs(DATA, exist_ok=True)

PERIOD_START = date(2026, 5, 1)
PERIOD_END = date(2026, 5, 31)
TZ = "+09:00"

# consumptionTaxId: 01=旧8% / 02=標準10% / 03=軽減8% / 04=非課税
TAX_RATE = {"01": 8, "02": 10, "03": 8, "04": 0}


def hex32():
    return "".join(random.choice("0123456789ABCDEF") for _ in range(32))

def voucher_no(seq):
    return f"{1000 + seq:021d}"

# ---------------------------------------------------------------------------
# 業態定義 + 商品マスタ
#   price は店舗の税表示(taxType)に合わせた表示単価 (0=内税→税込 / 1=外税→税抜)
#   商品: (productId, name, categoryId, categoryName, price, cost, consumptionTaxId, taxType, productCd)
# ---------------------------------------------------------------------------
IZAKAYA = {
    "storeNo": "AKR4698110001", "storeName": "居酒屋 楽味 渋谷店", "gyotai": "居酒屋",
    "taxType": "1", "open": (17, 24), "regiIds": ["0001", "0002"],
    "staffIds": ["0001", "0002", "0003", "0004"], "base_tx_per_day": 26,
    "dow_factor": {0: 0.7, 1: 0.8, 2: 0.9, 3: 1.0, 4: 1.5, 5: 1.7, 6: 1.0},
    "customer_range": (2, 6),
    "products": [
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
    "storeNo": "AKR4698110002", "storeName": "Cafe RAKMY 表参道店", "gyotai": "カフェ",
    "taxType": "0", "open": (8, 20), "regiIds": ["0001"],
    "staffIds": ["0001", "0002", "0003"], "base_tx_per_day": 72,
    "dow_factor": {0: 0.9, 1: 0.95, 2: 1.0, 3: 1.0, 4: 1.1, 5: 1.4, 6: 1.3},
    "customer_range": (1, 3),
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
    "storeNo": "AKR4698110003", "storeName": "Ristorante Rakumy 銀座店", "gyotai": "レストラン",
    "taxType": "0", "open_lunch": (11, 15), "open_dinner": (17, 22),
    "regiIds": ["0001", "0002"], "staffIds": ["0001", "0002", "0003", "0004", "0005"],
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
    # (id, name, paymentType, weight)  000=現金 050=外部連携 101=商品券 102=売掛金
    ("001", "現金",           "000", 35),
    ("010", "クレジットカード", "050", 35),
    ("011", "QRコード決済",    "050", 18),
    ("012", "交通系IC",        "050", 9),
    ("050", "商品券",         "101", 2),
    ("060", "売掛金",         "102", 1),
]


def pick_payment():
    pool = []
    for pid, name, ptype, w in PAYMENT_METHODS:
        pool += [(pid, name, ptype)] * w
    return random.choice(pool)

def line_tax(gross, rate, tax_type):
    if rate == 0:
        return 0
    if tax_type == "0":  # 内税
        return round(gross * rate / (100 + rate))
    return round(gross * rate / 100)  # 外税


# ---------------------------------------------------------------------------
# API スキーマに準拠した空テンプレート（列の順序＝スキーマ順）
# ---------------------------------------------------------------------------
TX_FIELDS = [
    "storeNo",  # ※レスポンス最上位の項目。CSVでは結合キーとして各行に保持
    "transactionType", "checkType", "canceledFlg", "transactionCanceledDateTime",
    "transactionId", "transactionGroupId", "voucherCreationDateTime", "transactionDateTime",
    "nativeAppCheckDateTime", "businessDate", "regiResetDateTime", "regiId", "staffId",
    "voucherNo", "voucherName", "resourceName", "customerCount", "itemCount",
    "orderAmount", "orderDiscountTotalAmount", "orderDiscountInclTaxAmount",
    "orderSurchargeInclTaxAmount", "bundleDiscountInclTaxAmount", "setDiscountInclTaxAmount",
    "taxExclusiveBeforeDiscount", "totalAmount", "standardTaxTotalAmount", "reducedTaxTotalAmount",
    "noTaxTotalAmount", "taxAmount", "includedTaxAmount", "excludedTaxAmount",
    "standardTaxAmount", "reducedTaxAmount", "change", "nonCashChangePaidAmount",
    "nonCashChangeUnpaidAmount", "customerId", "customerNo", "updDateTime", "regDateTime",
    "fixAmount", "standardTaxFixAmount", "reducedTaxFixAmount", "noTaxFixAmount",
    "fixedTotalAmount", "standardTaxFixedTotalAmount", "reducedTaxFixedTotalAmount",
    "noTaxFixedTotalAmount", "originalTransactionId", "refundType", "refundMemo",
    "checkDate", "originalVoucherNo",
]
ORDER_FIELDS = [
    "storeNo", "transactionId",  # ※結合キー（orders[]は取引配下のため親IDを保持）
    "orderId", "productId", "productName", "productIdForReceipt", "categoryId", "categoryName",
    "orderCount", "discountedPrice", "discountType", "discountValue", "taxRate", "taxType",
    "cost", "productCd", "variationId", "variationName1", "variationName2", "discountCount",
    "discountTotal", "courseParentMenuId", "hodaiParentMenuId", "printIntendedFlg",
    "displayOrder", "consumptionTaxId", "sellingByWeightFlg", "orderQuantityStandard",
    "salesUnitName", "salesUnitNameShort", "pricePerUnit", "orderQuantity", "orderQuantityScale",
]
PAY_FIELDS = [
    "storeNo", "transactionId",  # ※結合キー
    "paymentMethodId", "paymentDateTime", "paymentMethodName", "paymentType", "amount",
    "standardTaxAmount", "reducedTaxAmount", "noTaxAmount", "securitiesFlg",
]


def blank_tx():
    return {k: "" for k in TX_FIELDS}


def build_transaction(store, dt, seq, ids):
    products = store["products"]
    cust = random.randint(*store["customer_range"])

    if store["gyotai"] == "居酒屋":
        drinks = [p for p in products if p[2].startswith("010")]
        foods = [p for p in products if not p[2].startswith("010")]
        chosen = random.choices(drinks, k=random.randint(cust, cust * 2 + 1)) + random.choices(foods, k=random.randint(2, 6))
    elif store["gyotai"] == "カフェ":
        chosen = random.choices(products, k=random.randint(1, 4))
    else:
        if ids.get("is_lunch"):
            sets = [p for p in products if p[2] == "0510"]
            others = [p for p in products if p[2] in ("0507", "0509")]
            chosen = random.choices(sets, k=cust) + (random.choices(others, k=random.randint(0, 2)) if random.random() < 0.4 else [])
        else:
            apps = [p for p in products if p[2] in ("0501", "0506")]
            mains = [p for p in products if p[2] in ("0502", "0503", "0504", "0505")]
            drinks = [p for p in products if p[2] in ("0508", "0509")]
            dolce = [p for p in products if p[2] == "0507"]
            chosen = (random.choices(apps, k=random.randint(1, 2)) + random.choices(mains, k=cust)
                      + random.choices(drinks, k=random.randint(1, cust + 1))
                      + (random.choices(dolce, k=random.randint(0, 2)) if random.random() < 0.5 else []))

    agg = {}
    for p in chosen:
        agg.setdefault(p[0], {"p": p, "count": 0})["count"] += 1

    tx_id = ids["tx_id"]
    business_date = dt.strftime("%Y%m%d")
    tx_dt = dt.strftime("%Y-%m-%dT%H:%M:%S") + TZ

    orders = []
    order_amount = total_incl = tax_total = incl_tax = exc_tax = 0
    std_total = red_total = notax_total = std_tax = red_tax = item_count = 0
    seq_disp = 0
    for pid, info in agg.items():
        p = info["p"]; cnt = info["count"]
        (_pid, name, cat_id, cat_name, price, cost, tax_id, p_tax_type, prod_cd) = p
        rate = TAX_RATE[tax_id]
        gross = price * cnt
        lt = line_tax(gross, rate, p_tax_type)
        if p_tax_type == "0":
            incl_line = gross; order_amount += gross; incl_tax += lt
        else:
            incl_line = gross + lt; order_amount += gross; exc_tax += lt
        total_incl += incl_line; tax_total += lt
        if rate == 10:
            std_total += incl_line; std_tax += lt
        elif rate == 8:
            red_total += incl_line; red_tax += lt
        else:
            notax_total += incl_line
        item_count += cnt; seq_disp += 1
        orders.append({
            "storeNo": store["storeNo"], "transactionId": tx_id,
            "orderId": hex32(), "productId": pid, "productName": name,
            "productIdForReceipt": name, "categoryId": cat_id, "categoryName": cat_name,
            "orderCount": cnt, "discountedPrice": price, "discountType": "0", "discountValue": 0,
            "taxRate": str(rate), "taxType": p_tax_type, "cost": cost, "productCd": prod_cd,
            "variationId": "", "variationName1": "", "variationName2": "",
            "discountCount": 0, "discountTotal": 0, "courseParentMenuId": "", "hodaiParentMenuId": "",
            "printIntendedFlg": "1", "displayOrder": seq_disp, "consumptionTaxId": tax_id,
            "sellingByWeightFlg": "0", "orderQuantityStandard": "", "salesUnitName": "",
            "salesUnitNameShort": "", "pricePerUnit": "", "orderQuantity": "", "orderQuantityScale": "",
        })

    pay_id, pay_name, pay_type = pick_payment()
    change = 0
    if pay_type == "000":
        recv = ((total_incl // 1000) + 1) * 1000 if total_incl % 1000 else total_incl
        change = recv - total_incl

    h = blank_tx()
    h.update({
        "storeNo": store["storeNo"], "transactionType": "0", "checkType": "0", "canceledFlg": "0",
        "transactionCanceledDateTime": "", "transactionId": tx_id, "transactionGroupId": tx_id,
        "voucherCreationDateTime": tx_dt, "transactionDateTime": tx_dt, "nativeAppCheckDateTime": tx_dt,
        "businessDate": business_date, "regiResetDateTime": "", "regiId": ids["regiId"],
        "staffId": ids["staffId"], "voucherNo": ids["voucherNo"], "voucherName": f"伝票{ids['voucherNo'][-6:]}",
        "resourceName": ids.get("resourceName", ""), "customerCount": cust, "itemCount": item_count,
        "orderAmount": order_amount, "orderDiscountTotalAmount": 0, "orderDiscountInclTaxAmount": 0,
        "orderSurchargeInclTaxAmount": 0, "bundleDiscountInclTaxAmount": 0, "setDiscountInclTaxAmount": 0,
        "taxExclusiveBeforeDiscount": exc_tax, "totalAmount": total_incl,
        "standardTaxTotalAmount": std_total, "reducedTaxTotalAmount": red_total,
        "noTaxTotalAmount": notax_total, "taxAmount": tax_total, "includedTaxAmount": incl_tax,
        "excludedTaxAmount": exc_tax, "standardTaxAmount": std_tax, "reducedTaxAmount": red_tax,
        "change": change, "nonCashChangePaidAmount": 0, "nonCashChangeUnpaidAmount": 0,
        "customerId": "", "customerNo": "", "updDateTime": tx_dt, "regDateTime": tx_dt,
        "originalTransactionId": "", "refundType": "", "refundMemo": "", "checkDate": "", "originalVoucherNo": "",
    })
    pay = {
        "storeNo": store["storeNo"], "transactionId": tx_id, "paymentMethodId": pay_id,
        "paymentDateTime": tx_dt, "paymentMethodName": pay_name, "paymentType": pay_type,
        "amount": total_incl, "standardTaxAmount": std_tax, "reducedTaxAmount": red_tax,
        "noTaxAmount": 0, "securitiesFlg": "1" if pay_type == "101" else "0",
    }
    return h, orders, pay


def random_time(d, open_range):
    start_h, end_h = open_range
    span_min = (end_h - start_h) * 60
    minute = int(random.triangular(0, span_min, span_min * 0.65))
    base = datetime(d.year, d.month, d.day, start_h % 24, 0, 0)
    return base + timedelta(minutes=minute)


def main():
    tx_rows, order_rows, pay_rows, store_rows = [], [], [], []
    g = 0

    for store in STORES:
        if store["gyotai"] == "レストラン":
            hours = f'{store["open_lunch"][0]:02d}:00-{store["open_lunch"][1]:02d}:00 / {store["open_dinner"][0]:02d}:00-{store["open_dinner"][1]:02d}:00'
        else:
            hours = f'{store["open"][0]:02d}:00-{store["open"][1] % 24:02d}:00'
        store_rows.append({
            "storeNo": store["storeNo"], "storeName": store["storeName"], "gyotai": store["gyotai"],
            "taxDisplay": "内税" if store["taxType"] == "0" else "外税", "businessHours": hours,
        })

        d = PERIOD_START
        while d <= PERIOD_END:
            n_tx = max(1, int(round(store["base_tx_per_day"] * store["dow_factor"][d.weekday()] * random.uniform(0.85, 1.15))))
            for _ in range(n_tx):
                g += 1
                ids = {"tx_id": hex32(), "regiId": random.choice(store["regiIds"]),
                       "staffId": random.choice(store["staffIds"]), "voucherNo": voucher_no(g)}
                if store["gyotai"] == "レストラン":
                    ids["is_lunch"] = random.random() < 0.45
                    dt = random_time(d, store["open_lunch"] if ids["is_lunch"] else store["open_dinner"])
                    ids["resourceName"] = random.choice(["", "", "テーブル1", "テーブル2", "テーブル3", "個室A"])
                elif store["gyotai"] == "居酒屋":
                    dt = random_time(d, store["open"])
                    ids["resourceName"] = random.choice(["", "", "カウンター", "テーブル1", "テーブル2", "個室A", "個室B"])
                else:
                    dt = random_time(d, store["open"]); ids["resourceName"] = ""

                h, orders, pay = build_transaction(store, dt, g, ids)
                if random.random() < 0.012:  # レジ締め前取消
                    h["canceledFlg"] = "1"; h["transactionCanceledDateTime"] = h["transactionDateTime"]
                tx_rows.append(h); order_rows.extend(orders); pay_rows.append(pay)
            d += timedelta(days=1)

        # 返品伝票（約2%・元会計参照）
        store_tx = [t for t in tx_rows if t["storeNo"] == store["storeNo"] and t["transactionType"] == "0" and t["canceledFlg"] == "0"]
        for _ in range(int(len(store_tx) * 0.02)):
            g += 1
            orig = random.choice(store_tx)
            o_orders = [o for o in order_rows if o["transactionId"] == orig["transactionId"]]
            if not o_orders:
                continue
            ro = random.choice(o_orders)
            tx_id = hex32()
            ref_dt = datetime.strptime(orig["transactionDateTime"][:19], "%Y-%m-%dT%H:%M:%S") + timedelta(days=1)
            ref_dt_s = ref_dt.strftime("%Y-%m-%dT%H:%M:%S") + TZ
            rate = int(ro["taxRate"]); ttype = ro["taxType"]; price = ro["discountedPrice"]
            lt = line_tax(price, rate, ttype)
            incl = price if ttype == "0" else price + lt

            h = blank_tx()
            h.update({
                "storeNo": store["storeNo"], "transactionType": "1", "checkType": "", "canceledFlg": "0",
                "transactionCanceledDateTime": "", "transactionId": tx_id, "transactionGroupId": "",
                "voucherCreationDateTime": "", "transactionDateTime": ref_dt_s, "nativeAppCheckDateTime": "",
                "businessDate": ref_dt.strftime("%Y%m%d"), "regiResetDateTime": "", "regiId": orig["regiId"],
                "staffId": orig["staffId"], "voucherNo": voucher_no(g), "voucherName": "", "resourceName": "",
                "customerCount": 1, "itemCount": 1, "orderAmount": price if ttype == "1" else incl,
                "orderDiscountTotalAmount": 0, "orderDiscountInclTaxAmount": 0, "orderSurchargeInclTaxAmount": 0,
                "bundleDiscountInclTaxAmount": 0, "setDiscountInclTaxAmount": 0,
                "taxExclusiveBeforeDiscount": lt if ttype == "1" else 0, "totalAmount": incl,
                "standardTaxTotalAmount": incl if rate == 10 else 0, "reducedTaxTotalAmount": incl if rate == 8 else 0,
                "noTaxTotalAmount": 0, "taxAmount": lt, "includedTaxAmount": lt if ttype == "0" else 0,
                "excludedTaxAmount": lt if ttype == "1" else 0, "standardTaxAmount": lt if rate == 10 else 0,
                "reducedTaxAmount": lt if rate == 8 else 0, "change": "", "nonCashChangePaidAmount": "",
                "nonCashChangeUnpaidAmount": "", "customerId": "", "customerNo": "",
                "updDateTime": ref_dt_s, "regDateTime": ref_dt_s,
                "originalTransactionId": orig["transactionId"], "refundType": "1", "refundMemo": "",
                "checkDate": orig["businessDate"], "originalVoucherNo": orig["voucherNo"],
            })
            order = {k: "" for k in ORDER_FIELDS}
            order.update({
                "storeNo": store["storeNo"], "transactionId": tx_id, "orderId": hex32(),
                "productId": ro["productId"], "productName": ro["productName"],
                "productIdForReceipt": ro["productName"], "categoryId": ro["categoryId"],
                "categoryName": ro["categoryName"], "orderCount": 1, "discountedPrice": price,
                "discountType": "0", "discountValue": 0, "taxRate": ro["taxRate"], "taxType": ttype,
                "cost": ro["cost"], "productCd": ro["productCd"], "discountCount": 0, "discountTotal": 0,
                "printIntendedFlg": "1", "displayOrder": 1, "consumptionTaxId": ro["consumptionTaxId"],
                "sellingByWeightFlg": "0",
            })
            tx_rows.append(h); order_rows.append(order)
            pay_rows.append({
                "storeNo": store["storeNo"], "transactionId": tx_id, "paymentMethodId": "001",
                "paymentDateTime": ref_dt_s, "paymentMethodName": "現金", "paymentType": "000",
                "amount": incl, "standardTaxAmount": lt if rate == 10 else 0,
                "reducedTaxAmount": lt if rate == 8 else 0, "noTaxAmount": 0, "securitiesFlg": "0",
            })

    def write_csv(name, rows, fields):
        with open(os.path.join(DATA, name), "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)

    # APIスキーマ準拠の生データ（主役: orders.csv = 商品別売上明細）
    write_csv("transactions.csv", tx_rows, TX_FIELDS)
    write_csv("orders.csv", order_rows, ORDER_FIELDS)
    write_csv("payment_methods.csv", pay_rows, PAY_FIELDS)
    # 参考: APIレスポンス外の店舗識別マスタ（多業態の判別用）
    write_csv("stores_reference.csv", store_rows,
              ["storeNo", "storeName", "gyotai", "taxDisplay", "businessHours"])

    print("=== 生成完了（APIスキーマ1:1 生データ） ===")
    print(f"transactions.csv      : {len(tx_rows):>6} 行 (会計 {sum(1 for t in tx_rows if t['transactionType']=='0')} / 返品 {sum(1 for t in tx_rows if t['transactionType']=='1')} / 取消 {sum(1 for t in tx_rows if t['canceledFlg']=='1')})")
    print(f"orders.csv (商品別売上): {len(order_rows):>6} 行")
    print(f"payment_methods.csv   : {len(pay_rows):>6} 行")
    print(f"stores_reference.csv  : {len(store_rows):>6} 行 (参考マスタ)")
    print(f"列数: transactions={len(TX_FIELDS)} / orders={len(ORDER_FIELDS)} / payment_methods={len(PAY_FIELDS)}")


if __name__ == "__main__":
    main()
