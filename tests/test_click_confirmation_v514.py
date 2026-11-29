"""Ordinary web confirmations are explicit booleans, not typed passphrases."""
import pytest
from pydantic import TypeAdapter,ValidationError
from app.archive_schemas import Confirmed
from app.recovery_schemas import HistoryRestore,QueueIn

@pytest.mark.parametrize('value',[False,0,1,'true','DELETE','恢复为新草稿',None,{},[]])
def test_acknowledgement_rejects_false_or_coerced_values(value):
    with pytest.raises(ValidationError):TypeAdapter(Confirmed).validate_python(value)

def test_click_acknowledgement_is_required_and_history_revision_stays_required():
    assert TypeAdapter(Confirmed).validate_python(True) is True
    assert HistoryRestore(expected_revision=3,confirmation=True).confirmation is True
    with pytest.raises(ValidationError):HistoryRestore(expected_revision=3)
    with pytest.raises(ValidationError):HistoryRestore(confirmation=True)
    with pytest.raises(ValidationError):HistoryRestore(expected_revision=0,confirmation=True)

def test_click_does_not_bypass_operation_constraints():
    with pytest.raises(ValidationError):QueueIn(kind='verify',confirmation=True)
    with pytest.raises(ValidationError):QueueIn(kind='backup',artifact_id='10000000-0000-4000-8000-000000000001',confirmation=True)
    assert QueueIn(kind='backup',confirmation=True).confirmation is True
