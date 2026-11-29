"""Görev dosyasını okur ve hazırlık raporu yazar."""

import argparse
from fnmatch import fnmatchcase
import json
from pathlib import Path
from posixpath import normpath
import re


RULES_FILE = Path(__file__).resolve().parents[1] / "birlestirme" / "kurallar.json"
VAGUE_WORDS = re.compile(r"\b(hızlı|kolay|gerekirse)\w*")
TURKISH_CASE = str.maketrans("Iİ", "ıi")


def load_risky_paths(path=RULES_FILE):
    patterns = read_object(path)["settings"]["risky_paths"]
    if not isinstance(patterns, list) or not all(has_text(item) for item in patterns):
        raise ValueError("Riskli yol listesi hatalı.")
    return patterns


def read_object(path):
    with path.open(encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError("Dosyanın başında bir JSON nesnesi olmalı.")
    return value


def has_text(value):
    return isinstance(value, str) and bool(value.strip())


def items(value):
    return value if isinstance(value, list) else []


def mapping(value):
    return value if isinstance(value, dict) else {}


def has_record(value, *fields):
    return any(all(has_text(mapping(item).get(field)) for field in fields)
               for item in items(value))


def is_risky(path, patterns):
    path = normpath("/" + path.strip().lstrip("/")).lstrip("/")
    for pattern in patterns:
        root = pattern.removesuffix("/**")
        if path == root or path.startswith(root + "/") or fnmatchcase(path, pattern):
            return True
    return False


def required_fields(data):
    metric = mapping(data.get("success_metric"))
    kinds = {
        "feature": (
            ("personas", has_record(data.get("personas"), "role", "context")),
            ("user_stories", has_record(data.get("user_stories"), "as", "want", "so_that")),
            ("success_metric", all(has_text(metric.get(key))
                                   for key in ("measure", "unit", "how_measured"))
             and all(metric.get(key) is not None and not isinstance(metric[key], bool)
                     and (isinstance(metric[key], (int, float)) or has_text(metric[key]))
                     for key in ("baseline", "target"))),
        ),
        "bug": (
            ("reproduction_steps", any(map(has_text, items(data.get("reproduction_steps"))))),
            ("severity", has_text(data.get("severity"))),
        ),
        "infrastructure": (
            ("rollback", has_text(data.get("rollback"))),
        ),
        "research": (
            ("research_question", has_text(data.get("research_question"))),
            ("output_format", has_text(data.get("output_format"))),
        ),
        "epic": (
            ("sub_items", sum(has_text(mapping(item).get("title"))
                              for item in items(data.get("sub_items"))) >= 2),
        ),
    }
    kinds["maintenance"] = kinds["infrastructure"]
    kind = data.get("task_type")
    if not isinstance(kind, str):
        kind = ""
    problem = data.get("problem_statement")
    common = (
        ("project", has_text(data.get("project"))),
        ("repository", has_text(data.get("repository"))),
        ("task_title", has_text(data.get("task_title"))),
        ("task_type", kind in kinds),
        ("problem_statement", has_text(problem) or any(map(has_text, items(problem)))),
        ("expected_result", has_text(data.get("expected_result"))),
        ("out_of_scope", any(map(has_text, items(data.get("out_of_scope"))))),
    )
    return [f"{field} alanını doldurun." for field, valid in common + kinds.get(kind, ())
            if not valid]


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for child in value.values():
            yield from strings(child)
    elif isinstance(value, list):
        for child in value:
            yield from strings(child)


def audit(data, risky_paths):
    missing = required_fields(data)
    warnings = []
    criteria = [mapping(item) for item in items(data.get("acceptance_criteria"))]
    criterion_ids = {criterion["id"] for criterion in criteria if has_text(criterion.get("id"))}
    verified = False
    for index, criterion in enumerate(criteria, 1):
        if has_text(mapping(criterion.get("verify")).get("how")):
            verified = True
        else:
            warnings.append(f"acceptance_criteria[{index}] için verify.how alanı boş.")
    if not verified:
        missing.append("acceptance_criteria alanına doğrulama yöntemi olan bir ölçüt yazın.")

    moves_data = data.get("moves_data")
    if not isinstance(moves_data, bool):
        missing.append("moves_data alanında veri taşıma kararını yazın.")
    touched_paths = data.get("touched_paths", [])
    if isinstance(touched_paths, str):
        touched_paths = [touched_paths]
    if not isinstance(touched_paths, list):
        missing.append("touched_paths alanına bir yol veya yol listesi yazın.")
        touched_paths = []
    elif data.get("task_type") in ("infrastructure", "maintenance") and not any(
        map(has_text, touched_paths)
    ):
        missing.append("touched_paths alanını doldurun.")
    risky_path = any(is_risky(path, risky_paths) for path in touched_paths if has_text(path))
    if moves_data is True or risky_path:
        if not has_record(data.get("risks"), "risk", "mitigation"):
            missing.append("risks alanına en az bir risk ve önlem yazın.")

    for index, item in enumerate(items(data.get("open_questions")), 1):
        question = mapping(item)
        if any(block in criterion_ids for block in items(question.get("blocks"))
               if has_text(block)):
            label = question.get("id") or index
            missing.append(f"open_questions içindeki {label} sorusunu yanıtlayın.")

    result = data.get("expected_result")
    if has_text(result) and not re.search(r"\d", result):
        warnings.append("expected_result alanında sayıyla yazılmış bir ölçü yok.")
    vague_words = sorted({word for value in strings(data)
                          for word in VAGUE_WORDS.findall(value.translate(TURKISH_CASE).lower())})
    for word in vague_words:
        warnings.append(f"“{word}” kelimesini daha açık anlatın.")
    for index, item in enumerate(items(data.get("examples")), 1):
        if not any(link in criterion_ids for link in items(mapping(item).get("covers"))
                   if has_text(link)):
            warnings.append(f"examples[{index}] hiçbir kabul ölçütüne bağlı değil.")
    return missing, warnings


def main():
    parser = argparse.ArgumentParser(description="Görev dosyasını denetler ve rapor yazar.")
    parser.add_argument("gorev", type=Path, help="Görevi içeren JSON dosyası")
    args = parser.parse_args()
    try:
        task = read_object(args.gorev)
        missing, warnings = audit(mapping(task.get("data")), load_risky_paths())
    except (OSError, KeyError, TypeError, ValueError):
        parser.exit(2, "Görev dosyası veya depo kuralı okunamadı. Dosyaları kontrol edin.\n")

    print("Görev hazır değil." if missing else "Görev hazır.")
    for heading, messages in (("Eksikler", missing), ("Uyarılar", warnings)):
        if messages:
            print(f"\n{heading}")
            for message in messages:
                print(f"- {message}")


if __name__ == "__main__":
    main()
