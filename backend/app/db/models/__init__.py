"""Import every model so `Base.metadata` is complete for Alembic."""

from app.db.models.ai import AICredential, AIUsageEvent
from app.db.models.job import Job, JobArtifact, UserProfile
from app.db.models.network import Connection, ConnectionNote, ConnectionTag, Import, Tag
from app.db.models.outreach import OutreachDraft
from app.db.models.user import AuthSession, OAuthCredential, User

__all__ = [
    "AICredential",
    "AIUsageEvent",
    "AuthSession",
    "Connection",
    "ConnectionNote",
    "ConnectionTag",
    "Import",
    "Job",
    "JobArtifact",
    "OAuthCredential",
    "OutreachDraft",
    "Tag",
    "User",
    "UserProfile",
]
