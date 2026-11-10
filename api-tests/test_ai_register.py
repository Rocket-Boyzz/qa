"""test-cases/ai-register.feature의 @API 시나리오(TC-AIREG-009 네이버 조회 전부 실패)를 실행한다(ROC-100).

.feature 원본을 복사하지 않고 그대로 읽는다(ADR-024). 기업 가입 → POST /idea-analyses → GET /ai-jobs/{jobId}로 끝까지 API로 한다.
qa Test env의 backend에는 네이버 키가 없어 모든 요소가 failed로 가고, ai는 LLM mock이다(docs/test-env.md).
"""
from pytest_bdd import parsers, scenarios, then, when

from support import api, signup_company, wait_job

scenarios("../test-cases/ai-register.feature")


@when(parsers.parse('기업이 한 줄 소개 "{one_liner}"로 1차 분석을 요청하면'), target_fixture="job")
def request_idea_analysis(one_liner):
    token = signup_company()["accessToken"]
    response = api("POST", "/idea-analyses", token=token, json={"oneLiner": one_liner})
    assert response.status_code == 202, response.text
    return wait_job(token, response.json()["jobId"])


@then("1차 분석 작업 상태는 COMPLETED다")
def completed(job):
    assert job["status"] == "COMPLETED", job


@then("모든 카드의 상태는 failed다")
def all_cards_failed(job):
    cards = job["result"]["trend"]["cards"]
    assert cards and {card["status"] for card in cards} == {"failed"}, cards


@then("트렌드 해석 LLM은 호출되지 않는다")
def trend_llm_not_called(job):
    trend = job["result"]["trend"]
    assert (trend["attempts"], trend["textSource"]) == (0, "template"), trend


@then(parsers.parse('트렌드 해석 종합 문장은 "{verdict}"이다'))
def verdict_is(job, verdict):
    assert job["result"]["trend"]["interpretation"]["verdict"] == verdict


@then("모든 카드에 계산 값이 없다")
def no_card_values(job):
    # 계산 값: 주별 지수(weekly)와 변화율 등 사실(facts). 실패 카드는 둘 다 비어 있어야 한다.
    cards = job["result"]["trend"]["cards"]
    assert [card["term"] for card in cards if card["weekly"] or card["facts"]] == [], cards
