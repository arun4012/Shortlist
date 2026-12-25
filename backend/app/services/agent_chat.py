import json
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.agent import AiConversation, AiMessage
from app.models.job_application import utc_now
from app.services.agent_tools import CareerAgentTools
from app.services.llm_provider import LLMConfigurationError, LLMProvider, LLMProviderError
from app.services.prompts import UNTRUSTED_INPUT_RULE, wrap_untrusted_text


class AgentReplyLLMOutput(BaseModel):
    reply: str = Field(..., min_length=1, max_length=4000)


class ConversationNotFoundError(ValueError):
    """Raised when the specified conversation ID does not exist."""


class CareerAgentChatService:
    """Single-agent conversational orchestrator with scoped read-only tools."""

    def __init__(
        self,
        *,
        db: Session,
        tools: CareerAgentTools,
        llm_provider: Optional[LLMProvider] = None,
    ) -> None:
        self._db = db
        self._tools = tools
        self._llm = llm_provider

    def list_conversations(self) -> List[AiConversation]:
        return list(
            self._db.execute(
                select(AiConversation).order_by(
                    AiConversation.updated_at.desc(),
                    AiConversation.id.desc(),
                )
            )
            .scalars()
            .all()
        )

    def get_conversation(self, conversation_id: int) -> Optional[AiConversation]:
        stmt = (
            select(AiConversation)
            .where(AiConversation.id == conversation_id)
            .options(selectinload(AiConversation.messages))
        )
        return self._db.execute(stmt).scalar_one_or_none()

    def send_message(
        self,
        *,
        message: str,
        conversation_id: Optional[int] = None,
    ) -> Tuple[AiConversation, AiMessage, AiMessage, List[str]]:
        if conversation_id is not None:
            conversation = self.get_conversation(conversation_id)
            if conversation is None:
                raise ConversationNotFoundError("Conversation not found.")
        else:
            title = message[:60].strip() or "Career Agent Chat"
            conversation = AiConversation(title=title)
            self._db.add(conversation)
            self._db.flush()

        prior_history = [
            f"{m.role}: {m.message[:300]}"
            for m in (conversation.messages[-6:] if conversation_id is not None else [])
        ]

        user_msg = AiMessage(conversation_id=conversation.id, role="user", message=message)
        self._db.add(user_msg)
        self._db.flush()

        tool_context, tools_used = self._gather_read_only_context(message)
        assistant_text = self._compose_reply(
            message=message,
            prior_history=prior_history,
            tool_context=tool_context,
            tools_used=tools_used,
        )

        assistant_msg = AiMessage(
            conversation_id=conversation.id,
            role="assistant",
            message=assistant_text,
        )
        conversation.updated_at = utc_now()
        self._db.add(assistant_msg)
        self._db.commit()
        self._db.refresh(user_msg)
        self._db.refresh(assistant_msg)
        return conversation, user_msg, assistant_msg, tools_used

    def _gather_read_only_context(self, message: str) -> Tuple[Dict[str, Any], List[str]]:
        lowered = message.lower()
        context: Dict[str, Any] = {}
        tools_used: List[str] = []

        if "follow-up" in lowered or "follow up" in lowered or "followup" in lowered:
            context["follow_ups"] = self._tools.get_follow_ups()
            tools_used.append("get_follow_ups")

        if any(word in lowered for word in ("active", "application", "applied", "job", "interview")):
            context["active_jobs"] = self._tools.list_active_jobs(limit=15)
            tools_used.append("list_active_jobs")

        if any(word in lowered for word in ("skill", "gap", "match", "resume", "analyse", "analyze", "compare")):
            context["analysis_results"] = self._tools.get_analysis_results(limit=5)
            latest_resume = self._tools.get_latest_resume()
            context["latest_resume"] = (
                {
                    "id": latest_resume["id"],
                    "file_name": latest_resume["file_name"],
                    "version": latest_resume["version"],
                }
                if latest_resume
                else None
            )
            tools_used.extend(["get_analysis_results", "get_latest_resume"])

        if any(word in lowered for word in ("note", "document", "plan", "prep", "prepare", "question", "learn")):
            hits = self._tools.search_career_knowledge(query=message, top_k=3, min_relevance=0.25)
            if hits:
                context["career_notes"] = [
                    {"file_name": h["file_name"], "excerpt": h["text"][:240]} for h in hits
                ]
                tools_used.append("search_career_knowledge")

        if not tools_used:
            # Default lightweight overview for open-ended questions.
            context["active_jobs"] = self._tools.list_active_jobs(limit=10)
            tools_used.append("list_active_jobs")

        return context, tools_used

    def _compose_reply(
        self,
        *,
        message: str,
        prior_history: List[str],
        tool_context: Dict[str, Any],
        tools_used: List[str],
    ) -> str:
        if self._llm is not None:
            history_block = "\n".join(prior_history) or "No prior messages."
            system_prompt = (
                "You are a concise, grounded Career AI Agent.\n"
                f"{UNTRUSTED_INPUT_RULE}\n"
                "Answer using strictly the retrieved career records and prior conversation context. "
                "Do not claim to have modified records or sent external messages. "
                "If the user wants a full 7-day preparation plan with proposed learning tasks, "
                "suggest starting the 'Job Opportunity Preparation' workflow so they can review and approve tasks."
            )
            user_prompt = (
                f"User message:\n{wrap_untrusted_text('user_message', message)}\n\n"
                f"Recent conversation:\n{wrap_untrusted_text('conversation', history_block)}\n\n"
                f"Retrieved read-only records (tools: {', '.join(tools_used)}):\n"
                f"{wrap_untrusted_text('tool_data', json.dumps(tool_context, default=str))}"
            )
            try:
                output = self._llm.generate_structured(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    schema=AgentReplyLLMOutput,
                )
                return output.reply
            except (LLMConfigurationError, LLMProviderError):
                pass

        return _format_deterministic_reply(tool_context)


