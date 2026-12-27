"""Migrate retrieval ground truth to the latest GitHub snapshot."""

import argparse
import difflib
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
EVAL = ROOT / "evaluation"


def git(*args):
    return subprocess.check_output(
        ["git", *args],
        cwd=ROOT,
        encoding="utf-8",
        stderr=subprocess.DEVNULL,
    ).strip()


def load_sources(ref, paths):
    return {
        path: git("show", f"{ref}:{path}").splitlines()
        for path in paths
    }


def labels_match(questions, sources):
    for question in questions:
        for section in question["relevant_sections"]:
            lines = sources[section["file"]]

            start = section["start_line"]
            end = section["end_line"]

            if end > len(lines):
                return False

            snippet = "\n".join(lines[start - 1:end])

            if section["anchor"] not in snippet:
                return False

    return True


def find_baseline(questions, paths, target):

    commits = git(
        "log",
        "-n", "100",
        "--format=%H",
        target,
        "--",
        *paths,
    ).splitlines()

    for commit in commits:
        try:
            sources = load_sources(commit, paths)

            if labels_match(questions, sources):
                return commit, sources

        except subprocess.CalledProcessError:
            continue

    raise RuntimeError(
        "Could not find a historical commit matching "
        "all original labels. Provide --old-ref manually."
    )


def line_mapping(old_lines, new_lines):

    matcher = difflib.SequenceMatcher(
        None,
        old_lines,
        new_lines,
        autojunk=False,
    )

    mapping = {}

    for old_start, new_start, size in (
        matcher.get_matching_blocks()
    ):
        for offset in range(size):
            mapping[old_start + offset + 1] = (
                new_start + offset + 1
            )

    return mapping


def find_anchor_matches(lines, anchor):
    """Locate anchors even if formatting has changed."""

    source = "\n".join(lines)

    positions = [
        index
        for index, char in enumerate(source)
        if not char.isspace()
    ]

    compact_source = "".join(
        source[index] for index in positions
    )

    compact_anchor = "".join(anchor.split())

    if not compact_anchor:
        return []

    matches = []
    offset = 0

    while True:

        index = compact_source.find(
            compact_anchor, offset
        )

        if index == -1:
            break

        first = positions[index]

        last = positions[
            index + len(compact_anchor) - 1
        ] + 1

        matches.append({
            "start_line": source.count(
                "\n", 0, first
            ) + 1,

            "end_line": source.count(
                "\n", 0, last
            ) + 1,

            # Preserve the exact updated source text.
            "anchor": source[first:last],
        })

        offset = index + 1

    return matches


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--target",
        default="origin/main",
    )

    parser.add_argument(
        "--old-ref",
        default=None,
    )

    args = parser.parse_args()

    questions = json.loads(
        (EVAL / "questions.json").read_text(
            encoding="utf-8"
        )
    )

    paths = sorted({
        section["file"]
        for question in questions
        for section in question["relevant_sections"]
    })

    target = git("rev-parse", args.target)

    if args.old_ref:
        baseline = args.old_ref
        old_sources = load_sources(baseline, paths)

        if not labels_match(questions, old_sources):
            raise ValueError(
                "The supplied old commit does not "
                "match the original ground truth."
            )

    else:
        baseline, old_sources = find_baseline(
            questions, paths, target
        )

    new_sources = load_sources(target, paths)

    mappings = {
        path: line_mapping(
            old_sources[path],
            new_sources[path],
        )
        for path in paths
    }

    print("Baseline commit:", baseline)
    print("Target commit:", target)

    verified = 0
    review = []

    for question in questions:

        for section_index, section in enumerate(
            question["relevant_sections"]
        ):

            path = section["file"]
            old_start = section["start_line"]
            old_end = section["end_line"]
            anchor = section["anchor"]

            mapping = mappings[path]
            lines = new_sources[path]

            new_start = mapping.get(old_start)
            new_end = mapping.get(old_end)

            original = old_sources[path][
                old_start - 1:old_end
            ]

            # Automatically migrate unchanged code.
            if (
                new_start is not None
                and new_end is not None
                and lines[new_start - 1:new_end]
                == original
            ):

                section["start_line"] = new_start
                section["end_line"] = new_end

                verified += 1

                print(
                    f"[VERIFIED] Q{question['id']}: "
                    f"{old_start}-{old_end} -> "
                    f"{new_start}-{new_end}"
                )

                continue

            # Changed code requires review.
            matches = find_anchor_matches(
                lines, anchor
            )

            proposal = None

            if (
                new_start is not None
                and new_end is not None
            ):
                nearby = [
                    match for match in matches
                    if new_start <= match["start_line"]
                    and match["end_line"] <= new_end
                ]

                if len(nearby) == 1:
                    proposal = {
                        **section,
                        "start_line": new_start,
                        "end_line": new_end,
                        "anchor": nearby[0]["anchor"],
                    }

            if proposal is None and len(matches) == 1:

                old_matches = find_anchor_matches(
                    original, anchor
                )

                if len(old_matches) == 1:

                    left = (
                        old_matches[0]["start_line"] - 1
                    )

                    right = (
                        len(original)
                        - old_matches[0]["end_line"]
                    )

                    match = matches[0]

                    proposal = {
                        **section,
                        "start_line": max(
                            1,
                            match["start_line"] - left,
                        ),
                        "end_line": min(
                            len(lines),
                            match["end_line"] + right,
                        ),
                        "anchor": match["anchor"],
                    }

            review.append({
                "question_id": question["id"],
                "query": question["query"],
                "section_index": section_index,
                "original_section": section.copy(),
                "proposed_section": proposal,
                "anchor_matches": matches,
            })

            if proposal:
                section.update(proposal)

            print(
                f"[REVIEW] Q{question['id']}: {path}"
            )

    output = EVAL / "questions_v2.draft.json"

    output.write_text(
        json.dumps(questions, indent=2),
        encoding="utf-8",
    )

    (EVAL / "migration_review.json").write_text(
        json.dumps({
            "baseline_commit": baseline,
            "target_commit": target,
            "verified_sections": verified,
            "review_required": review,
        }, indent=2),
        encoding="utf-8",
    )

    print("\n===== MIGRATION SUMMARY =====")

    print("Questions:", len(questions))
    print("Verified sections:", verified)
    print("Sections needing review:", len(review))
    print("Draft dataset:", output)

    print(
        "Review report:",
        EVAL / "migration_review.json",
    )


if __name__ == "__main__":
    main()