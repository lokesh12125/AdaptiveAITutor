#!/usr/bin/env python3
"""Build the skill map: which skills exist, how they depend on each other, and which skills each problem uses.

Run from the repository root:  backend/.venv/bin/python scripts/skills/build_skill_map.py

Writes two files that the seed loads, and that a teacher can review:
- content/skills.yaml          every skill, its kind, its topic, a short description and its prerequisites
- content/problem_skills.yaml  for every problem, the skills it uses, with weights that add up to 1

There are four kinds of skill:
- technique  the technique a problem practises, one per lesson pattern (for example "Running totals" in Loops)
- construct  a Python construct the problem's reference solution needs (loops, slicing, dictionaries, recursion...)
- habit      a habit that cuts across problems, seen in particular evidence rather than tagged on problems:
             writing valid Python, handling unusual inputs, and writing code that is fast enough
- topic      a fallback for a problem with no technique and no reference solution, such as a learner's own question

Constructs are found by reading each reference solution with Python's ast module, so the map needs no data.
A problem's weights give its technique half, and share the other half among its most specific constructs.
To change a problem's skills by hand, add it to content/skill_overrides.yaml (problem: [{skill, weight}]).
"""
from __future__ import annotations

import ast
import json
import re
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent.parent
CONTENT = ROOT / "content"

# Constructs, most specific first. A problem keeps at most MAX_CONSTRUCTS of them, the most specific ones.
CONSTRUCTS: dict[str, dict] = {
    "core.recursion": {"name": "Recursion", "description": "A function that calls itself on a smaller input, with a case that stops.", "prerequisites": ["core.functions-return", "core.conditionals"]},
    "core.classes": {"name": "Classes and objects", "description": "Defining a class with methods that share state.", "prerequisites": ["core.functions-return"]},
    "core.generators": {"name": "Generators", "description": "Producing values one at a time with yield.", "prerequisites": ["core.functions-return", "core.for-loops"]},
    "core.exceptions": {"name": "Handling errors", "description": "Catching an error with try and except.", "prerequisites": ["core.conditionals"]},
    "core.comprehensions": {"name": "Comprehensions", "description": "Building a list, set or dictionary in one expression.", "prerequisites": ["core.for-loops", "core.lists"]},
    "core.dictionaries": {"name": "Dictionaries", "description": "Storing and looking up values by key.", "prerequisites": ["core.lists"]},
    "core.sets": {"name": "Sets", "description": "Remembering which values have been seen.", "prerequisites": ["core.lists"]},
    "core.sorting": {"name": "Sorting", "description": "Putting values in order, including with a custom key.", "prerequisites": ["core.lists"]},
    "core.nested-loops": {"name": "Nested loops", "description": "A loop inside another loop, such as for rows and columns.", "prerequisites": ["core.for-loops"]},
    "core.while-loops": {"name": "While loops", "description": "Repeating until a condition changes, and making sure it does.", "prerequisites": ["core.conditionals"]},
    "core.loop-boundaries": {"name": "Loop boundaries", "description": "Starting and stopping a loop at exactly the right values.", "prerequisites": ["core.for-loops"]},
    "core.accumulators": {"name": "Building up a result", "description": "Starting a total, count or list before a loop and updating it inside.", "prerequisites": ["core.for-loops"]},
    "core.indexing-slicing": {"name": "Indexing and slicing", "description": "Reaching positions in a list or text, and taking parts of it.", "prerequisites": []},
    "core.strings": {"name": "Working with text", "description": "String methods, building text and formatting it.", "prerequisites": ["core.indexing-slicing"]},
    "core.lists": {"name": "Lists", "description": "Creating lists and adding, removing and changing items.", "prerequisites": ["core.indexing-slicing"]},
    "core.arithmetic": {"name": "Whole-number arithmetic", "description": "Remainders, whole division and powers.", "prerequisites": []},
    "core.conditionals": {"name": "Decisions", "description": "Choosing what to do with if, elif and else.", "prerequisites": []},
    "core.for-loops": {"name": "For loops", "description": "Going through every item or number in turn.", "prerequisites": []},
    "core.input-output": {"name": "Reading input and printing", "description": "Reading lines with input() and printing exactly the expected output.", "prerequisites": []},
    # Not found in reference solutions, so never tagged. A diagnosis can still show a gap in them.
    "core.functions-return": {"name": "Functions and return values", "description": "Writing a function that hands its result back with return.", "prerequisites": []},
    "core.variables": {"name": "Variables and names", "description": "Giving a variable a value before using it, and spelling names the same way.", "prerequisites": []},
    "core.types-conversion": {"name": "Types and conversion", "description": "Knowing whether a value is text, a number or a list, and converting between them.", "prerequisites": []},
}
NOT_TAGGED = {"core.functions-return", "core.variables", "core.types-conversion"}
HABITS: dict[str, dict] = {
    "habit.syntax": {"name": "Writing valid Python", "description": "Code that Python can read: colons, brackets, quotes and indentation."},
    "habit.edge-cases": {"name": "Unusual inputs", "description": "Handling empty input, a single item, zero, negative numbers and repeats."},
    "habit.efficiency": {"name": "Fast enough code", "description": "Finishing in time on large inputs, by choosing an approach whose work grows slowly."},
}
MAX_CONSTRUCTS = 4
TECHNIQUE_SHARE = 0.5
STRING_METHODS = {"split", "join", "lower", "upper", "strip", "lstrip", "rstrip", "replace", "startswith", "endswith", "find", "count", "isdigit", "isalpha",
                  "isalnum", "isupper", "islower", "isspace", "title", "capitalize", "format", "zfill", "center", "ljust", "rjust", "index"}
