---
name: bus-timetable-orchestrator
description: "버스 시간표·실시간 도착정보 소프트웨어를 설계·구현·검증하는 에이전트 팀 오케스트레이터. '버스 시간표 앱 만들어줘', '버스 도착 알림 서비스', '정류장 버스 언제 와', '버스 정보 웹/CLI/챗봇 개발', '공공데이터 버스 API로 앱' 요청 시 사용. 후속 작업: 버스 앱 수정, 기능 추가(즐겨찾기·주변 정류장·시외버스 등), 지역 추가, 화면만 다시, 데이터 연동만 다시, QA 다시, 버그 수정, 재실행, 업데이트, 보완, 이전 결과 기반 개선 요청 시에도 반드시 이 스킬을 사용."
---

# Bus Timetable Orchestrator

버스 시간표·도착정보 소프트웨어를 요구사항부터 검증된 코드까지 만드는 통합 스킬.

## 실행 모드: 하이브리드

| Phase | 모드 | 이유 |
|-------|------|------|
| Phase 2 (설계) | 서브 에이전트 | architect 1명 단독 작업, 팀 통신 불필요 |
| Phase 3 (구축) | 에이전트 팀 | 데이터·클라이언트·QA가 계약을 기준으로 병렬 작업하며 점진 QA 피드백을 주고받음 |
| Phase 4 (통합 검증) | 리더 직접 + 팀 유지 | 수정 요청이 생기면 같은 팀이 바로 처리 |

## 에이전트 구성

| 에이전트 | 타입 | 역할 | 스킬 | 출력 |
|---|---|---|---|---|
| bus-architect | 커스텀 (`.claude/agents/bus-architect.md`) | 요구사항·데이터 계약 | bus-service-spec, timetable-logic | `_workspace/01_architect_spec.md`, `_workspace/01_architect_contracts.md` |
| transit-data-engineer | 커스텀 | 외부 데이터 연동·정규화·서버 API | transit-api-integration, timetable-logic | 서버/데이터 코드, `_workspace/03_data_engineer_notes.md` |
| bus-client-developer | 커스텀 | 클라이언트 화면 | bus-client-ux | 클라이언트 코드, `_workspace/03_client_developer_notes.md` |
| bus-qa-inspector | 커스텀 (general-purpose 권한 필요) | 점진 QA·최종 검증 | bus-qa-checklist, timetable-logic | `_workspace/03_qa_incremental.md`, `_workspace/04_qa_report.md` |
| (리더 = 이 오케스트레이터) | — | 요구사항 확인, 조율, 통합 검증, 보고 | — | 최종 요약 |

모든 Agent/TeamCreate 호출에 `model: "opus"`를 지정한다. 에이전트 팀 기능은 `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`이 필요하다 (`.claude/settings.json`에 설정됨).

## 워크플로우

### Phase 0: 컨텍스트 확인

1. `_workspace/`와 앱 디렉토리(spec에 기록된 경로, 기본 `app/`) 존재 여부를 확인한다
2. 실행 모드 결정:
   - **`_workspace/` 없음** → 초기 실행. Phase 1부터
   - **있음 + 부분 수정 요청** ("화면만", "API 연동만", "QA 다시", 버그 수정) → 부분 재실행. 해당 담당 에이전트만 호출하고 QA로 마무리. 아래 "부분 재실행 라우팅" 참고
   - **있음 + 새 요구사항** (다른 지역, 다른 플랫폼, 큰 기능 추가) → `_workspace/`를 `_workspace_{YYYYMMDD_HHMMSS}/`로 옮기고 Phase 1부터. 기존 앱 코드는 지우지 않고 architect에게 "기존 코드 확장"으로 전달
3. 부분 재실행 시 이전 산출물 경로를 에이전트 프롬프트에 넣어, 기존 결과를 읽고 피드백만 반영하게 한다

