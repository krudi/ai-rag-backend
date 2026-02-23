from docling.datamodel.pipeline_options import PdfPipelineOptions

import src.ingestion.pipeline as pipeline


def test_pdf_pipeline_options_fast_profile() -> None:
    options = pipeline._build_pdf_pipeline_options("fast")
    assert isinstance(options, PdfPipelineOptions)
    assert options.do_ocr is False
    assert options.force_backend_text is True
    assert float(options.images_scale) == 1.0


def test_pdf_pipeline_options_quality_profile() -> None:
    options = pipeline._build_pdf_pipeline_options("quality")
    assert options.do_ocr is True
    assert options.force_backend_text is False
    assert float(options.images_scale) == 2.0


def test_pdf_pipeline_options_balanced_default() -> None:
    options = pipeline._build_pdf_pipeline_options("unknown")
    assert options.do_ocr is True
    assert options.force_backend_text is False
    assert float(options.images_scale) == 1.0
