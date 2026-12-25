import argparse
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.rag_evaluator import (  # noqa: E402
    DEFAULT_DATASET_PATH,
    format_report_markdown,
    load_eval_dataset,
    run_rag_evaluation,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run RAG evaluation against dummy career documents (never logs raw text)."
    )
    parser.add_argument(
        "--mode",
        choices=("offline", "local-embeddings", "live"),
        default="offline",
        help="Evaluation mode (default: offline, zero API calls).",
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=DEFAULT_DATASET_PATH,
        help="Path to JSON evaluation dataset.",
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=4,
        help="Number of chunks retrieved per question.",
    )
    parser.add_argument(
        "--min-relevance",
        type=float,
        default=0.2,
        help="Minimum cosine similarity threshold.",
    )
    parser.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        dest="output_format",
        help="Output format (default: markdown).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional path to write the rendered report.",
    )
    parser.add_argument(
        "--with-ragas",
        action="store_true",
        help="Enable optional RAGAS evaluation if installed in this environment.",
    )
    args = parser.parse_args()

    dataset = load_eval_dataset(args.dataset)
    try:
        report = run_rag_evaluation(
            dataset=dataset,
            mode=args.mode,
            top_k=args.top_k,
            min_relevance=args.min_relevance,
            with_ragas=args.with_ragas,
        )
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    rendered = (
        report.model_dump_json(indent=2)
        if args.output_format == "json"
        else format_report_markdown(report)
    )
    print(rendered)

    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")

    return 0 if report.metrics.pass_rate >= 0.8 else 2


if __name__ == "__main__":
    raise SystemExit(main())
