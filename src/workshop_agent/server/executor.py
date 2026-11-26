import asyncio
import json
from pathlib import Path

from a2a.helpers import (
    get_data_parts,
    new_data_part,
    new_raw_part,
    new_task_from_user_message,
    new_text_message,
)
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.tasks import TaskUpdater

from workshop_agent import pipeline
from workshop_agent.config import settings

EXPECTED = (
    'Send JSON like: {"name": "O2C Workshop", "recording": "meeting.mp3", '
    '"scope": "BD6, J45", "notes": ["minutes.docx"]}. '
    "Files must be inside the agent's data/input folder."
)

MEDIA_TYPES = {
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}


def _safe_path(value) -> Path:
    """Only allow files inside data/input (blocks reading arbitrary files)."""
    base = settings.input_dir.resolve()
    p = Path(str(value))
    p = (p if p.is_absolute() else base / p).resolve()
    if not p.is_relative_to(base):
        raise ValueError(f"File must be inside {base}")
    if not p.is_file():
        raise ValueError(f"File not found: {p.name}")
    return p


def build_args(req) -> dict:
    """Validate a request dict and turn it into run_pipeline() arguments."""
    if not isinstance(req, dict):
        raise ValueError("Request must be a JSON object")
    recording, transcript = req.get("recording"), req.get("transcript")
    if not (recording or transcript):
        raise ValueError("Provide 'recording' or 'transcript'")
    notes = req.get("notes") or []
    if isinstance(notes, str):
        notes = [notes]
    return {
        "name": str(req.get("name") or "Workshop"),
        "recording": _safe_path(recording) if recording else None,
        "transcript_file": _safe_path(transcript) if transcript else None,
        "notes_files": [_safe_path(n) for n in notes],
        "scope_text": str(req.get("scope") or ""),
    }


def parse_request(context: RequestContext):
    """Read the request from a data part, or from JSON text."""
    for data in get_data_parts(context.message.parts):
        if isinstance(data, dict):
            return data
    return json.loads(context.get_user_input().strip())


class WorkshopAgentExecutor(AgentExecutor):
    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        task = context.current_task
        if not task:
            task = new_task_from_user_message(context.message)
            await event_queue.enqueue_event(task)
        updater = TaskUpdater(event_queue, task.id, task.context_id)

        def say(text: str):
            return new_text_message(text, context_id=task.context_id, task_id=task.id)

        try:
            args = build_args(parse_request(context))
        except (ValueError, json.JSONDecodeError) as exc:
            await updater.requires_input(say(f"{exc}. {EXPECTED}"))
            return

        await updater.start_work(say("Analysing the workshop..."))
        try:
            result = await asyncio.to_thread(pipeline.run_pipeline, **args)
        except Exception as exc:  # report any failure back to the caller
            await updater.failed(say(f"Workshop analysis failed: {exc}"))
            return

        parts = [new_data_part({"workshop_id": result["workshop_id"], "status": result["status"]})]
        for out in result["outputs"]:
            path = Path(out)
            parts.append(
                new_raw_part(path.read_bytes(), media_type=MEDIA_TYPES.get(path.suffix), filename=path.name)
            )
        await updater.add_artifact(parts, name="workshop-outputs")
        await updater.complete(say("Workshop analysis complete."))

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        updater = TaskUpdater(event_queue, context.task_id, context.context_id)
        await updater.cancel()