# -*- coding: utf-8 -*-
"""
Air レジ 入出金情報取得API (/api/cashInOuts) ＋ 精算情報取得API (/api/regiResets)
準拠 デモデータ生成スクリプト
==========================================================================
generate.py が出力した取引データ(data/transactions.csv ほか)を読み込み、
「入出金」と「精算(レジ締め)」のデモデータを **取引から導出** して生成する。

ねらい:
  - 精算は本来その営業日・レジ端末の取引の集計。取引データから集計するため
    純売上・消費税・支払方法別・割引・返品・サービス料・会計修正が取引と突合する
  - 現金の過不足は「つり銭準備金 + 現金売上 − 現金返金 + 入出金」から想定レジ金額を出し、
    実レジ金額(=金種内訳の合計)との差をdiffAmountとする
  - API仕様書 1.1.1版「02 入出金」「03 精算」のレスポンススキーマに 1:1 準拠

決定論的（random.seed固定）。generate.py を先に実行しておくこと。
"""
import csv
import os
import random
from collections import defaultdict
from datetime import datetime, timedelta

random.seed(20260502)

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")

CHANGE_RESERVE = 30000   # 翌日繰越のつり銭準備金（各レジ固定）
DENOMS = [10000, 5000, 2000, 1000, 500, 100, 50, 10, 5, 1]

# レジ締め時刻（営業日終了後）。(時, 日のオフセット)
RESET_TIME = {
    "居酒屋": (1, 1),    # 翌日01:00
    "カフェ": (20, 0),   # 当日20:30
    "レストラン": (22, 0),  # 当日22:45
}
RESET_MIN = {"居酒屋": 0, "カフェ": 30, "レストラン": 45}

CASHIN_COMMENTS = ["釣銭準備金の補充", "両替（千円札補充）", "釣銭追加投入"]
CASHOUT_COMMENTS = ["仕入れ支払い（現金）", "備品購入", "おしぼり代支払い", "経費精算（タクシー代）"]


