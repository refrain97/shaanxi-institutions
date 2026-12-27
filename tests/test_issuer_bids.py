"""Public record, deadline and provenance checks for the securities tender feed."""

import unittest

from collector import briefs, issuer_bids, mandates, procurement

OFFER = "陕西交通控股集团有限公司债务融资工具主承销商招标公告"


def public_list(title=OFFER, section="tender", total=1, link=None):
    link = link or f"/portal/detail?docid={'a' * 32}&chnlcode={section}&objtype=f"
    return f"""
    <title>陕西交控e采</title>
    <span class="page_hint"><i class="page_hint_psize">20</i><i class="page_hint_ptotal">{total}</i></span>
    <li data-href="{link}"><a title="{title}">{title}</a>
      <script>document.write(( '2026-10-26 17:29:28' ).substring(0, 19));</script>
      <script>document.write(( '2026-11-02 17:00:00' ).substring(0, 19));</script>
    </li>
    """


class IssuerBids(unittest.TestCase):
    def test_only_matching_notices_are_read(self):
        def get(url, params, **kwargs):
            if params["chnlcode"] == "result":
                return public_list("路桥工程项目中标公示", "result")
            return public_list()

        rows, _, _ = issuer_bids.transport(get)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["date"], "2026-10-26")
        self.assertNotIn("dates", rows[0])
        self.assertEqual(rows[0]["level"], "官方目录")
        self.assertTrue(rows[0]["links"][0][0].startswith(issuer_bids.ORIGIN + "/portal/"))

    def test_result_directory_is_not_proof_of_an_award(self):
        page = public_list("公司债券承销商选聘任务中标公示", "result")
        rows = procurement.license_timeline(list(issuer_bids.offers(page, "result")))
        self.assertEqual(rows[0]["stage"], "结果待核")
        self.assertNotIn("中标人是", briefs.bid(rows[0])[1])

    def test_incomplete_pages_or_unrelated_links_are_rejected(self):
        for page in (
            "无法访问",
            public_list(total=2),
            public_list(section="result"),
            public_list(link="https://example.org/unsupported"),
            public_list().replace("document.write", "hidden"),
        ):
            with self.subTest(page=page[:40]), self.assertRaises(ValueError):
                list(issuer_bids.offers(page, "tender"))

    def test_bank_only_tranche_is_not_a_brokerage_opportunity(self):
        title = "商业房地产抵押贷款支持票据（CMBN）承销商选聘（二次）招标公告"
        self.assertEqual(mandates.service(title), "资产证券化")
        self.assertEqual(mandates.service("公司债券承销商选聘（银行类金融机构）招标公告"), "")
        self.assertTrue(mandates.bank_only("本项目投标人须为商业银行。"))
        self.assertFalse(mandates.bank_only("中标人为某商业银行，承销费率 0.15%。"))
        self.assertFalse(mandates.bank_only("投标人须为银行或证券公司。"))
        self.assertFalse(mandates.bank_only("银行标段仅限商业银行，证券公司标段另列。"))
        limits = "本次招标为服务Ⅱ标项。服务Ⅱ标项为商业房地产抵押贷款支持票据承销商-银行类金融机构。"
        self.assertTrue(mandates.bank_only(limits))
        self.assertFalse(mandates.bank_only(limits.replace("本次招标为服务Ⅱ", "本次招标为服务Ⅰ")))
        record = {"id": "x", "kind": "金融招采", "source": "全国公共资源交易平台", "title": title}
        self.assertEqual(procurement.license_timeline([record, dict(record, _bankOnly=True)]), [])

    def test_reports_survive_refresh_without_duplicate_listings(self):
        reports = issuer_bids.reviewed()
        self.assertEqual(issuer_bids.merge(reports), reports)
        self.assertEqual(issuer_bids.merge([dict(reports[0], id="duplicate")]), reports)
        for report in reports:
            self.assertNotIn("银行类金融机构标段", report["title"])
            self.assertLessEqual(len(briefs.bid(report)[1]), 95)
            self.assertTrue(report["links"][0][0].startswith("https://"))
        by_id = {r["id"]: r for r in reports}
        self.assertEqual(by_id["bid-jk-1120"]["stage"], "候选人公示")
        self.assertEqual(mandates.followups(reports)["bid-jk-1120"][0], "bid-jk-1126")
        self.assertEqual(
            by_id["bid-ly-1215"]["dates"],
            [["2026-12-21", "原公告获取文件截止 17:00"], ["2027-01-06", "原公告投标截止 09:30"]],
        )
        self.assertIn("开源证券", by_id["bid-ca-1211"]["body"])
        self.assertIn("bond.sse.com.cn", by_id["bid-ca-1211"]["links"][1][0])
        self.assertEqual(by_id["bid-xl-1218"]["service"], "资产证券化")

    def test_unsubstantiated_deadlines_or_provenance_are_rejected(self):
        entry = next(e for e in issuer_bids.REPORTS if e["id"] == "bid-ly-1215")
        for invalid in (
            dict(entry, submit="2026-12-18 17:00"),
            dict(entry, source=issuer_bids.SOURCE),
            dict(entry, submit=""),
            dict(entry, submit="2027-02-30 08:00"),
        ):
            with self.assertRaises(ValueError):
                issuer_bids.reviewed([invalid])
