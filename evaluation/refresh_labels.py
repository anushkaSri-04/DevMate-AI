"""Locate current source anchors for evaluation labels."""

import json
import subprocess
from pathlib import Path

from evaluation.migrate_ground_truth import find_anchor_matches


ROOT = Path(__file__).resolve().parent.parent
EVAL = ROOT / "evaluation"


def main():

    questions = json.loads(
        (EVAL / "questions.json").read_text(
            encoding="utf-8"
        )
    )

    sources = {}
    review = []

    for question in questions:

        for index, section in enumerate(
            question["relevant_sections"]
        ):

            path = section["file"]

            if path not in sources:

                source = subprocess.check_output(
                    ["git", "show", f"origin/main:{path}"],
                    cwd=ROOT,
                    encoding="utf-8",
                )

                sources[path] = source.splitlines()

            lines = sources[path]

            matches = find_anchor_matches(
                lines,
                section["anchor"],
            )

            candidates = []

            for match in matches:

                start = max(
                    1,
                    match["start_line"] - 5,
                )

                end = min(
                    len(lines),
                    match["end_line"] + 10,
                )

                candidates.append({
                    "anchor_start": match["start_line"],
                    "anchor_end": match["end_line"],
                    "anchor": match["anchor"],
                    "source_preview": "\n".join(
                        f"{n}: {lines[n - 1]}"
                        for n in range(start, end + 1)
                    ),
                })

            review.append({
                "question_id": question["id"],
                "query": question["query"],
                "section_index": index,
                "file": path,
                "original_start": section["start_line"],
                "original_end": section["end_line"],
                "original_anchor": section["anchor"],
                "match_count": len(matches),
                "candidates": candidates,
            })

            print(
                f"Q{question['id']} | "
                f"{section['anchor']} | "
                f"Matches: {len(matches)}"
            )

    output = EVAL / "anchor_review.json"

    output.write_text(
        json.dumps(review, indent=2),
        encoding="utf-8",
    )

    unique = sum(
        item["match_count"] == 1
        for item in review
    )

    ambiguous = sum(
        item["match_count"] > 1
        for item in review
    )

    missing = sum(
        item["match_count"] == 0
        for item in review
    )

    print("\n===== ANCHOR REVIEW =====")
    print("Questions:", len(questions))
    print("Unique anchors:", unique)
    print("Ambiguous anchors:", ambiguous)
    print("Missing anchors:", missing)
    print("Report:", output)


if __name__ == "__main__":
    main()