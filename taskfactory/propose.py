"""LLM-driven proposal stage: repo analysis -> new feature spec -> validated task.

Loop for each requested task:
  1. Analyse the repository at the base commit (public API map via `ast`).
  2. Ask the model for ONE new feature in a category not used yet, returned as
     strict JSON: metadata, instruction.md, search/replace source edits and a
     pytest file. Search/replace edits are far more reliable than asking a
     model for a unified diff; the factory produces the diff itself.
  3. Apply the edits on a clean worktree and build solution.patch with git.
  4. Run the normal validator (base/solved/mutation/novelty). If it is
     rejected, the problems are sent back to the model for a repair round.
Only specs that pass validation are kept.

Providers: anthropic | openai | gemini (HTTPS via urllib, key from env) and
`replay`, which reads recorded model responses from fixtures/recorded_proposals
so the whole loop can be exercised offline and deterministically.
"""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import tomllib
import urllib.request
from pathlib import Path

from . import repo
from .profiles import RepoProfile
from .util import log, run, write_json, write_text
from .validate import Runner, load_spec, validate

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "fixtures" / "recorded_proposals"

DEFAULT_MODELS = {
    "anthropic": os.environ.get("TF_ANTHROPIC_MODEL", "claude-opus-5-5"),
    "openai": os.environ.get("TF_OPENAI_MODEL", "gpt-4.1"),
    "gemini": os.environ.get("TF_GEMINI_MODEL", "gemini-2.5-pro"),
}

SYSTEM_PROMPT = """You are a senior maintainer of the {github} repository ({language}).
You design realistic FEATURE-DEVELOPMENT tasks used to evaluate AI coding agents.

Rules:
- The feature must be NEW behaviour that does not exist in the repository or
  upstream. No bug fixes, no refactors, no renames.
- It must be implementable in the library source ({source_dir}) only, in well
  under 200 changed lines, and testable with {test_runner} without network,
  credentials, sleeps or randomness.
- Category must NOT be one of: {used_categories}.
- instruction_md is the ONLY thing the agent will see: state every observable
  requirement precisely (names, signatures, exact error messages, edge cases),
  but do not describe the implementation.
- Existing tests must keep passing; do not change public behaviour that
  existing users rely on (e.g. existing to_info_dict() output).
- tests: one pytest file named test_feature_<slug>.py, 8-20 focused tests that
  FAIL on the current code and PASS with your implementation. Test every rule
  in the instruction, including error messages and edge cases.
- edits: search/replace blocks against the CURRENT file contents. `search`
  must match exactly once, including indentation.

Reply with ONLY a JSON object:
{{"id": "{name}-<kebab-slug>", "title": str, "category": str, "interaction": str,
  "difficulty": "easy"|"medium"|"hard", "new_symbols": [str],
  "instruction_md": str,
  "edits": [{{"path": str, "search": str, "replace": str}}],
  "test_file": {{"name": "test_feature_<slug>.py", "content": str}}}}"""


# --------------------------------------------------------------------------
# repository analysis
# --------------------------------------------------------------------------

def api_map(root: Path, profile: RepoProfile, max_chars: int = 12000) -> str:
    out = []
    for path in sorted((root / profile.source_dir).rglob("*.py")):
        if path.name.startswith("_"):
            continue
        try:
            tree = ast.parse(path.read_text())
        except SyntaxError:
            continue
        rel = path.relative_to(root)
        out.append(f"# {rel}")
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                bases = ", ".join(ast.unparse(b) for b in node.bases)
                out.append(f"class {node.name}({bases}):")
                for item in node.body:
                    if isinstance(item, ast.FunctionDef) and (
                        not item.name.startswith("_") or item.name == "__init__"
                    ):
                        out.append(f"    def {item.name}({ast.unparse(item.args)[:160]})")
            elif isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
                out.append(f"def {node.name}({ast.unparse(node.args)[:160]})")
    text = "\n".join(out)
    return text[:max_chars]


def used_categories(specs_dir: Path) -> list[str]:
    cats = []
    for st in sorted(specs_dir.glob("*/spec.toml")):
        cats.append(tomllib.loads(st.read_text())["category"])
    return cats


# --------------------------------------------------------------------------
# model providers
# --------------------------------------------------------------------------

def _post(url: str, headers: dict, body: dict, timeout: int = 600) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"content-type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def call_model(provider: str, model: str, system: str, messages: list[dict],
               replay_queue: list[Path]) -> str:
    if provider == "replay":
        if not replay_queue:
            raise RuntimeError("replay provider has no recorded responses left")
        return replay_queue.pop(0).read_text()
    if provider == "anthropic":
        data = _post("https://api.anthropic.com/v1/messages",
                     {"x-api-key": os.environ["ANTHROPIC_API_KEY"],
                      "anthropic-version": "2023-06-01"},
                     {"model": model, "max_tokens": 16000, "system": system,
                      "messages": messages})
        return "".join(b.get("text", "") for b in data["content"])
    if provider == "openai":
        data = _post("https://api.openai.com/v1/chat/completions",
                     {"authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
                     {"model": model, "response_format": {"type": "json_object"},
                      "messages": [{"role": "system", "content": system}, *messages]})
        return data["choices"][0]["message"]["content"]
    if provider == "gemini":
        key = os.environ["GEMINI_API_KEY"]
        contents = [{"role": "model" if m["role"] == "assistant" else "user",
                     "parts": [{"text": m["content"]}]} for m in messages]
        data = _post(f"https://generativelanguage.googleapis.com/v1beta/models/"
                     f"{model}:generateContent?key={key}", {},
                     {"systemInstruction": {"parts": [{"text": system}]},
                      "contents": contents,
                      "generationConfig": {"responseMimeType": "application/json"}})
        return data["candidates"][0]["content"]["parts"][0]["text"]
    raise ValueError(provider)


def parse_json(text: str) -> dict:
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if m:
        text = m.group(1)
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start:end + 1])