**부분 재실행 라우팅**
| 요청 | 호출 대상 | 이후 |
|---|---|---|
| 기능·범위·계약 변경 | bus-architect (서브) | 계약 변경 이력 확인 → 영향받는 쪽만 팀으로 재구축 |
| 데이터 소스·API 연동·시간 계산 버그 | transit-data-engineer + bus-qa-inspector (팀) | QA 체크리스트 A·B·C |
| 화면·표시 문제 | bus-client-developer + bus-qa-inspector (팀) | QA 체크리스트 C |
| 검증만 | bus-qa-inspector (서브) | 최종 리포트 갱신 |

### Phase 1: 요구사항 확인

1. 사용자 요청에서 지역 / 버스 종류 / 정보 종류(실시간·시간표) / 플랫폼 / 사용자 범위를 뽑는다 (`bus-service-spec` §1 표)
2. 빠진 항목이 지역이나 플랫폼이면 사용자에게 한 번에 묶어 묻는다. 나머지는 기본값으로 진행하고 가정으로 남긴다. 사용자가 비개발자로 보이면 선택지를 쉬운 말로 설명한다 ("실시간 도착 = 지금 몇 분 뒤 오는지", "시간표 = 하루 출발 시각 목록")
3. 인증키 보유 여부를 묻는다. 없으면 fixture 기반으로 끝까지 만들고 나중에 키만 넣으면 되게 한다고 안내한다
4. `_workspace/00_input/request.md`에 원문 요청 + 답변 + 가정을 저장한다

### Phase 2: 설계
**실행 모드:** 서브 에이전트

```
Agent(
  subagent_type: "bus-architect",
  model: "opus",
  prompt: "_workspace/00_input/request.md를 읽고 bus-service-spec 스킬 절차에 따라
           _workspace/01_architect_spec.md와 _workspace/01_architect_contracts.md를 작성하라.
           시간 규칙은 timetable-logic 스킬을 따른다. 앱 디렉토리 기본값은 app/."
)
```

완료 후 리더가 spec의 "가정", "기능(MVP)", "범위 밖", "데이터 소스 한계"를 사용자에게 5줄 이내로 요약해 확인받는다. 수정 요청이 있으면 architect를 재호출한다. 계약이 확정되기 전에는 Phase 3로 넘어가지 않는다 — 계약이 흔들리면 병렬 구현의 전제가 무너진다.

### Phase 3: 구축
**실행 모드:** 에이전트 팀

1. 팀 생성:
   ```
   TeamCreate(
     team_name: "bus-build-team",
     members: [
       { name: "transit-data-engineer", agent_type: "transit-data-engineer", model: "opus",
         prompt: "계약: _workspace/01_architect_contracts.md, 명세: _workspace/01_architect_spec.md.
                  transit-api-integration, timetable-logic 스킬을 따라 데이터 연동·정규화·서버 API를 구현하라.
                  모듈 하나가 끝날 때마다 bus-qa-inspector에게 검증을 요청하고,
                  엔드포인트가 완성되면 bus-client-developer에게 실제 응답 예시와 함께 알려라." },
       { name: "bus-client-developer", agent_type: "bus-client-developer", model: "opus",
         prompt: "계약과 명세를 읽고 bus-client-ux 스킬을 따라 클라이언트를 구현하라.
                  서버가 준비되기 전에는 계약 예시로 mock을 만들어 진행하고, 완료 알림을 받으면 실제 호출로 교체하라." },
       { name: "bus-qa-inspector", agent_type: "bus-qa-inspector", model: "opus",
         prompt: "bus-qa-checklist 스킬을 따라 모듈 완료 알림이 올 때마다 점진 검증하라.
                  경계면 문제는 양쪽 개발자 모두에게 알리고, 결과를 _workspace/03_qa_incremental.md에 누적하라." }
     ]
   )
   ```

