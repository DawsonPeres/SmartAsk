"图谱/检索/Schema/CSV 域服务单元测试（纯逻辑部分，无需真实 Neo4j/Milvus/MySQL）。"
from __future__ import annotations

from app.services.csv_service import _build_csv, _build_json
from app.services.neo4j_schema_service import _coerce_attributes, _quote_label
from app.services.entity_service import fmm_tokenize


class TestCsvBuild:
    """CSV/JSON 序列化纯函数测试。"""

    CSV_COLUMNS = [("entity_id", "实体ID"), ("entity_name", "实体名称")]

    def test_build_csv_utf8_sig_bom(self) -> None:
        rows = [{"entity_id": "e1", "entity_name": "车门故障"}]
        data = _build_csv(rows, self.CSV_COLUMNS)
        assert data[:3] == b'\xef\xbb\xbf'  # UTF-8 BOM
        assert "车门故障".encode("utf-8") in data

    def test_build_csv_empty(self) -> None:
        data = _build_csv([], self.CSV_COLUMNS)
        assert "实体ID".encode("utf-8") in data  # 空数据仍含表头

    def test_build_json_unicode(self) -> None:
        rows = [{"entity_id": "e1", "entity_name": "受电弓"}]
        data = _build_json(rows)
        assert "受电弓".encode("utf-8") in data


class TestSchemaHelpers:
    """Schema 辅助函数测试。"""

    def test_coerce_attributes(self) -> None:
        coerced = _coerce_attributes(["现象描述", "原因描述"])
        assert isinstance(coerced, list)
        assert len(coerced) == 2
        assert coerced[0].get("attribute_name") == "现象描述"
        assert coerced[0].get("attribute_type") == "string"

    def test_quote_label(self) -> None:
        assert _quote_label("失效模式（故障现象）") == "`失效模式（故障现象）`"
        assert _quote_label("plain") == "`plain`"  # 统一反引号引用


class TestEntityTokenizer:
    """FMM 分词测试。"""

    def test_fmm_tokenize_basic(self) -> None:
        tokens = fmm_tokenize("CR400AF牵引变流器故障")
        assert isinstance(tokens, list)
        assert all(isinstance(t, str) for t in tokens)

    def test_fmm_tokenize_empty(self) -> None:
        assert fmm_tokenize("") == []