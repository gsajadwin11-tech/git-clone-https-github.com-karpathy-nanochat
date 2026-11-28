"""Local conversational brain with stable Sara identity and persistent context."""
from __future__ import annotations
from dataclasses import dataclass
from threading import RLock
from uuid import uuid4
from typing import Protocol
from .persona import SARA_CORE_PROMPT, SaraKnowledgeBank
from .owner_access import AccessContext, GUEST_CONTEXT

SARA_FRIENDLY_SYSTEM = SARA_CORE_PROMPT

class ChatRuntime(Protocol):
    def generate(self, prompt: str, system: str = "") -> str: ...

@dataclass(frozen=True)
class ChatMessage:
    role: str
    content: str

class LocalChatService:
    """Chat identity and long-term conversation context survive model changes/restarts."""
    def __init__(self, runtime: ChatRuntime, system_prompt: str = SARA_FRIENDLY_SYSTEM,
                 max_history: int = 20, knowledge: SaraKnowledgeBank | None = None,
                 session_id: str | None = None, project: str | None = None, access_policy=None):
        self.runtime = runtime
        self.system_prompt = system_prompt
        self.max_history = max(2, max_history)
        self.knowledge = knowledge
        self.session_id = session_id or "default"
        self.project = project
        self.access_policy = access_policy
        self.history: list[ChatMessage] = []
        self._lock = RLock()
        self.load_history(GUEST_CONTEXT)

    def load_history(self, access_context: AccessContext | None = None) -> None:
        """Load only the currently authorized conversation partition."""
        if not self.knowledge:
            self.history = []
            return
        context = access_context or GUEST_CONTEXT
        owner_mode = bool(self.access_policy and self.access_policy.authorize_owner(context))
        active_session = self.session_id if owner_mode else f"{self.session_id}:guest"
        with self._lock:
            self.history = [ChatMessage(role, content) for role, content in
                            self.knowledge.recent_messages(active_session, self.max_history)]

    def set_persona(self, system_prompt: str) -> None:
        if not system_prompt.strip(): raise ValueError("متن شخصیت نمی‌تواند خالی باشد")
        with self._lock: self.system_prompt = SARA_CORE_PROMPT + "\nحالت تخصصی موقت: " + system_prompt.strip()

    def reset(self) -> None:
        with self._lock: self.history.clear()

    def respond(self, user_text: str, access_context: AccessContext | None = None) -> str:
        user_text = user_text.strip()
        if not user_text: raise ValueError("پیام کاربر خالی است")
        context = access_context or GUEST_CONTEXT
        owner_mode = bool(self.access_policy and self.access_policy.authorize_owner(context))
        # Preserve the historical owner session only after explicit authentication.
        active_session = self.session_id if owner_mode else f"{self.session_id}:guest"
        with self._lock:
            if self.knowledge:
                self.history = [ChatMessage(role, content) for role, content in self.knowledge.recent_messages(active_session, self.max_history)]
            transcript = "\n".join(("کاربر: " if m.role == "user" else "سارا: ") + m.content for m in self.history[-self.max_history:])
            memories = self.knowledge.search(user_text, project=self.project) if self.knowledge and owner_mode else []
            memory_text = "\n".join(f"- [{m.category}/{m.confidence}] {m.content}" for m in memories)
            prompt = (f"دانش مکالمهٔ تأییدشده و مرتبط:\n{memory_text}\n\n" if memory_text else "")
            prompt += (f"گفتگوی قبلی:\n{transcript}\n\n" if transcript else "") + f"کاربر: {user_text}\nسارا:"
            system = self.system_prompt
            if self.knowledge: system = self.knowledge.identity_prompt() + "\n" + system
            if owner_mode:
                system += "\nحالت رابطه: صاحب اصلی احراز هویت شده است؛ لحن گرم، صمیمی و همکارانه مجاز است. حافظهٔ خصوصی صاحب اصلی فقط در همین نشست مجاز است."
            else:
                system += "\nحالت رابطه: مهمان/کاربر احراز هویت‌نشده. رسمی، محترمانه و حرفه‌ای پاسخ بده؛ از خطاب عاشقانه و صمیمیت اختصاصی استفاده نکن. به تاریخچه و حافظهٔ صاحب اصلی دسترسی نداری و نباید وجود یا محتوای آن را افشا کنی. این نشست و حافظه از صاحب اصلی جداست."
            answer = str(self.runtime.generate(prompt, system=system)).strip()
            if not answer: raise RuntimeError("مدل محلی پاسخ خالی برگرداند")
            self.history.extend((ChatMessage("user", user_text), ChatMessage("assistant", answer)))
            self.history = self.history[-self.max_history:]
            if self.knowledge:
                self.knowledge.save_message(active_session, "user", user_text)
                self.knowledge.save_message(active_session, "assistant", answer)
            return answer