DICT_METHODS = {"get", "items", "keys", "values", "setdefault"}
LIST_METHODS = {"append", "extend", "pop", "insert", "remove"}


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def technique_id(unit_id: str, pattern: str) -> str:
    return f"tech.{unit_id}.{slug(pattern)}"


def constructs_in(code: str, mode: str) -> set[str]:
    """The constructs a reference solution uses."""
    found: set[str] = {"core.input-output"} if mode == "stdio" else set()
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return found
    functions = {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
    loops = [node for node in ast.walk(tree) if isinstance(node, (ast.For, ast.While))]
    for node in ast.walk(tree):
        if isinstance(node, (ast.If, ast.IfExp)):
            found.add("core.conditionals")
        elif isinstance(node, ast.For):
            found.add("core.for-loops")
            iterator = node.iter
            if isinstance(iterator, ast.Call) and getattr(iterator.func, "id", None) == "range" and any(isinstance(a, (ast.BinOp, ast.Call)) for a in iterator.args):
                found.add("core.loop-boundaries")
        elif isinstance(node, ast.While):
            found.add("core.while-loops")
            if isinstance(node.test, ast.Compare):
                found.add("core.loop-boundaries")
        elif isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            found.add("core.comprehensions")
        elif isinstance(node, ast.ClassDef):
            found.add("core.classes")
        elif isinstance(node, ast.Try):
            found.add("core.exceptions")
        elif isinstance(node, (ast.Yield, ast.YieldFrom)):
            found.add("core.generators")
        elif isinstance(node, ast.Dict):
            found.add("core.dictionaries")
        elif isinstance(node, ast.Set):
            found.add("core.sets")
        elif isinstance(node, ast.List):
            found.add("core.lists")
        elif isinstance(node, ast.Slice):
            found.add("core.indexing-slicing")
        elif isinstance(node, ast.Subscript) and not (isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str)):
            found.add("core.indexing-slicing")
        elif isinstance(node, ast.JoinedStr):
            found.add("core.strings")
        elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Mod, ast.FloorDiv, ast.Pow)) and not (isinstance(node.op, ast.Mod) and isinstance(node.left, (ast.Constant, ast.JoinedStr)) and isinstance(getattr(node.left, "value", None), str)):
            found.add("core.arithmetic")
        elif isinstance(node, ast.Call):
            name = getattr(node.func, "id", None)
            attribute = node.func.attr if isinstance(node.func, ast.Attribute) else None
            if name in functions and any(name == getattr(f, "name", None) for f in ast.walk(tree) if isinstance(f, ast.FunctionDef) and node in list(ast.walk(f))):
                found.add("core.recursion")
            if name in ("sorted",) or attribute == "sort":
                found.add("core.sorting")
            if name in ("dict", "Counter", "defaultdict", "OrderedDict") or attribute in DICT_METHODS:
                found.add("core.dictionaries")
            if name in ("set", "frozenset") or attribute == "add":
                found.add("core.sets")
            if name == "list" or attribute in LIST_METHODS:
                found.add("core.lists")
            if attribute in STRING_METHODS or name in ("str", "ord", "chr"):
                found.add("core.strings")
    for loop in loops:
        inner = [n for n in ast.walk(loop) if n is not loop]
        if any(isinstance(n, (ast.For, ast.While)) for n in inner):
            found.add("core.nested-loops")
        if any(isinstance(n, ast.AugAssign) for n in inner) or any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("append", "add", "extend") for n in inner):
            found.add("core.accumulators")
    return found


def most_specific(found: set[str]) -> list[str]:
    order = list(CONSTRUCTS)
    return sorted((c for c in found if c not in NOT_TAGGED), key=order.index)[:MAX_CONSTRUCTS]


def weights_for(technique: str | None, constructs: list[str], fallback: str) -> list[dict]:
    if technique and constructs:
        share = round((1 - TECHNIQUE_SHARE) / len(constructs), 4)
        rows = [{"skill": technique, "weight": TECHNIQUE_SHARE}] + [{"skill": c, "weight": share} for c in constructs]
    elif technique:
        rows = [{"skill": technique, "weight": 1.0}]
    elif constructs:
        share = round(1 / len(constructs), 4)
        rows = [{"skill": c, "weight": share} for c in constructs]
    else:
        rows = [{"skill": fallback, "weight": 1.0}]
    drift = round(1.0 - sum(r["weight"] for r in rows), 4)
    rows[0]["weight"] = round(rows[0]["weight"] + drift, 4)
    return rows


