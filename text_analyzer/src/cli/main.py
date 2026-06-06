"""
Command-line interface for the legal document analysis pipeline.

Usage:
    python -m src.cli.main <subcommand> [options]

Subcommands:
    setup       Verify environment and paths
    process     Ingest documents and extract paragraphs
    search      Run keyword/phrase/regex search on processed documents
    chronology  Build and export a chronological date table
    compare     Compare document pairs for similarity and contradictions
    export      Export evidence table to CSV, Excel, and/or JSON
    pipeline    Run the full end-to-end pipeline
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


# ── Helpers ────────────────────────────────────────────────────────────────────

def _init_app(expediente_id: str = "") -> tuple:
    """Bootstrap logging and settings; return (settings, search_terms)."""
    from src.core.config import load_search_terms, load_settings
    from src.core.logging_utils import setup_logging
    from src.core.paths import PATHS

    settings = load_settings()
    if expediente_id:
        settings.project.expediente_id = expediente_id

    PATHS.ensure_dirs()

    log_file = PATHS.root / settings.logging.log_file if settings.logging.log_to_file else None
    setup_logging(
        level=settings.logging.level,
        log_to_file=settings.logging.log_to_file,
        log_file=log_file,
    )

    search_terms = load_search_terms()
    return settings, search_terms


# ── Subcommand: setup ──────────────────────────────────────────────────────────

def cmd_setup(args: argparse.Namespace) -> int:
    """Verify the environment: spaCy model, paths, and optional heavy models."""
    settings, _ = _init_app()
    from src.core.paths import PATHS

    print("Checking environment...")

    # spaCy
    try:
        from src.nlp.spacy_pipeline import get_nlp
        nlp = get_nlp(settings.nlp.spacy_model)
        print(f"  [OK] spaCy model '{settings.nlp.spacy_model}' loaded")
    except RuntimeError as exc:
        print(f"  [FAIL] spaCy: {exc}")
        return 1

    # Paths
    PATHS.ensure_dirs()
    print(f"  [OK] Data directories exist under {PATHS.data_dir}")

    if not args.check_only:
        # Sentence-transformers (lazy download)
        print(f"  Checking sentence-transformers model '{settings.semantic.model_name}'...")
        try:
            from src.nlp.semantic_search import get_encoder
            get_encoder(settings.semantic.model_name)
            print(f"  [OK] sentence-transformers model ready")
        except Exception as exc:
            print(f"  [WARN] sentence-transformers: {exc}")

    print("\nSetup check complete.")
    return 0


# ── Subcommand: process ────────────────────────────────────────────────────────

def cmd_process(args: argparse.Namespace) -> int:
    """Ingest documents from input_dir, extract paragraphs, save to processed/."""
    settings, _ = _init_app(args.expediente)
    from src.core.paths import PATHS
    from src.ingestion.loader import load_directory
    from src.nlp.spacy_pipeline import get_nlp
    from src.analysis.paragraph_extractor import extract_paragraphs, paragraphs_to_dict

    import orjson

    input_dir = Path(args.input_dir) if args.input_dir else PATHS.input_dir
    ocr = args.ocr

    print(f"Loading documents from {input_dir} ...")
    documents = load_directory(input_dir=input_dir, ocr_enabled=ocr, settings=settings)

    if not documents:
        print("No documents found.")
        return 0

    nlp = get_nlp(settings.nlp.spacy_model)
    total_paras = 0

    for doc in documents:
        paragraphs = extract_paragraphs(
            doc, nlp,
            min_tokens=settings.nlp.min_paragraph_tokens,
            max_chars=settings.nlp.max_paragraph_chars,
        )

        # Append paragraphs to the processed JSON
        json_path = PATHS.processed_json(doc.doc_id)
        if json_path.exists():
            data = orjson.loads(json_path.read_bytes())
        else:
            data = {"doc_id": doc.doc_id, "source_path": str(doc.source_path), "pages": []}

        data["paragraphs"] = paragraphs_to_dict(paragraphs)
        json_path.write_bytes(orjson.dumps(data, option=orjson.OPT_INDENT_2))

        print(f"  {doc.doc_id}: {len(paragraphs)} paragraph(s) → {json_path.name}")
        total_paras += len(paragraphs)

    print(f"\nProcessed {len(documents)} document(s), {total_paras} paragraph(s) total.")
    return 0


# ── Subcommand: search ─────────────────────────────────────────────────────────

def cmd_search(args: argparse.Namespace) -> int:
    """Run keyword / phrase / regex matching on processed documents."""
    settings, search_terms = _init_app(args.expediente)
    from src.core.paths import PATHS
    from src.ingestion.loader import load_intermediate_json, DocumentLoadError
    from src.analysis.paragraph_extractor import paragraphs_from_dict
    from src.nlp.keyword_matcher import KeywordMatcher

    import orjson
    import pandas as pd

    matcher = KeywordMatcher(search_terms)
    all_results = []

    processed_files = sorted(PATHS.processed_dir.glob("*.json"))
    if not processed_files:
        print("No processed documents found. Run 'process' first.")
        return 1

    for json_path in processed_files:
        data = orjson.loads(json_path.read_bytes())
        paragraphs = paragraphs_from_dict(data.get("paragraphs", []))
        if not paragraphs:
            continue

        doc_id = data["doc_id"]
        results = matcher.match_document(paragraphs, doc_id=doc_id)

        if args.theme:
            results = [r for r in results if r.theme == args.theme]

        all_results.extend(results)

    if not all_results:
        print("No matches found.")
        return 0

    # Display summary table
    rows = [
        {
            "doc": r.doc_id,
            "tema": r.theme,
            "termino": r.term_detected,
            "pagina": r.page_number,
            "parrafo_id": r.para_id,
            "actor": r.actor_mentioned,
        }
        for r in all_results
    ]
    df = pd.DataFrame(rows)
    print(df.to_string(index=False))
    print(f"\nTotal: {len(all_results)} coincidencia(s)")
    return 0


# ── Subcommand: chronology ─────────────────────────────────────────────────────

def cmd_chronology(args: argparse.Namespace) -> int:
    """Extract all dates from processed documents and export a chronological table."""
    settings, _ = _init_app(args.expediente)
    from src.core.paths import PATHS
    from src.analysis.paragraph_extractor import paragraphs_from_dict
    from src.analysis.chronology_builder import build_chronology, chronology_to_dataframe
    from src.nlp.spacy_pipeline import get_nlp
    from src.nlp.temporal_extractor import extract_dates_from_paragraph
    from src.export.csv_exporter import export_csv
    from src.export.excel_exporter import export_excel

    import orjson

    nlp = get_nlp(settings.nlp.spacy_model)
    all_dates = []
    paragraphs_by_id = {}

    for json_path in sorted(PATHS.processed_dir.glob("*.json")):
        data = orjson.loads(json_path.read_bytes())
        paragraphs = paragraphs_from_dict(data.get("paragraphs", []))
        for para in paragraphs:
            paragraphs_by_id[para.para_id] = para
            spacy_doc = nlp(para.text)
            dates = extract_dates_from_paragraph(
                spacy_doc,
                para_id=para.para_id,
                doc_id=para.doc_id,
                page_number=para.page_number,
            )
            all_dates.extend(dates)

    if not all_dates:
        print("No dates detected in processed documents.")
        return 0

    entries = build_chronology(all_dates, paragraphs_by_id)
    df = chronology_to_dataframe(entries)

    exp_id = args.expediente or "cronologia"
    out_csv = PATHS.exports_dir / f"{exp_id}_cronologia.csv"
    out_xlsx = PATHS.exports_dir / f"{exp_id}_cronologia.xlsx"
    export_csv(df, out_csv, encoding=settings.export.csv_encoding)
    export_excel(df, out_xlsx, sheet_name="cronologia")

    print(f"Cronología exportada: {out_csv.name}, {out_xlsx.name} ({len(df)} fechas)")
    return 0


# ── Subcommand: compare ────────────────────────────────────────────────────────

def cmd_compare(args: argparse.Namespace) -> int:
    """Run semantic + NLI comparison between document pairs."""
    settings, _ = _init_app(args.expediente)
    from src.core.paths import PATHS
    from src.analysis.paragraph_extractor import paragraphs_from_dict
    from src.analysis.comparison_engine import compare_all_in_expediente

    import orjson

    paragraphs_map = {}
    for json_path in sorted(PATHS.processed_dir.glob("*.json")):
        data = orjson.loads(json_path.read_bytes())
        paragraphs = paragraphs_from_dict(data.get("paragraphs", []))
        if paragraphs:
            paragraphs_map[data["doc_id"]] = paragraphs

    # Optional filter by specific pair
    if args.doc_a and args.doc_b:
        paragraphs_map = {
            k: v for k, v in paragraphs_map.items()
            if k in (args.doc_a, args.doc_b)
        }

    if len(paragraphs_map) < 2:
        print("Need at least 2 processed documents to compare.")
        return 1

    run_nli = not args.no_nli
    run_diff = args.diff

    print(f"Comparing {len(paragraphs_map)} document(s)...")
    results = compare_all_in_expediente(
        paragraphs_map=paragraphs_map,
        settings=settings,
        run_nli=run_nli,
        run_diff=run_diff,
    )

    # Persist results to cache
    exp_id = args.expediente or "comparacion"
    cache_path = PATHS.cache_file(exp_id, "comparisons")
    with open(cache_path, "wb") as fh:
        for r in results:
            fh.write(
                orjson.dumps({
                    "doc_a": r.doc_id_a, "doc_b": r.doc_id_b,
                    "para_a": r.para_id_a, "para_b": r.para_id_b,
                    "sim": r.similarity_score, "nli_label": r.nli_label,
                    "nli_score": r.nli_score, "clase": r.classification,
                }) + b"\n"
            )

    # Print summary
    from collections import Counter
    counts = Counter(r.classification for r in results)
    print(f"\nResultados de comparación ({len(results)} pares):")
    for cls, cnt in sorted(counts.items()):
        print(f"  {cls}: {cnt}")
    return 0


# ── Subcommand: export ─────────────────────────────────────────────────────────

def cmd_export(args: argparse.Namespace) -> int:
    """Assemble and export the master evidence table."""
    settings, search_terms = _init_app(args.expediente)
    from src.core.paths import PATHS
    from src.analysis.paragraph_extractor import paragraphs_from_dict
    from src.analysis.evidence_builder import build_evidence_dataframe, merge_evidence_dataframes
    from src.nlp.keyword_matcher import KeywordMatcher
    from src.nlp.spacy_pipeline import get_nlp
    from src.nlp.temporal_extractor import extract_dates_from_paragraph
    from src.export.csv_exporter import export_csv
    from src.export.excel_exporter import export_excel
    from src.export.json_exporter import export_json, export_summary_json

    import orjson

    exp_id = args.expediente or "expediente"
    nlp = get_nlp(settings.nlp.spacy_model)
    matcher = KeywordMatcher(search_terms)
    all_dfs = []

    for json_path in sorted(PATHS.processed_dir.glob("*.json")):
        data = orjson.loads(json_path.read_bytes())
        paragraphs = paragraphs_from_dict(data.get("paragraphs", []))
        if not paragraphs:
            continue

        doc_id = data["doc_id"]
        paragraphs_by_id = {p.para_id: p for p in paragraphs}

        # Keyword matching
        match_results = matcher.match_document(paragraphs, doc_id=doc_id)

        # Date extraction
        dates_by_para: dict = {}
        for para in paragraphs:
            spacy_doc = nlp(para.text)
            dates = extract_dates_from_paragraph(
                spacy_doc, para_id=para.para_id, doc_id=doc_id, page_number=para.page_number
            )
            if dates:
                dates_by_para[para.para_id] = dates

        df = build_evidence_dataframe(
            match_results=match_results,
            paragraphs_by_id=paragraphs_by_id,
            dates_by_para=dates_by_para,
            comparisons_by_para={},
            expediente_id=exp_id,
        )
        all_dfs.append(df)

    if not all_dfs:
        print("No evidence data to export.")
        return 0

    evidence_df = merge_evidence_dataframes(all_dfs)
    fmt = (args.format or "all").lower()

    if fmt in ("csv", "all"):
        export_csv(evidence_df, PATHS.export_file(exp_id, "csv"), encoding=settings.export.csv_encoding)
    if fmt in ("excel", "all"):
        export_excel(evidence_df, PATHS.export_file(exp_id, "xlsx"), sheet_name=settings.export.excel_sheet_name)
    if fmt in ("json", "all"):
        export_json(evidence_df, PATHS.export_file(exp_id, "json"), indent=settings.export.json_indent)

    print(f"Exportados {len(evidence_df)} registros para expediente '{exp_id}'")
    return 0


# ── Subcommand: pipeline ───────────────────────────────────────────────────────

def cmd_pipeline(args: argparse.Namespace) -> int:
    """Run the full end-to-end pipeline: process → search → chronology → compare → export."""
    print("=== PIPELINE INICIO ===")

    class _Args:
        pass

    # process
    p_args = _Args()
    p_args.expediente = args.expediente
    p_args.input_dir = args.input_dir
    p_args.ocr = args.ocr
    rc = cmd_process(p_args)
    if rc != 0:
        return rc

    # chronology
    c_args = _Args()
    c_args.expediente = args.expediente
    cmd_chronology(c_args)

    # compare (optional NLI)
    cmp_args = _Args()
    cmp_args.expediente = args.expediente
    cmp_args.doc_a = None
    cmp_args.doc_b = None
    cmp_args.no_nli = args.no_nli
    cmp_args.diff = False
    cmd_compare(cmp_args)

    # export
    e_args = _Args()
    e_args.expediente = args.expediente
    e_args.format = "all"
    cmd_export(e_args)

    print("=== PIPELINE COMPLETO ===")
    return 0


# ── Parser ─────────────────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="text_analyzer",
        description="Análisis documental jurídico en español",
    )
    sub = parser.add_subparsers(dest="command", metavar="subcommand")

    # setup
    p_setup = sub.add_parser("setup", help="Verificar entorno y modelos")
    p_setup.add_argument("--check-only", action="store_true", help="Solo verificar spaCy, sin descargar modelos pesados")
    p_setup.set_defaults(func=cmd_setup)

    # process
    p_proc = sub.add_parser("process", help="Ingestar documentos y extraer párrafos")
    p_proc.add_argument("--expediente", default="", help="ID del expediente")
    p_proc.add_argument("--input-dir", default=None, help="Directorio de entrada (default: data/input)")
    p_proc.add_argument("--ocr", action="store_true", help="Activar OCR en docling (desactivado por defecto)")
    p_proc.set_defaults(func=cmd_process)

    # search
    p_search = sub.add_parser("search", help="Buscar términos en documentos procesados")
    p_search.add_argument("--expediente", default="", help="ID del expediente")
    p_search.add_argument("--theme", default=None, help="Filtrar por tema específico")
    p_search.add_argument("--semantic", action="store_true", help="Incluir búsqueda semántica")
    p_search.set_defaults(func=cmd_search)

    # chronology
    p_chron = sub.add_parser("chronology", help="Construir cronología de fechas detectadas")
    p_chron.add_argument("--expediente", default="", help="ID del expediente")
    p_chron.set_defaults(func=cmd_chronology)

    # compare
    p_cmp = sub.add_parser("compare", help="Comparar documentos por similitud y contradicción")
    p_cmp.add_argument("--expediente", default="", help="ID del expediente")
    p_cmp.add_argument("--doc-a", default=None, help="ID del documento A (comparar par específico)")
    p_cmp.add_argument("--doc-b", default=None, help="ID del documento B")
    p_cmp.add_argument("--no-nli", action="store_true", help="Omitir clasificación NLI")
    p_cmp.add_argument("--diff", action="store_true", help="Calcular diff literal (requiere diff-match-patch)")
    p_cmp.set_defaults(func=cmd_compare)

    # export
    p_exp = sub.add_parser("export", help="Exportar tabla de evidencia a CSV/Excel/JSON")
    p_exp.add_argument("--expediente", default="", help="ID del expediente")
    p_exp.add_argument("--format", choices=["csv", "excel", "json", "all"], default="all")
    p_exp.set_defaults(func=cmd_export)

    # pipeline
    p_pipe = sub.add_parser("pipeline", help="Ejecutar pipeline completo de extremo a extremo")
    p_pipe.add_argument("--expediente", default="EXP001", help="ID del expediente")
    p_pipe.add_argument("--input-dir", default=None)
    p_pipe.add_argument("--ocr", action="store_true")
    p_pipe.add_argument("--no-nli", action="store_true", help="Omitir NLI en comparación")
    p_pipe.set_defaults(func=cmd_pipeline)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if not hasattr(args, "func") or args.command is None:
        parser.print_help()
        return

    raise SystemExit(args.func(args))


if __name__ == "__main__":
    main()
