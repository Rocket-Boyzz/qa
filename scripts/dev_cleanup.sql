-- QA 테스트가 만든 데이터를 지운다. Test dev 마지막 단계가 scripts/dev_cleanup.sh로 dev backend 서버에서 실행한다(docs/test-env.md "테스트 데이터 지우기").
-- 임시 환경에서도 그대로 돌릴 수 있다: docker compose -f docker-compose.test.yml exec -T db psql -U naeil -d naeil -v ON_ERROR_STOP=1 < scripts/dev_cleanup.sql
--
-- 지우는 대상(테스트가 만드는 값으로만 고른다. 사람이 만든 데이터는 건드리지 않는다)
--   QA 기업:   이름이 "[QA] "로 시작하고 아이디가 qa_로 시작(api-tests/support.py signup_company, e2e/support.ts signupCompany)
--   QA 소비자: 닉네임이 qa-로 시작하고 소셜 고유 ID가 qa-로 시작(가입용 토큰 서명, sign_signup_token·signSignupToken)
--   예: 담당자가 만든 "QA 수동테스트 기업"(tester_…)·"QA테스터1"(manual-qa-…)은 남는다
-- 함께 지우는 것
--   QA 기업의 등록 건·수정본·검사·심사·상품·이미지·이미지 생성 기록·AI 인사이트·월드컵과 그 상품에 쌓인 이벤트·주문 품목·월드컵 후보·결과
--   QA 소비자의 이벤트·가상 주문(품목·가격 평가)·월드컵 결과·소셜 연결·계정. 실제 상품에 남긴 조회·주문도 지워 실제 기업 대시보드에 섞이지 않게 한다
--   QA 기업·소비자의 멱등 기록
-- 출력: "S3KEY<TAB>저장 키" 줄(지운 업로드·생성 이미지, 스크립트가 S3에서 지운다)과 "COUNT<TAB>표<TAB>행 수" 줄
\set ON_ERROR_STOP on
\pset tuples_only on
\pset format unaligned
\pset fieldsep '\t'

begin;

create temp table qa_company on commit drop as
  select id from company where name like '[QA] %' and "loginId" like 'qa\_%';
create temp table qa_consumer on commit drop as
  select c.id from consumer c
  where c.nickname like 'qa-%'
    and exists (select 1 from "consumerIdentity" i where i."consumerId" = c.id and i."providerUid" like 'qa-%');
create temp table qa_product on commit drop as
  select id from product where "companyId" in (select id from qa_company);
create temp table qa_world_cup on commit drop as
  select id from "worldCup" where "companyId" in (select id from qa_company);
create temp table qa_order on commit drop as
  select id from "virtualOrder" where "consumerId" in (select id from qa_consumer);
create temp table qa_image on commit drop as
  select id, "storageKey" from "productImage" where "companyId" in (select id from qa_company);
create temp table cleanup_count (tbl text, n bigint) on commit drop;

select 'S3KEY', "storageKey" from qa_image order by "storageKey";

with d as (
  delete from "worldCupResult"
  where "consumerId" in (select id from qa_consumer)
     or "worldCupId" in (select id from qa_world_cup)
     or "winnerProductId" in (select id from qa_product)
  returning 1)
insert into cleanup_count select 'worldCupResult', count(*) from d;

with d as (
  delete from "worldCupCandidate"
  where "worldCupId" in (select id from qa_world_cup) or "productId" in (select id from qa_product)
  returning 1)
insert into cleanup_count select 'worldCupCandidate', count(*) from d;

with d as (delete from "worldCup" where id in (select id from qa_world_cup) returning 1)
insert into cleanup_count select 'worldCup', count(*) from d;

with d as (
  delete from "behaviorEvent"
  where "consumerId" in (select id from qa_consumer)
     or "productId" in (select id from qa_product)
     or "virtualOrderId" in (select id from qa_order)
  returning 1)
insert into cleanup_count select 'behaviorEvent', count(*) from d;

-- 실제 소비자 주문에 QA 상품이 들어 있으면 그 품목만 지운다(가격 평가는 품목을 따라 지워진다).
with d as (delete from "virtualOrderItem" where "productId" in (select id from qa_product) returning 1)
insert into cleanup_count select 'virtualOrderItem', count(*) from d;

with d as (delete from "virtualOrder" where id in (select id from qa_order) returning 1)
insert into cleanup_count select 'virtualOrder', count(*) from d;

with d as (
  delete from "aiInsight"
  where "companyId" in (select id from qa_company) or "productId" in (select id from qa_product)
  returning 1)
insert into cleanup_count select 'aiInsight', count(*) from d;

with d as (
  delete from "productImageGeneration" where "companyId" in (select id from qa_company) returning 1)
insert into cleanup_count select 'productImageGeneration', count(*) from d;

-- 등록 건(productId)과 상품(publishedProductRevisionId → 등록 건의 수정본)이 서로를 가리키고, 승인 건은 productId를 비울 수 없다.
-- 외래 키는 문장이 끝날 때 확인하므로 등록 건(수정본·검사·심사는 따라 지워짐)·상품·이미지를 한 문장에서 함께 지운다.
with draft as (
  delete from "productDraft" where "companyId" in (select id from qa_company) returning 1),
prod as (
  delete from product where id in (select id from qa_product) returning 1),
img as (
  delete from "productImage" where id in (select id from qa_image) returning 1)
insert into cleanup_count
  select 'productDraft', count(*) from draft
  union all select 'product', count(*) from prod
  union all select 'productImage', count(*) from img;

with d as (
  delete from "idempotencyRecord"
  where "accountId" in (select id from qa_company union all select id from qa_consumer)
  returning 1)
insert into cleanup_count select 'idempotencyRecord', count(*) from d;

with d as (delete from company where id in (select id from qa_company) returning 1)
insert into cleanup_count select 'company', count(*) from d;

-- 소셜 연결(consumerIdentity)은 소비자를 따라 지워진다.
with d as (delete from consumer where id in (select id from qa_consumer) returning 1)
insert into cleanup_count select 'consumer', count(*) from d;

select 'COUNT', tbl, n from cleanup_count where n > 0 order by tbl;

commit;
