"""Integration with the existing explicitly isolated MySQL fixture."""
import pytest
from sqlalchemy.orm import Session
from server.common.exceptions import BadRequestError
from server.schemas.coach_conversation import CoachConversationMessageCreate
from server.schemas.coach_presentation import CoachPresentation, SuggestedQuestion
from tests.test_coach_chat_mysql_integration import mysql_engine, _add_user, _service, _safe_response, _ImmediateCoach


class StructuredCoach(_ImmediateCoach):
    def query(self, *, user_id, payload):
        response = _safe_response("Synthetic VDOT")
        response.presentation = CoachPresentation(suggested_questions=[SuggestedQuestion(id="q",question="Explain 2026-12-19 training")])
        return response


def test_structured_response_reopens_and_rejects_foreign_source(mysql_engine):
    with Session(mysql_engine) as db:
        user, other = _add_user(db), _add_user(db)
        service = _service(db, StructuredCoach)
        primary = service.get_or_create_default(user_id=user)
        source = service.send_message(user_id=user,conversation_id=primary.id,
            payload=CoachConversationMessageCreate(client_turn_id="structured-source-001",message="Synthetic VDOT"))
        source_id = source.message_id
        primary_id = primary.id
    with Session(mysql_engine) as db:
        service = _service(db,StructuredCoach)
        page=service.cursor_messages(user_id=user,conversation_id=primary_id,limit=20,before=None)
        assert any(row.id==source_id and row.presentation and row.presentation.suggested_questions for row in page.items)
        payload=CoachConversationMessageCreate(client_turn_id="structured-follow-001",
            message="Explain 2026-12-19 training",follow_up={"message_id":source_id,"question_id":"q"})
        primary=service.get_or_create_default(user_id=other)
        with pytest.raises(BadRequestError):
            service.send_message(user_id=other,conversation_id=primary.id,payload=payload)
        db.rollback()
        first=service.send_message(user_id=user,conversation_id=primary_id,payload=payload)
        assert service.send_message(user_id=user,conversation_id=primary_id,payload=payload).message_id==first.message_id
        page=service.cursor_messages(user_id=user,conversation_id=primary_id,limit=20,before=None)
        assert any(row.follow_up and row.follow_up.message_id==source_id for row in page.items)
