"""Check task graph references and lifecycle consistency without changing data."""

from collections import Counter
from datetime import date
from glob import glob
from pathlib import Path


def validate_task_graph(payload, root):
    """Return actionable warnings about a project task graph."""
    warnings = []
    project = payload.get("project") or {}
    tasks = payload.get("tasks") or []
    names = [task.get("task_name") for task in tasks]
    name_set = set(names)
    for name, count in Counter(names).items():
        if name and count > 1:
            warnings.append(f"duplicate task: {name}")
    changes = project.get("change_log") or []
    for change_id, count in Counter(item.get("change_id") for item in changes).items():
        if change_id and count > 1:
            warnings.append(f"duplicate change ID: {change_id}")
    if payload.get("changelog"):
        warnings.append("multiple change logs are present")

    categories = {item.get("name") for item in payload.get("categories", [])}
    workers = {item.get("name") for item in payload.get("workers", [])}
    sprints = {item.get("name"): item for item in project.get("sprints", [])}
    required = payload.get("required_fields") or []
    for field in required:
        if field.startswith("project.") and field.split(".", 1)[1] not in project:
            warnings.append(f"missing required field: {field}")
    for task in tasks:
        name = task.get("task_name") or "<unnamed>"
        for field in required:
            if field.startswith("tasks[].") and field.split(".", 1)[1] not in task:
                warnings.append(f"{name}: missing {field}")
        for field, known in (("category_name", categories), ("sprint_name", sprints)):
            if task.get(field) and task[field] not in known:
                warnings.append(f"{name}: unknown {field}: {task[field]}")
        for person in task.get("assigned_workers") or []:
            if person.get("name") not in workers:
                warnings.append(f"{name}: unknown worker: {person.get('name')}")
        reviewer = task.get("reviewer") or {}
        if reviewer.get("name") and reviewer["name"] not in workers:
            warnings.append(f"{name}: unknown reviewer: {reviewer['name']}")
        for dependency in task.get("dependencies") or []:
            predecessor = dependency.get("predecessor_task_name")
            if predecessor not in name_set:
                warnings.append(f"{name}: unknown dependency: {predecessor}")
        for subtask in task.get("subtasks") or []:
            assignee = subtask.get("assigned_to")
            if assignee and assignee not in workers:
                warnings.append(f"{name}: unknown subtask worker: {assignee}")
        try:
            start, end, due = (date.fromisoformat(task[key]) for key in ("start_date", "end_date", "due_date"))
            if not start <= end <= due:
                warnings.append(f"{name}: dates must satisfy start <= end <= due")
            for subtask in task.get("subtasks") or []:
                sub_due = subtask.get("due_date")
                if sub_due and not start <= date.fromisoformat(sub_due) <= due:
                    warnings.append(f"{name}: subtask date outside task: {subtask.get('name')}")
        except (KeyError, TypeError, ValueError):
            warnings.append(f"{name}: invalid task or subtask date")
        generated = set((task.get("verification") or {}).get("expected_outputs") or [])
        for path in task.get("related_paths") or []:
            if path not in generated and not glob(str(Path(root) / path), recursive=True):
                warnings.append(f"{name}: missing related path: {path}")

    done = {task.get("task_name") for task in tasks if task.get("status") in {"Done", "Cancelled"}}
    for milestone in project.get("milestones") or []:
        linked = set(milestone.get("linked_task_names") or [])
        missing = linked - name_set
        if missing:
            warnings.append(f"{milestone.get('name')}: unknown linked tasks: {', '.join(sorted(missing))}")
        if linked and not missing and linked <= done and milestone.get("status") == "In Progress":
            warnings.append(f"{milestone.get('name')}: all linked tasks are finished")
    for sprint_name, sprint in sprints.items():
        linked = [t for t in tasks if t.get("sprint_name") == sprint_name]
        if linked and all(t.get("status") in {"Done", "Cancelled"} for t in linked) and sprint.get("status") == "Active":
            warnings.append(f"{sprint_name}: all tasks are finished")
    if project.get("status") == "Completed" and any(t.get("status") not in {"Done", "Cancelled"} for t in tasks):
        warnings.append("completed project has unfinished tasks")
    if tasks and all(t.get("status") in {"Done", "Cancelled"} for t in tasks) and project.get("status") == "In Progress":
        warnings.append("project is in progress although all tasks are finished")
    return warnings