2. 작업 등록:
   ```
   TaskCreate(tasks: [
     { title: "D1 외부 데이터 연동 + fixture 저장", assignee: "transit-data-engineer" },
     { title: "D2 정규화 + 시간 계산(다음 출발·운행 종료·경과 보정)", assignee: "transit-data-engineer", depends_on: ["D1 외부 데이터 연동 + fixture 저장"] },
     { title: "D3 서버 API 엔드포인트 구현 + 테스트", assignee: "transit-data-engineer", depends_on: ["D2 정규화 + 시간 계산(다음 출발·운행 종료·경과 보정)"] },
     { title: "C1 API 호출 계층 + mock", assignee: "bus-client-developer" },
     { title: "C2 핵심 화면(검색·도착정보·다음 출발·즐겨찾기) + 상태 처리", assignee: "bus-client-developer", depends_on: ["C1 API 호출 계층 + mock"] },
     { title: "C3 mock → 실제 API 교체", assignee: "bus-client-developer", depends_on: ["D3 서버 API 엔드포인트 구현 + 테스트", "C2 핵심 화면(검색·도착정보·다음 출발·즐겨찾기) + 상태 처리"] },
     { title: "QA: 정규화 검증 (체크리스트 A)", assignee: "bus-qa-inspector", depends_on: ["D2 정규화 + 시간 계산(다음 출발·운행 종료·경과 보정)"] },
     { title: "QA: 경계 시각 테스트 (체크리스트 B)", assignee: "bus-qa-inspector", depends_on: ["D2 정규화 + 시간 계산(다음 출발·운행 종료·경과 보정)"] },
     { title: "QA: 경계면 교차 비교 (체크리스트 C)", assignee: "bus-qa-inspector", depends_on: ["C3 mock → 실제 API 교체"] }
   ])
   ```

**팀원 간 통신 규칙**
- data-engineer → client-developer: 엔드포인트 완료·변경 알림 (경로 + 실제 응답 예시)
- data-engineer, client-developer → qa-inspector: 모듈 완료 시 검증 요청
- qa-inspector → 담당자(경계면이면 양쪽): 수정 요청 (파일:라인, 현재/기대 동작, 재현 입력)
- 계약 변경이 필요하면 누구든 리더에게 제안 → 리더가 승인하면 `01_architect_contracts.md`의 계약 변경 이력에 기록 후 전원에게 알림

**리더 모니터링**
- 유휴 알림이 오면 TaskGet으로 진행 상황 확인
- 인증키·네트워크 차단 보고가 오면 사용자에게 알리되, fixture 기반 진행은 멈추지 않는다
- 같은 경계면 문제가 두 번 반복되면 계약 문서가 모호한 것이므로 계약을 명확히 고친다

### Phase 4: 통합 검증
**실행 모드:** 리더 직접 (팀 유지)

1. 모든 작업 완료 확인 (TaskGet)
2. qa-inspector에게 최종 전체 검증 요청 → `_workspace/04_qa_report.md`
3. 리더가 직접 확인: spec의 실행 방법대로 설치·테스트 실행, 결과를 눈으로 확인
4. 실패 항목은 담당자에게 재할당 → 수정 → QA 재검증. 최대 2회 반복 후에도 남으면 리포트에 "미해결"로 남기고 진행
5. 앱 디렉토리에 `README.md` 확인 (실행 방법, 필요한 환경변수 이름, 인증키 발급 위치, 알려진 한계)

### Phase 5: 정리
1. 팀원들에게 종료 요청 (SendMessage) → TeamDelete
2. `_workspace/` 보존 (중간 산출물 삭제 금지)
3. 사용자에게 보고: 만든 것, 실행 방법, QA 요약(통과/실패/미검증), 인증키 등 사용자가 해야 할 일, 데이터 소스 한계
4. 피드백 요청: "결과에서 개선할 부분이 있나요? 팀 구성이나 진행 방식에 바꾸고 싶은 점이 있나요?" — 피드백을 받으면 CLAUDE.md 변경 이력에 기록하고 해당 에이전트·스킬을 수정한다

## 데이터 흐름

