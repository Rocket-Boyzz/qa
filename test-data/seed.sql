-- QA 테스트 데이터(ROC-72). backend가 Flyway로 스키마를 만든 뒤에 넣는다(scripts/test-env.sh up이 넣는다). 여러 번 실행해도 같다.
-- 실제 개인정보·실제 브랜드는 쓰지 않는다. 소비자·기업 계정은 여기서 넣지 않는다(docs/test-env.md: 소비자는 가입용 토큰, 기업은 가입 API).
-- psql 변수: operator_hash = 운영자 비밀번호 해시(scripts/spring_scrypt.py가 만든다). 비밀번호는 커밋하지 않는다.
begin;

-- 카테고리: 대분류 > 카테고리 > 세부 카테고리(depth 1~3). identity 열이라 id를 직접 넣는다(OVERRIDING SYSTEM VALUE).
-- 진짜 카테고리 적재(FR-022)와 겹치지 않게 큰 번호를 쓴다.
-- "naverCategoryCode"는 NOT NULL·UNIQUE(backend V11)라 실제 네이버 코드(숫자)와 겹치지 않는 가짜 코드를 넣는다.
insert into category (id, "parentCategoryId", depth, name, "naverCategoryCode") overriding system value values
  (9001, null, 1, 'QA 식품', 'QA-9001'),
  (9002, 9001, 2, 'QA 카테고리', 'QA-9002'),
  (9003, 9002, 3, 'QA 세부 카테고리', 'QA-9003')
on conflict (id) do nothing;

-- 기존 상품의 대표 이미지(internal). 파일은 없고 행만 있다. 이미지 업로드를 확인하는 테스트는 API로 직접 올린다.
insert into "productImage" (id, "imageType", "storageKey", "mimeType", "byteSize") values
  ('a1a1a1a1-a1a1-4a1a-8a1a-a1a1a1a1a1a1', 'internal', 'product-images/qa-sample-a.jpg', 'image/jpeg', 1024),
  ('b2b2b2b2-b2b2-4b2b-8b2b-b2b2b2b2b2b2', 'internal', 'product-images/qa-sample-b.jpg', 'image/jpeg', 1024)
on conflict (id) do nothing;

-- 진열 중인 기존 상품(productType = existing, 기업과 연결하지 않음). 테스트가 상품 A의 제시 가격 3,000원을 기준으로 쓴다(TC-EVT).
insert into product (id, "productType", "categoryId", name, price, "unitLabel", description, "mainProductImageId", status) values
  ('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', 'existing', 9003, 'QA 샘플 상품 A', 3000, '1개', 'QA 테스트용 기존 상품 A', 'a1a1a1a1-a1a1-4a1a-8a1a-a1a1a1a1a1a1', 'listed'),
  ('bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb', 'existing', 9003, 'QA 샘플 상품 B', 4500, '1개', 'QA 테스트용 기존 상품 B', 'b2b2b2b2-b2b2-4b2b-8b2b-b2b2b2b2b2b2', 'listed')
on conflict (id) do nothing;

-- 운영자 계정(가입 API가 없어 SQL로 넣는다). 로그인 아이디 qa_operator, 비밀번호는 OPERATOR_PASSWORD(테스트 환경 전용 더미 기본값, docs/test-env.md).
insert into operator (id, "loginId", "passwordHash") values
  ('0a0a0a0a-0a0a-40a0-80a0-0a0a0a0a0a0a', 'qa_operator', :'operator_hash')
on conflict ("loginId") do nothing;

commit;
