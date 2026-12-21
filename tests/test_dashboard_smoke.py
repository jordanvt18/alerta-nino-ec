from __future__ import annotations

from pathlib import Path

import pytest

from alerta_nino_ec.config import DEFAULT_PATHS


def test_streamlit_app_smoke() -> None:
    if not DEFAULT_PATHS.canton_risk_parquet.exists():
        pytest.skip("Processed data artifacts not present yet.")
    from streamlit.testing.v1 import AppTest

    app_path = Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py"
    at = AppTest.from_file(str(app_path), default_timeout=30)
    at.run()
    assert not at.exception, f"Streamlit app raised exception: {at.exception}"
    assert len(at.tabs) == 4