```
[리더] request.md
   ↓
[bus-architect] → 01_architect_spec.md + 01_architect_contracts.md   (서브)
   ↓ (사용자 확인)
[bus-build-team]                                                     (팀)
   transit-data-engineer ──응답 예시──▶ bus-client-developer
          │ 모듈 완료                         │ 화면 완료
          └──────────▶ bus-qa-inspector ◀─────┘
                        │ 수정 요청 (경계면 → 양쪽)
                        ↓
                 03_qa_incremental.md
   ↓
[리더 + QA] 04_qa_report.md + 실행 확인 → app/ (최종 산출물)
```

## 에러 핸들링

| 상황 | 전략 |
|---|---|
| 인증키 없음 / 외부 API 차단 | fixture 기반으로 끝까지 구현. 실 API 검증은 "미검증"으로 보고하고 키 넣는 방법 안내 |
| 선택 지역의 데이터 소스 불명확 | architect가 대안 2~3개 제시 → 사용자 선택 |
| 팀원 1명 중지 | SendMessage로 상태 확인 → 재시작, 실패 시 작업을 다른 팀원 또는 리더가 인수 |
| 계약 충돌 (서버·클라이언트가 다르게 구현) | 계약 문서를 기준으로 판정, 모호했다면 계약을 고치고 이력 기록 |
| QA 실패가 2회 수정 후에도 남음 | 리포트에 미해결로 명시하고 사용자에게 판단 요청 |
| 과반 팀원 실패 | 사용자에게 알리고 진행 여부 확인 |

## 테스트 시나리오

### 정상 흐름
1. 사용자: "서울 시내버스 정류장 도착정보 웹앱 만들어줘. 인증키 있어"
2. Phase 1: 지역=서울, 종류=시내, 정보=실시간+시간표, 플랫폼=웹 확정 → request.md
3. Phase 2: architect가 spec·계약 작성 (엔드포인트 5개) → 사용자 확인
4. Phase 3: 팀 3명 + 작업 9개. data-engineer가 D3 완료를 알리면 client-developer가 mock을 교체하고, QA가 A·B·C를 순차 통과
5. Phase 4: 테스트 전체 통과, 실제 정류장 1곳 조회 성공
6. 결과: `app/` 실행 가능, `_workspace/04_qa_report.md` 실패 0

### 에러 흐름
1. 사용자가 인증키 없이 "부산 버스 시간표 CLI" 요청
2. Phase 2: architect가 TAGO를 소스로 선택, "정류장별 정확한 시간표 없음 → 실시간 + 배차간격 추정" 한계를 명시 → 사용자 확인
3. Phase 3: data-engineer가 실제 호출 불가를 보고 → 리더가 사용자에게 알리고 fixture 기반으로 계속
4. QA 체크리스트 B에서 자정 직후 케이스 실패 → data-engineer 수정 → 재검증 통과
5. Phase 4: 리포트에 "실 API 미검증" 1건 + 키 발급·설정 방법 안내
6. 결과: 키만 넣으면 동작하는 CLI, 미검증 항목이 명시된 리포트

## 트리거 검증 쿼리

**Should-trigger:** "버스 시간표 알려주는 프로그램 만들어줘" / "우리 동네 정류장 버스 도착 시간 보는 웹앱" / "공공데이터 버스 API로 CLI 만들어줘" / "버스 앱에 즐겨찾기 추가해줘" / "버스 앱 화면만 다시 만들어줘" / "버스 앱 QA 다시 돌려줘" / "막차 시간이 이상하게 나와, 고쳐줘" / "시외버스 시간표도 보이게 확장해줘"

**Should-NOT-trigger:** "지금 강남역 가는 버스 몇 분 남았어?" (앱 개발이 아니라 정보 질의) / "지하철 노선도 앱 만들어줘" (다른 도메인) / "버스 회사 배차 근무표 엑셀 만들어줘" (스프레드시트 작업) / "GTFS 포맷이 뭐야?" (단순 질문, 직접 응답) / "택시 호출 앱 만들어줘"
