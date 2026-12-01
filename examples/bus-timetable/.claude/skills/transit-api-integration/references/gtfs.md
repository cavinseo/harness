# GTFS 정적 피드 연동

GTFS(General Transit Feed Specification)는 대중교통 시간표 표준 포맷이다. 해외 도시 대부분과 일부 국내 기관이 제공한다. 사양 원문은 gtfs.org의 Reference를 확인한다.

## 필요한 파일과 정규화 매핑

| GTFS 파일 | 주요 필드 | 정규화 대상 |
|---|---|---|
| `agency.txt` | `agency_timezone` | `timezone` |
| `stops.txt` | `stop_id`, `stop_name`, `stop_lat`, `stop_lon`, `stop_code` | `stops[]` (`stop_code` → 표지판 번호) |
| `routes.txt` | `route_id`, `route_short_name`, `route_long_name`, `route_type` | `routes[]` (`route_type` 3 = 버스) |
| `trips.txt` | `trip_id`, `route_id`, `service_id`, `direction_id` | 시간표 집계의 연결 고리 |
| `stop_times.txt` | `trip_id`, `stop_id`, `departure_time`, `stop_sequence` | `timetables[].departures` |
| `calendar.txt` | `service_id`, 요일별 0/1, `start_date`, `end_date` | `service` 판정 |
| `calendar_dates.txt` | `service_id`, `date`, `exception_type`(1 추가 / 2 제거) | 공휴일·특별 운행 예외 |

## 주의점

- **24시 이후 시각**: `stop_times.txt`의 시각은 운행일 정오 기준 "-12시간"부터 센 값으로, `25:10:00` 같은 값이 정상이다. 그대로 보존하고 `timetable-logic`의 운행일 규칙으로 계산한다
- **service_id → weekday/saturday/holiday 매핑**: GTFS는 요일 조합이 자유로워 3분류에 딱 맞지 않을 수 있다. 정규화 스키마로 손실 변환하기보다, 필요하면 계약 문서에서 `service`를 `service_id` 기반으로 확장하도록 architect에게 제안한다
- **방향**: 같은 노선·정류장이라도 `direction_id`가 다르면 별도 시간표다. 계약에 방향 필드를 두지 않았다면 architect와 협의
- **용량**: `stop_times.txt`는 수백 MB가 될 수 있다. 스트리밍 파싱하고, 필요한 노선·정류장만 사전 집계해 저장한다
- **GTFS-Realtime**: 실시간 도착·차량 위치는 별도 Protocol Buffers 피드다. 제공 여부와 인증 방식은 기관별로 확인