def _format_deterministic_reply(tool_context: Dict[str, Any]) -> str:
    sections: List[str] = []

    if "follow_ups" in tool_context:
        follow_ups = tool_context["follow_ups"]
        if not follow_ups:
            sections.append("You have no pending follow-ups.")
        else:
            lines = [
                f"- {item['job_title']} at {item['company']} (due {item['follow_up_date']}"
                + (", overdue)" if item["is_overdue"] else ")")
                for item in follow_ups
            ]
            sections.append("Pending follow-ups:\n" + "\n".join(lines))

    if "active_jobs" in tool_context:
        jobs = tool_context["active_jobs"]
        if not jobs:
            sections.append("You have no active job applications saved yet.")
        else:
            lines = [
                f"- {job['job_title']} at {job['company']} [{job['status']}]"
                for job in jobs
            ]
            sections.append("Active job applications:\n" + "\n".join(lines))

    if "analysis_results" in tool_context:
        results = tool_context["analysis_results"]
        if not results:
            sections.append("No saved resume analysis reports yet.")
        else:
            gaps: List[str] = []
            for res in results:
                for skill in res.get("missing_skills", []):
                    if skill not in gaps:
                        gaps.append(skill)
            if gaps:
                sections.append("Top skill gaps from saved analyses: " + ", ".join(gaps[:5]))
            else:
                sections.append(f"Found {len(results)} saved analysis report(s).")

    if "career_notes" in tool_context and tool_context["career_notes"]:
        note_lines = [
            f"- {item['file_name']}: {item['excerpt']}"
            for item in tool_context["career_notes"]
        ]
        sections.append("Relevant notes from your documents:\n" + "\n".join(note_lines))

    sections.append(
        "Tip: To generate a full interview plan and proposed learning tasks for approval, "
        "start the Job Opportunity Preparation workflow."
    )
    return "\n\n".join(sections)