# --------------------------------------------------------------------------
# materialise a proposal as a spec directory
# --------------------------------------------------------------------------

class ProposalError(Exception):
    pass


def materialise(proposal: dict, profile: RepoProfile, clone: Path, commit: str,
                specs_dir: Path, work: Path) -> Path:
    for key in ("id", "title", "category", "instruction_md", "edits", "test_file"):
        if key not in proposal:
            raise ProposalError(f"missing field {key!r}")
    spec_id = re.sub(r"[^a-z0-9-]", "-", proposal["id"].lower()).strip("-")
    wt = repo.make_worktree(clone, commit, work / "propose-wt")
    for i, edit in enumerate(proposal["edits"], 1):
        rel = edit["path"]
        if not rel.startswith(profile.source_dir):
            raise ProposalError(f"edit {i}: {rel} is outside {profile.source_dir}")
        path = wt / rel
        if not path.exists():
            raise ProposalError(f"edit {i}: file {rel} does not exist")
        src = path.read_text()
        count = src.count(edit["search"])
        if count != 1:
            raise ProposalError(f"edit {i} ({rel}): search text matched {count} times")
        write_text(path, src.replace(edit["search"], edit["replace"], 1))
    patch = run(["git", "diff"], cwd=wt).stdout
    if not patch.strip():
        raise ProposalError("edits produced an empty patch")

    dest = specs_dir / spec_id
    if dest.exists():
        shutil.rmtree(dest)
    (dest / "tests").mkdir(parents=True)
    write_text(dest / "solution.patch", patch)
    write_text(dest / "instruction.md", proposal["instruction_md"].rstrip() + "\n")
    tf = proposal["test_file"]
    name = Path(tf["name"]).name
    if not re.fullmatch(r"test_feature_[a-z0-9_]+\.py", name):
        raise ProposalError(f"bad test file name {name!r}")
    write_text(dest / "tests" / name, tf["content"])

    def q(s: str) -> str:
        return json.dumps(s)

    write_text(
        dest / "spec.toml",
        f"id = {q(spec_id)}\ntitle = {q(proposal['title'])}\n"
        f"category = {q(proposal['category'])}\n"
        f"interaction = {q(proposal.get('interaction', ''))}\n"
        f"difficulty = {q(proposal.get('difficulty', 'medium'))}\n"
        f"new_symbols = {json.dumps(proposal.get('new_symbols', []))}\n"
        f"generated_by = {q(proposal.get('_generated_by', 'taskfactory propose'))}\n"
    )
    return dest


def propose(profile: RepoProfile, clone: Path, commit: str, specs_dir: Path, n: int,
            provider: str, model: str | None, cache: Path, repair_rounds: int,
            runner_kind: str = "local", python: str | None = None,
            image: str | None = None) -> list[Path]:
    import sys

    model = model or DEFAULT_MODELS.get(provider, "recorded")
    replay_queue = sorted(FIXTURES.glob("*.json")) if provider == "replay" else []
    work = cache / "propose"
    work.mkdir(parents=True, exist_ok=True)
    base_wt = repo.make_worktree(clone, commit, work / "analysis-wt")
    api = api_map(base_wt, profile)
    upstream = repo.upstream_source(profile, cache)
    runner = Runner(runner_kind, image, clone, commit, profile, python or sys.executable)
    accepted: list[Path] = []
    transcript = []

    for k in range(n):
        cats = used_categories(specs_dir)
        system = SYSTEM_PROMPT.format(
            github=profile.github, language=profile.language,
            source_dir=profile.source_dir, test_runner=profile.test_runner,
            used_categories=", ".join(cats) or "(none)", name=profile.name)
        messages = [{"role": "user", "content":
                     f"Base commit: {commit}\n\nPublic API of the repository:\n{api}\n\n"
                     "Propose the next task."}]
        for attempt in range(repair_rounds + 1):
            log(f"proposal {k + 1}/{n}, attempt {attempt + 1}: asking {provider}:{model}")
            reply = call_model(provider, model, system, messages, replay_queue)
            transcript.append({"task": k + 1, "attempt": attempt + 1, "reply": reply[:20000]})
            feedback = None
            try:
                proposal = parse_json(reply)
                proposal["_generated_by"] = f"{provider}:{model} via taskfactory propose"
                if proposal.get("category") in cats:
                    raise ProposalError(f"category {proposal['category']!r} already used")
                spec_dir = materialise(proposal, profile, clone, commit, specs_dir, work)
                res = validate(load_spec(spec_dir), profile, runner, clone, commit,
                               work / "validate", upstream)
                if res.ok:
                    log(f"accepted {spec_dir.name}: {res.stats}")
                    accepted.append(spec_dir)
                    break
                shutil.rmtree(spec_dir)
                feedback = "Validation rejected the task:\n- " + "\n- ".join(res.problems)
            except (ProposalError, ValueError, KeyError) as exc:
                feedback = f"Your reply could not be used: {exc}"
            log(feedback)
            messages += [{"role": "assistant", "content": reply},
                         {"role": "user", "content": feedback + "\nReturn a corrected JSON object."}]
    write_json(cache / "propose" / "transcript.json", transcript)
    return accepted
