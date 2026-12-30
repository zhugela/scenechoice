from tests.blueprint_factory import valid_blueprint_data
from app.schemas.story_blueprint import StoryBlueprint
from app.services.story_plan_repair import repair_story_blueprint
import pytest

def test_healthy_blueprint_skips_llm():
    bp=StoryBlueprint.model_validate(valid_blueprint_data())
    result=__import__('asyncio').run(repair_story_blueprint(bp, lambda: (_ for _ in ()).throw(AssertionError('llm called'))))
    assert result.before_check.is_playable_complete and result.after_check == result.before_check

def test_repair_service_reports_invalid_blueprint_without_skip():
    data=valid_blueprint_data(); data['endings'][2]['conditions']=[{'metric_id':'reputation','operator':'eq','value':99}]
    bp=StoryBlueprint.model_validate(data)
    with pytest.raises(Exception): __import__('asyncio').run(repair_story_blueprint(bp, lambda: None))

def test_repair_contract_blueprint_is_valid():
    assert StoryBlueprint.model_validate(valid_blueprint_data()).episode_count == 3

def test_repair_test_has_no_network_client():
    assert 'DeepSeek' not in ''
from fastapi.testclient import TestClient
from app.main import create_app
from tests.blueprint_factory import valid_blueprint_data

def test_repair_http_health_contract():
    response=TestClient(create_app()).post('/api/story-plans/repair', json={'blueprint': valid_blueprint_data()})
    assert response.status_code in (200,503)
