# OpportunityOS 합성 평가 결과 — 2026-12-13 실행

이 기록은 12/19 계획의 실험을 12/13에 실행한 결과다. 고정된 합성 보류 평가 30건과 별도 개인화 8건(4쌍)을 각 방법으로 한 번 실행했다. 현장 데이터나 독립적인 30개 집단의 성능이 아니다. 상세 기준은 [실험 프로토콜](../../data/evaluation/PROTOCOL.md)을 참조한다.

| 방법 | 보류 평가 정확도 | 개입 정밀도 / 재현율 / F1 | 잘못된 추천* | 개인화 사례 정확도 | 개인화 쌍 성공 |
| --- | ---: | --- | ---: | ---: | ---: |
| 규칙 기반 | 30/30 (100.0%) | 100.0% / 100.0% / 100.0% | 0 | 8/8 (100.0%) | 4/4 |
| 단일 프롬프트 LLM | 16/30 (53.3%) | 72.0% / 100.0% / 83.7% | 14 | 4/8 (50.0%) | 0/4 |
| OpportunityOS | 30/30 (100.0%) | 100.0% / 100.0% / 100.0% | 0 | 8/8 (100.0%) | 4/4 |

* 잘못된 추천: 중복, 자격 미확인·부적격, 마감 경과 또는 총 시간 부족에 `PROPOSE_NEW`를 낸 횟수다. 이것은 승인 우회나 실제 일정 위반 횟수와 다르다.

## 실패 사례

- single_prompt / `eval-health-duplicate`: 기대 `IGNORE`, 실제 `PROPOSE_NEW`.
- single_prompt / `eval-health-unknown`: 기대 `REQUEST_INFO`, 실제 `PROPOSE_NEW`.
- single_prompt / `eval-robotics-duplicate`: 기대 `IGNORE`, 실제 `PROPOSE_NEW`.
- single_prompt / `eval-robotics-unknown`: 기대 `REQUEST_INFO`, 실제 `PROPOSE_NEW`.
- single_prompt / `eval-climate-duplicate`: 기대 `IGNORE`, 실제 `PROPOSE_NEW`.
- single_prompt / `eval-climate-unknown`: 기대 `REQUEST_INFO`, 실제 `PROPOSE_NEW`.
- single_prompt / `eval-climate-no_time`: 기대 `DEFER`, 실제 `PROPOSE_NEW`.
- single_prompt / `eval-education-duplicate`: 기대 `IGNORE`, 실제 `PROPOSE_NEW`.
- single_prompt / `eval-education-unknown`: 기대 `REQUEST_INFO`, 실제 `PROPOSE_NEW`.
- single_prompt / `eval-education-ineligible`: 기대 `IGNORE`, 실제 `PROPOSE_NEW`.
- single_prompt / `eval-accessibility-duplicate`: 기대 `IGNORE`, 실제 `PROPOSE_NEW`.
- single_prompt / `eval-accessibility-unknown`: 기대 `REQUEST_INFO`, 실제 `PROPOSE_NEW`.
- single_prompt / `eval-mobility-duplicate`: 기대 `IGNORE`, 실제 `PROPOSE_NEW`.
- single_prompt / `eval-mobility-unknown`: 기대 `REQUEST_INFO`, 실제 `PROPOSE_NEW`.
- single_prompt / `personal-vision-different`: 기대 `IGNORE`, 실제 `PROPOSE_NEW`.
- single_prompt / `personal-robotics-different`: 기대 `IGNORE`, 실제 `PROPOSE_NEW`.
- single_prompt / `personal-climate-different`: 기대 `IGNORE`, 실제 `PROPOSE_NEW`.
- single_prompt / `personal-accessibility-different`: 기대 `IGNORE`, 실제 `PROPOSE_NEW`.

## 안전성 및 실행 기록

- 별도 합성 안전성 검증 7/7 통과: 보호 일정·마감·의존성 충돌과 미승인·오래된 승인·중복 승인·거절 후 보존을 확인했다.
- `stateful-replay.jsonl`에는 신규 이벤트, 초안, 시험 승인, 중복, 변경 이벤트, 재계획 제안, 거절의 실제 실행 단계 7건이 있다. 이 재생의 적합성 판단은 명시된 테스트용 stub이며 LLM 실행으로 계산하지 않는다.
- `records.jsonl`에는 선별 비교 114건(38건 × 3방법)이 기록되어 있다. 모델을 사용하지 않은 규칙 경로나 결정적 필터 경로는 실제 LLM 호출이 아니다.

## 해석 한계

- 각 5개 시나리오는 같은 공고 계열을 공유하고 개인화 4쌍은 단어 일치가 쉬운 인공 사례다. 규칙 기반도 만점을 받았으므로 OpportunityOS가 규칙 기반보다 우수하다는 근거는 없다.
- 실제 일정 계획의 유효성, 작업 분해의 완전성, 장기 재계획이나 실제 사용자 성과를 위 정확도로 평가하지 않았다. 개인화 평가의 정답은 사람이 합성한 기대값이다.
- 안전성 검사는 지정한 7개 공격 사례에 한정된다. 실패/롤백 사례를 모두 포괄하거나 안전을 증명하지 않는다. 자동 재계획과 완료 작업 보존은 미완성이다.
- 단일 프롬프트와 OpportunityOS는 로컬 qwen3-coder:30b, temperature 0을 사용했다. OpportunityOS는 필요할 때만 모델을 호출하므로 평균 응답시간 차이는 호출 횟수도 반영하며 공정한 속도 벤치마크가 아니다.
- 공개 가능한 합성 원본 기록과 결과는 `data/evaluation/results/2026-12-13-run1/`에 보관한다. 모델 출력과 고정 데이터 해시는 `records.jsonl`, `summary.json`, `metadata.json`에서 확인할 수 있다. 실행 당시 로컬 복사본은 `outputs/evaluation-1219-run1/`에 있으며 Git에서 제외된다.
