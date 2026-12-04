import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from triage_agent.agent import TriageAgent  # noqa: E402
from triage_agent.corpus import load_incidents, load_runbooks  # noqa: E402
from triage_agent.models import Alert  # noqa: E402
from triage_agent.retrieval import RunbookRetriever, SeverityClassifier  # noqa: E402

DATA_DIR = REPO_ROOT / "data"
EXAMPLES_DIR = REPO_ROOT / "examples"


@pytest.fixture(scope="session")
def runbooks():
    return load_runbooks(DATA_DIR / "runbooks")


@pytest.fixture(scope="session")
def retriever(runbooks):
    return RunbookRetriever(runbooks)


@pytest.fixture(scope="session")
def classifier():
    return SeverityClassifier()


@pytest.fixture(scope="session")
def agent(retriever, classifier, runbooks):
    instance = TriageAgent(retriever, classifier, DATA_DIR)
    instance.register_runbooks(runbooks)
    return instance


@pytest.fixture(scope="session")
def incidents():
    return load_incidents(DATA_DIR / "incidents.json")


def load_example(name: str) -> Alert:
    return Alert.from_dict(json.loads((EXAMPLES_DIR / name).read_text(encoding="utf-8")))