def rd(name):
    with open(os.path.join(DATA, name), encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

def to_dt(s):
    return datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")

def i(v):
    return int(v) if v not in ("", None) else 0

def reset_dt_for(gyotai, business_date):
    d = datetime.strptime(business_date, "%Y%m%d")
    h, dayoff = RESET_TIME[gyotai]
    return d + timedelta(days=dayoff, hours=h, minutes=RESET_MIN[gyotai])

def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S") + "+09:00"

def decompose(amount):
    """金額を金種枚数に分解（greedy）。負やゼロは全0。"""
    res = {}
    rem = max(0, amount)
    for d in DENOMS:
        res[d] = rem // d
        rem -= res[d] * d
    return res


def main():
    stores = {s["storeNo"]: s for s in rd("stores_reference.csv")}
    tx = rd("transactions.csv")
    pays = rd("payment_methods.csv")
    discs = rd("discounts.csv")
    svcs = rd("service_charges.csv")

    pay_by_tx = defaultdict(list)
    for p in pays:
        pay_by_tx[p["transactionId"]].append(p)
    disc_by_tx = defaultdict(list)
    for d in discs:
        disc_by_tx[d["transactionId"]].append(d)
    svc_by_tx = defaultdict(list)
    for s in svcs:
        svc_by_tx[s["transactionId"]].append(s)

    # -----------------------------------------------------------------------
    # ① 入出金（cashInOuts）を営業日×店舗で生成（精算の現金計算に使用）
    # -----------------------------------------------------------------------
    # 営業日ごとに実在するregiIdを把握
    regi_by_day = defaultdict(set)  # (storeNo, businessDate) -> {regiId}
    for t in tx:
        if t["transactionType"] == "0" and t["canceledFlg"] != "1":
            regi_by_day[(t["storeNo"], t["businessDate"])].add(t["regiId"])

    cashinout_rows = []
    cio_by_group = defaultdict(list)  # (storeNo, businessDate, regiId) -> [amount...]
    g = 0
    for (sn, bd), regis in sorted(regi_by_day.items()):
        gyotai = stores[sn]["gyotai"]
        regis = sorted(regis)
        n = random.choices([0, 1, 2, 3], weights=[45, 30, 18, 7])[0]
        for _ in range(n):
            g += 1
            regi = random.choice(regis)
            is_in = random.random() < 0.45
            if is_in:
                amount = random.choice([5000, 10000, 10000, 20000])
                comment = random.choice(CASHIN_COMMENTS)
            else:
                amount = -random.choice([1000, 2000, 3000, 5000])
                comment = random.choice(CASHOUT_COMMENTS)
            # 操作時刻は営業日の適当な時間帯
            base = datetime.strptime(bd, "%Y%m%d") + timedelta(hours=random.randint(11, 22), minutes=random.randint(0, 59))
            cashinout_rows.append({
                "storeNo": sn, "regiOperationHistId": f"RH{g:08d}", "regiId": regi,
                "staffId": random.choice(["0001", "0002"]),
                "regiOperationDateTime": iso(base), "businessDate": bd,
                "regiResetDateTime": iso(reset_dt_for(gyotai, bd)),
                "amount": amount, "comment": comment,
            })
            cio_by_group[(sn, bd, regi)].append(amount)

    # -----------------------------------------------------------------------
    # ② 精算（regiResets）を (店舗, 営業日, レジ) 単位で取引から集計
    # -----------------------------------------------------------------------
    groups = defaultdict(lambda: {"sales": [], "refunds": []})
    for t in tx:
        if t["canceledFlg"] == "1":
            continue
        key = (t["storeNo"], t["businessDate"], t["regiId"])
        if t["transactionType"] == "0":
            groups[key]["sales"].append(t)
        else:
            groups[key]["refunds"].append(t)

    reset_rows, rr_pay_rows, rr_disc_rows, rr_svc_rows, rr_refund_rows = [], [], [], [], []

    for (sn, bd, regi), grp in sorted(groups.items()):
        sales_tx = grp["sales"]
        refund_tx = grp["refunds"]
        if not sales_tx and not refund_tx:
            continue
        gyotai = stores[sn]["gyotai"]
        tax_disp = stores[sn]["taxDisplay"]
        rr_id = f"{sn}-{bd}-{regi}"
        reset_dt = reset_dt_for(gyotai, bd)

        # --- 売上集計（会計 − 返品） ---
        def sums(rows):
            d = defaultdict(int)
            for t in rows:
                d["total"] += i(t["totalAmount"])
                d["tax"] += i(t["taxAmount"])
                d["stdTotal"] += i(t["standardTaxTotalAmount"])
                d["redTotal"] += i(t["reducedTaxTotalAmount"])
                d["noTotal"] += i(t["noTaxTotalAmount"])
                d["stdTax"] += i(t["standardTaxAmount"])
                d["redTax"] += i(t["reducedTaxAmount"])
                d["incTax"] += i(t["includedTaxAmount"])
                d["excTax"] += i(t["excludedTaxAmount"])
                d["items"] += i(t["itemCount"])
                d["cust"] += i(t["customerCount"])
            return d
        S = sums(sales_tx)
        R = sums(refund_tx)

        sales = S["total"] - R["total"]                      # 総売上(税込・割引返品含む)
        tax_total = S["tax"] - R["tax"]
        net_sales = sales - tax_total                         # 純売上(税抜)
        std_sales = (S["stdTotal"] - S["stdTax"]) - (R["stdTotal"] - R["stdTax"])
        red_sales = (S["redTotal"] - S["redTax"]) - (R["redTotal"] - R["redTax"])
        no_sales = S["noTotal"] - R["noTotal"]
        std_tax = S["stdTax"] - R["stdTax"]
        red_tax = S["redTax"] - R["redTax"]
        inc_tax = S["incTax"] - R["incTax"]
        exc_tax = S["excTax"] - R["excTax"]

        # --- 支払方法別(paymentMethods[]): 会計のみ ---
        pm = defaultdict(lambda: {"name": "", "type": "", "count": 0, "amount": 0, "std": 0, "red": 0, "no": 0})
        cash_sales = 0
        for t in sales_tx:
            for p in pay_by_tx[t["transactionId"]]:
                k = p["paymentMethodId"]
                pm[k]["name"] = p["paymentMethodName"]; pm[k]["type"] = p["paymentType"]
                pm[k]["count"] += 1; pm[k]["amount"] += i(p["amount"])
                pm[k]["std"] += i(p["standardTaxAmount"]); pm[k]["red"] += i(p["reducedTaxAmount"]); pm[k]["no"] += i(p["noTaxAmount"])
                if p["paymentType"] == "000":
                    cash_sales += i(p["amount"])
        for pid, v in sorted(pm.items()):
            rr_pay_rows.append({"storeNo": sn, "regiResetId": rr_id, "paymentMethodId": pid,
                                "paymentMethodName": v["name"], "paymentType": v["type"], "count": v["count"],
                                "amount": v["amount"], "standardTaxAmount": v["std"], "reducedTaxAmount": v["red"],
                                "noTaxAmount": v["no"]})

        # --- 返金方法(refundMethods[]) ＋ 返品集計 ---
        rm = defaultdict(lambda: {"name": "", "count": 0, "amount": 0})
        cash_refund = 0
        std_refund = red_refund = no_refund = std_refund_tax = red_refund_tax = 0
        for t in refund_tx:
            std_refund += i(t["standardTaxTotalAmount"]); red_refund += i(t["reducedTaxTotalAmount"]); no_refund += i(t["noTaxTotalAmount"])
            std_refund_tax += i(t["standardTaxAmount"]); red_refund_tax += i(t["reducedTaxAmount"])
            for p in pay_by_tx[t["transactionId"]]:
                k = p["paymentMethodId"]
                rm[k]["name"] = p["paymentMethodName"]
                rm[k]["count"] += 1; rm[k]["amount"] += i(p["amount"])
                if p["paymentType"] == "000":
                    cash_refund += i(p["amount"])
        for rid, v in sorted(rm.items()):
            rr_refund_rows.append({"storeNo": sn, "regiResetId": rr_id, "refundMethodId": rid,
                                   "refundMethodName": v["name"], "count": v["count"], "amount": -v["amount"]})
        refund_count = len(refund_tx)
        refund_amount = R["total"]

        # --- 全体割引(discounts[]) ---
        dd = defaultdict(lambda: {"name": "", "type": "", "count": 0, "amount": 0})
        for t in sales_tx:
            for d in disc_by_tx[t["transactionId"]]:
                k = d["discountId"]
                dd[k]["name"] = d["discountName"]; dd[k]["type"] = d["discountType"]
                dd[k]["count"] += 1; dd[k]["amount"] += i(d["discountAmount"])
        for did, v in sorted(dd.items()):
            rr_disc_rows.append({"storeNo": sn, "regiResetId": rr_id, "discountId": did,
                                 "discountName": v["name"], "count": v["count"], "discountAmount": -v["amount"]})

        # --- サービス料(serviceCharges[]) ---
        sc = defaultdict(lambda: {"name": "", "count": 0, "amount": 0})
        for t in sales_tx:
            for s in svc_by_tx[t["transactionId"]]:
                k = s["serviceChargeId"]
                sc[k]["name"] = s["serviceChargeName"]
                sc[k]["count"] += 1; sc[k]["amount"] += i(s["serviceChargeAmount"])
        for sid, v in sorted(sc.items()):
            rr_svc_rows.append({"storeNo": sn, "regiResetId": rr_id, "serviceChargeId": sid,
                                "serviceChargeName": v["name"], "count": v["count"], "serviceChargeAmount": v["amount"]})

        # --- 会計修正 ---
        fix_rows = [t for t in sales_tx if t["checkType"] == "2"]
        fix_count = len(fix_rows)
        fix_amount = sum(i(t["fixAmount"]) for t in fix_rows)

        # --- 入出金 ---
        cios = cio_by_group.get((sn, bd, regi), [])
        cash_in = sum(a for a in cios if a > 0); cash_in_cnt = sum(1 for a in cios if a > 0)
        cash_out = sum(a for a in cios if a < 0); cash_out_cnt = sum(1 for a in cios if a < 0)

        # --- 現金過不足 ---
        deposit = 0
        estimate = CHANGE_RESERVE + cash_sales - cash_refund + cash_in + cash_out - deposit
        diff = random.choices([0, 0, 0, 0, -100, 100, -500, 500, -1000], weights=[60, 8, 8, 8, 4, 4, 3, 3, 2])[0]
        if estimate + diff < 0:
            diff = 0
        real = estimate + diff
        cash = decompose(real)

        # --- 領収書 ---
        receipt_cnt = sum(1 for t in sales_tx if i(t["totalAmount"]) >= 3000 and random.random() < 0.25)
        receipt_amt = 0
        if receipt_cnt:
            big = [i(t["totalAmount"]) for t in sales_tx if i(t["totalAmount"]) >= 3000]
            receipt_amt = sum(random.sample(big, min(receipt_cnt, len(big)))) if big else 0

        times = [to_dt(t["transactionDateTime"]) for t in sales_tx + refund_tx]
        report_from = min(times) if times else reset_dt

        reset_rows.append({
            "storeNo": sn, "regiResetId": rr_id, "businessDate": bd,
            "regiResetDateTime": iso(reset_dt), "regiId": regi,
            "reportDateTimeFrom": iso(report_from), "reportDateTimeTo": iso(reset_dt),
            "salesFormType": "1", "sales": sales, "orderCount": S["items"], "netSales": net_sales,
            "taxTotalAmount": tax_total, "standardTaxSales": std_sales, "reducedTaxSales": red_sales,
            "noTaxSales": no_sales, "standardTaxTotalAmount": std_tax, "reducedTaxTotalAmount": red_tax,
            "excludedTaxTotalAmount": exc_tax, "includedTaxTotalAmount": inc_tax,
            "nonCashChangeUnpaidCount": 0, "nonCashChangeUnpaidAmount": 0,
            "nonCashChangePaidCount": 0, "nonCashChangePaidAmount": 0,
            "refundCount": refund_count, "refundAmount": refund_amount,
            "standardTaxRefundAmount": std_refund, "reducedTaxRefundAmount": red_refund,
            "noTaxRefundAmount": no_refund, "standardTaxRefundTaxAmount": std_refund_tax,
            "reducedTaxRefundTaxAmount": red_refund_tax,
            "fixTotalCount": fix_count, "fixAmount": fix_amount,
            "checkCount": len(sales_tx), "groupCount": len(sales_tx), "customerCount": S["cust"],
            "formalReceiptIssueCount": receipt_cnt, "formalReceiptAmount": receipt_amt,
            "cashInOutAmount": cash_in + cash_out, "cashInCount": cash_in_cnt, "cashInAmount": cash_in,
            "cashOutCount": cash_out_cnt, "cashOutAmount": cash_out,
            "realAmount": real, "estimateAmount": estimate, "diffAmount": diff,
            "changeReserve": CHANGE_RESERVE, "depositAmount": deposit,
            "cash10000": cash[10000], "cash5000": cash[5000], "cash2000": cash[2000],
            "cash1000": cash[1000], "cash500": cash[500], "cash100": cash[100], "cash50": cash[50],
            "cash10": cash[10], "cash5": cash[5], "cash1": cash[1],
            "comment": "" if diff == 0 else random.choice(["レジ点検時の数え間違い", "つり銭渡し間違いの可能性", ""]),
            "staffId": "0001",
        })

    # 店舗レベル: 伝票削除(レスポンス最上位項目)
    store_summary = []
    for sn, s in stores.items():
        canceled = [t for t in tx if t["storeNo"] == sn and t["canceledFlg"] == "1"]
        store_summary.append({
            "storeNo": sn,
            "voucherCanceledCount": 0, "voucherCanceledAmount": 0,
            "checkedVoucherCanceledCount": len(canceled),
            "checkedVoucherCanceledAmount": sum(i(t["totalAmount"]) for t in canceled),
        })

    # -----------------------------------------------------------------------
    # CSV出力
    # -----------------------------------------------------------------------
    def write_csv(name, rows, fields):
        with open(os.path.join(DATA, name), "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            w.writeheader(); w.writerows(rows)

    write_csv("cash_in_outs.csv", cashinout_rows,
              ["storeNo", "regiOperationHistId", "regiId", "staffId", "regiOperationDateTime",
               "businessDate", "regiResetDateTime", "amount", "comment"])

    write_csv("regi_resets.csv", reset_rows,
              ["storeNo", "regiResetId", "businessDate", "regiResetDateTime", "regiId",
               "reportDateTimeFrom", "reportDateTimeTo", "salesFormType", "sales", "orderCount",
               "netSales", "taxTotalAmount", "standardTaxSales", "reducedTaxSales", "noTaxSales",
               "standardTaxTotalAmount", "reducedTaxTotalAmount", "excludedTaxTotalAmount",
               "includedTaxTotalAmount", "nonCashChangeUnpaidCount", "nonCashChangeUnpaidAmount",
               "nonCashChangePaidCount", "nonCashChangePaidAmount", "refundCount", "refundAmount",
               "standardTaxRefundAmount", "reducedTaxRefundAmount", "noTaxRefundAmount",
               "standardTaxRefundTaxAmount", "reducedTaxRefundTaxAmount", "fixTotalCount", "fixAmount",
               "checkCount", "groupCount", "customerCount", "formalReceiptIssueCount", "formalReceiptAmount",
               "cashInOutAmount", "cashInCount", "cashInAmount", "cashOutCount", "cashOutAmount",
               "realAmount", "estimateAmount", "diffAmount", "changeReserve", "depositAmount",
               "cash10000", "cash5000", "cash2000", "cash1000", "cash500", "cash100", "cash50",
               "cash10", "cash5", "cash1", "comment", "staffId"])

    write_csv("regi_reset_payments.csv", rr_pay_rows,
              ["storeNo", "regiResetId", "paymentMethodId", "paymentMethodName", "paymentType",
               "count", "amount", "standardTaxAmount", "reducedTaxAmount", "noTaxAmount"])
    write_csv("regi_reset_discounts.csv", rr_disc_rows,
              ["storeNo", "regiResetId", "discountId", "discountName", "count", "discountAmount"])
    write_csv("regi_reset_service_charges.csv", rr_svc_rows,
              ["storeNo", "regiResetId", "serviceChargeId", "serviceChargeName", "count", "serviceChargeAmount"])
    write_csv("regi_reset_refund_methods.csv", rr_refund_rows,
              ["storeNo", "regiResetId", "refundMethodId", "refundMethodName", "count", "amount"])
    write_csv("regi_resets_store_summary.csv", store_summary,
              ["storeNo", "voucherCanceledCount", "voucherCanceledAmount",
               "checkedVoucherCanceledCount", "checkedVoucherCanceledAmount"])

    # サマリ
    print("=== 入出金・精算 生成完了（取引から導出） ===")
    print(f"cash_in_outs.csv             : {len(cashinout_rows):>5} 行（入金 {sum(1 for r in cashinout_rows if r['amount']>0)} / 出金 {sum(1 for r in cashinout_rows if r['amount']<0)}）")
    print(f"regi_resets.csv              : {len(reset_rows):>5} 行（店舗×営業日×レジ の精算）")
    print(f"regi_reset_payments.csv      : {len(rr_pay_rows):>5} 行")
    print(f"regi_reset_discounts.csv     : {len(rr_disc_rows):>5} 行")
    print(f"regi_reset_service_charges.csv: {len(rr_svc_rows):>4} 行")
    print(f"regi_reset_refund_methods.csv: {len(rr_refund_rows):>5} 行")
    for sn, s in stores.items():
        rows = [r for r in reset_rows if r["storeNo"] == sn]
        print(f"  {s['gyotai']:6s} 精算 {len(rows):>3}件  純売上(税抜)計= {sum(r['netSales'] for r in rows):>10,} 円  過不足発生= {sum(1 for r in rows if r['diffAmount']!=0)}件")


if __name__ == "__main__":
    main()
