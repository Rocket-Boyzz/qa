import pytest

from support import signup_consumer


@pytest.fixture
def consumer() -> dict:
    """20대 여성 소비자 한 명. 테스트마다 새로 가입시켜 이벤트가 섞이지 않는다."""
    return signup_consumer("20대", "여")
