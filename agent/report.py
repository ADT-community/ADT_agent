"""Daily report: summary of open bounties, claimed, in review, stalled, proposals across repos."""
from __future__ import annotations

import json
from pathlib import Path

from .github import GitHub, GitHubError
from .improve import PROPOSAL_LABEL


def load_projects(path: Path) -> list[dict]:
    data = json.loads(path.read_text())
    return [p for p in data.get("projects", []) if p.get("enabled", True)]


def classify_issue(issue: dict) -> str:
    """Classify an issue into status categories based on labels and state."""
    state = issue.get("state")
    labels = [l.get("name", "") for l in issue.get("labels", [])]

    if state == "closed":
        return "closed"

    # Check for proposals
    if any(l == PROPOSAL_LABEL for l in labels):
        return "proposals"

    # Check bounty labels / status
    bounty_labels = [l for l in labels if l.startswith("bounty:")]
    claimed_labels = [l for l in labels if l in ("claimed", "in-progress", "assigned")]
    review_labels = [l for l in labels if l in ("review", "in-review", "needs-review")]
    stalled_labels = [l for l in labels if l in ("stalled", "blocked")]

    if stalled_labels:
        return "stalled"
    if review_labels:
        return "in_review"
    if claimed_labels:
        return "claimed"
    if bounty_labels:
        return "open_bounties"

    # Default open issues with no specific workflow label go to open_bounties if they have bounty indication or general
    return "open_bounties"


def build_repo_report(gh: GitHub, project: dict) -> dict:
    repo_name = project["repo"]
    name = project.get("name", repo_name)
    result = {
        "name": name,
        "repo": repo_name,
        "open_bounties": [],
        "claimed": [],
        "in_review": [],
        "stalled": [],
        "proposals": [],
        "error": None,
    }

    try:
        issues = gh.issues(repo_name)
    except GitHubError as e:
        result["error"] = str(e)
        return result

    for i in issues:
        category = classify_issue(i)
        if category == "closed":
            continue

        item = {
            "title": i.get("title"),
            "url": i.get("html_url"),
            "number": i.get("number"),
            "labels": [l.get("name") for l in i.get("labels", [])],
        }
        if category in result:
            result[category].append(item)

    return result


def generate_report_md(reports: list[dict]) -> str:
    lines = ["# ADT Network Status Report", ""]
    for r in reports:
        lines.append(f"## {r['name']} (`{r['repo']}`)")
        lines.append("")
        if r.get("error"):
            lines.append(f"⚠️ Error fetching issues: {r['error']}")
            lines.append("")
            continue

        categories = [
            ("Open Bounties", r["open_bounties"]),
            ("Claimed / In Progress", r["claimed"]),
            ("In Review", r["in_review"]),
            ("Stalled / Blocked", r["stalled"]),
            ("Proposals Waiting", r["proposals"]),
        ]

        has_any = False
        for title, items in categories:
            if items:
                has_any = True
                lines.append(f"### {title}")
                for item in items:
                    link = f"[{item['title']}]({item['url']})" if item.get("url") else item["title"]
                    lines.append(f"- {link}")
                lines.append("")

        if not has_any:
            lines.append("No open tasks or proposals.")
            lines.append("")

    return "\n".join(lines).strip() + "\n"


def run_report(gh: GitHub, config_path: Path) -> str:
    projects = load_projects(config_path)
    reports = [build_repo_report(gh, p) for p in projects]
    return generate_report_md(reports)