def load() -> tuple[list[dict], list[dict], dict[str, str], dict[str, str], dict[str, list[dict]]]:
    units = json.loads((CONTENT / "units.json").read_text())
    units = units if isinstance(units, list) else units["units"]
    problems = json.loads((CONTENT / "problems/legacy.json").read_text()) + yaml.safe_load((CONTENT / "problems/authored.yaml").read_text())
    problems += yaml.safe_load((CONTENT / "problems/bank.yaml").read_text())
    patterns = yaml.safe_load((CONTENT / "problems/patterns.yaml").read_text())
    solutions: dict[str, str] = {}
    for path in sorted((CONTENT / "solutions").glob("*.yaml")):
        solutions.update(yaml.safe_load(path.read_text()))
    guides: dict[str, dict] = {}
    for path in sorted((CONTENT / "guides").glob("*.yaml")):
        guides.update(yaml.safe_load(path.read_text()))
    for unit in units:
        unit["patterns"] = [p for p in (guides.get(unit["id"]) or {}).get("patterns", []) if p.get("name")]
    overrides_path = CONTENT / "skill_overrides.yaml"
    overrides = yaml.safe_load(overrides_path.read_text()) if overrides_path.exists() else {}
    return units, problems, patterns, solutions, overrides or {}


def main() -> int:
    units, problems, patterns, solutions, overrides = load()
    skills: list[dict] = []
    order = 0
    for unit in sorted(units, key=lambda u: u["order"]):
        order += 1
        skills.append({"id": f"topic.{unit['id']}", "name": unit["title"], "kind": "topic", "unit": unit["id"], "order": order,
                       "description": f"General {unit['title'].lower()} work, for a problem with no technique of its own.", "prerequisites": []})
        for pattern in unit["patterns"]:
            order += 1
            skills.append({"id": technique_id(unit["id"], pattern["name"]), "name": pattern["name"], "kind": "technique", "unit": unit["id"], "order": order,
                           "description": (pattern.get("when") or pattern.get("how") or "").strip().split("\n")[0][:240], "prerequisites": []})
    for skill_id, data in CONSTRUCTS.items():
        order += 1
        skills.append({"id": skill_id, "name": data["name"], "kind": "construct", "unit": None, "order": order, "description": data["description"], "prerequisites": list(data["prerequisites"])})
    for skill_id, data in HABITS.items():
        order += 1
        skills.append({"id": skill_id, "name": data["name"], "kind": "habit", "unit": None, "order": order, "description": data["description"], "prerequisites": []})
    known = {s["id"] for s in skills}

    mapping: dict[str, list[dict]] = {}
    by_technique: dict[str, list[set[str]]] = {}
    problems_without_solution = []
    for problem in problems:
        slug_id = problem["slug"]
        pattern = problem.get("pattern") or patterns.get(slug_id)
        technique = technique_id(problem["unit"], pattern) if pattern else None
        if technique and technique not in known:
            technique = None
        code = solutions.get(slug_id)
        if code is None:
            problems_without_solution.append(slug_id)
        found = constructs_in(code or "", problem.get("mode", "function"))
        if problem["unit"] == "functions":
            found.add("core.functions-return")
        chosen = most_specific(found)
        if problem["unit"] == "functions":
            chosen = (chosen + ["core.functions-return"])[: MAX_CONSTRUCTS]
        mapping[slug_id] = overrides.get(slug_id) or weights_for(technique, chosen, f"topic.{problem['unit']}")
        if technique:
            by_technique.setdefault(technique, []).append(set(chosen))
    # A technique depends on the constructs most of its problems need.
    for skill in skills:
        if skill["kind"] != "technique":
            continue
        uses = by_technique.get(skill["id"], [])
        counts = Counter(c for found in uses for c in found)
        common = [c for c, n in counts.items() if uses and n / len(uses) >= 0.5 and c != "core.functions-return"]
        skill["prerequisites"] = most_specific(set(common))[:3]

    unknown = sorted({row["skill"] for rows in mapping.values() for row in rows} - known)
    if unknown:
        print("Unknown skills in the mapping:", unknown)
        return 1
    header = "# Generated by scripts/skills/build_skill_map.py. Change the rules there, or add a problem to content/skill_overrides.yaml.\n"
    (CONTENT / "skills.yaml").write_text(header + yaml.safe_dump(skills, sort_keys=False, allow_unicode=True, width=160))
    (CONTENT / "problem_skills.yaml").write_text(header + yaml.safe_dump(mapping, sort_keys=True, allow_unicode=True, width=160))
    kinds = Counter(s["kind"] for s in skills)
    tagged = Counter(row["skill"] for rows in mapping.values() for row in rows if row["skill"].startswith("core."))
    print(f"{len(skills)} skills: {dict(kinds)}. {len(mapping)} problems mapped; {len(problems_without_solution)} without a reference solution.")
    print("Constructs tagged:", dict(tagged.most_common()))
    print("Skills per problem:", dict(sorted(Counter(len(rows) for rows in mapping.values()).items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
