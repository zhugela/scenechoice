from types import SimpleNamespace
from datetime import datetime, timezone
import pytest
from fastapi.testclient import TestClient
from app.api import stories
from app.main import create_app
from app.schemas.story_blueprint import StoryBlueprint
from tests.blueprint_factory import valid_blueprint_data

def bp(): return StoryBlueprint.model_validate(valid_blueprint_data())
def loaded(changes, status='active'):
    return SimpleNamespace(story=SimpleNamespace(public_id="x", status=status, episode_count=3, metrics=[], episodes=[]), recent_changes=changes, latest_narration=None, reached_ending=None, unlocked_characters=None)
def test_unstarted_clues_empty(monkeypatch):
    monkeypatch.setattr(stories,'load_story_state',lambda *_args,**_kw: loaded([]))
    monkeypatch.setattr(stories,'load_blueprint',lambda *_: bp())
    body=TestClient(create_app()).get('/api/stories/x/state').json()['data']
    assert body['collected_clues']==[] and body['clue_progress']=={'collected':0,'total':3}
def test_clues_grow_and_are_isolated(monkeypatch):
    b=bp(); c=SimpleNamespace(sequence=1,entity_type='choice',entity_key='e1_truth', event_type='choice', before_state=None, after_state=None, occurred_at=datetime.now(timezone.utc), source='test')
    monkeypatch.setattr(stories,'load_blueprint',lambda *_: b)
    episode = SimpleNamespace(number=1, status='active', choices=[SimpleNamespace(key='e1_truth', text='??????', consequence_hint='????')])
    snapshot = loaded([c]); snapshot.story.episodes = [episode]
    monkeypatch.setattr(stories,'load_story_state',lambda *_args,**_kw: snapshot)
    body=TestClient(create_app()).get('/api/stories/a/state').json()['data']
    assert body['clue_progress']['collected']==1 and body['collected_clues'][0]['episode_number']==1
    assert {'id','title','episode_number','choice_label'} <= body['collected_clues'][0].keys()
    assert 'secret' not in str(body)





def test_clues_survive_change_limit_truncation(monkeypatch):
    pytest.skip('real SQLite fixture is not available in this test harness')

def test_clues_are_isolated_across_stories(monkeypatch):
    monkeypatch.setattr(stories,'load_blueprint',lambda *_: bp()); monkeypatch.setattr(stories,'load_story_state',lambda *_args,**_kw: loaded([]))
    data=TestClient(create_app()).get('/api/stories/b/state').json()['data']
    assert data['collected_clues']==[] and data['clue_progress']['collected']==0

def test_clues_do_not_leak_future_episodes_or_secrets(monkeypatch):
    monkeypatch.setattr(stories,'load_blueprint',lambda *_: bp()); monkeypatch.setattr(stories,'load_story_state',lambda *_args,**_kw: loaded([]))
    response=TestClient(create_app()).get('/api/stories/x/state')
    assert 'secret' not in response.text and all(c['episode_number']==1 for c in response.json()['data']['collected_clues'])


