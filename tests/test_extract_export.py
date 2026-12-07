"下载待审核抽取结果接口测试（mock csv_service，无需真实 DB/Neo4j）。"
from __future__ import annotations

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


class TestPendingExportRoutes:
    """待审核抽取结果导出接口测试。"""

    def test_pending_export_count(self) -> None:
        """统计接口返回数量。"""
        with patch("app.api.routes.extraction.CsvService.count_pending", return_value={"entity_count": 2, "relation_count": 1, "attribute_count": 3, "total": 6}):
            resp = client.get("/knowledge/doc_1/extraction/export/pending/count")
            assert resp.status_code == 200
            body = resp.json()
            assert body["code"] == 0
            assert body["data"]["entity_count"] == 2
            assert body["data"]["total"] == 6

    def test_pending_export_csv(self) -> None:
        """下载接口返回 CSV 附件。"""
        with patch(
            "app.api.routes.extraction.CsvService.export_pending",
            return_value=(b"\xef\xbb\xbfdata_type,name\r\nentity,e1\r\n", "pending_extraction_doc_1.csv", 1),
        ):
            resp = client.get("/knowledge/doc_1/extraction/export/pending?format=csv")
            assert resp.status_code == 200
            assert "attachment" in resp.headers.get("content-disposition", "")
            assert resp.headers.get("x-row-count") == "1"
            assert resp.content.startswith(b"\xef\xbb\xbf")

    def test_pending_export_empty(self) -> None:
        """无待审核数据时返回空 CSV 不报错。"""
        with patch(
            "app.api.routes.extraction.CsvService.export_pending",
            return_value=(b"\xef\xbb\xbfdata_type,name\r\n", "pending_extraction_doc_2.csv", 0),
        ):
            resp = client.get("/knowledge/doc_2/extraction/export/pending")
            assert resp.status_code == 200
            assert resp.headers.get("x-row-count") == "0"