# 고정 길이 이동 구간 극값 계산의 성능 비교: 직접 탐색, 단조 덱, 블록 방식

고급알고리즘 개인 프로젝트. 시간순 고가·저가 배열에서 길이 W인 모든 완전한 창의 (최고가, 최저가)를 산출한다. 직접 탐색, 단조 덱, 블록 기반 누적 극값의 결과가 일치하는지 검증한 뒤 실행시간과 추가 작업 메모리를 비교한다. [문제와 실험 사양](SPEC.md)

## 실행 환경

- Linux, GNU Make, GCC의 C++17 컴파일러, Python 3.9 이상을 사용한다.
- 그래프 생성에는 matplotlib가 필요하다. 설치할 때는 가상환경을 사용할 수 있다.
- 기본 컴파일은 GCC, C++17, -O2, 단일 스레드다. Python은 실험 반복과 CSV·그래프 생성을 담당한다.

~~~sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
make test
make smoke
~~~

make test는 손으로 계산한 사례, 경계 입력, 고정 시드 차등 검증을 실행한다. make smoke는 하나의 조건에 대해 세 방법, 입력과 출력 체크섬, CSV 요약과 그래프 생성까지 점검한다. 예비 실행 결과는 build/smoke에 생성된다.

~~~sh
make all
./build/benchmark scan 1000 20 walk 42 count
./build/benchmark deque 1000 20 walk 42 count
./build/benchmark block 1000 20 walk 42 count
~~~

세 줄은 동일한 입력·출력 체크섬과 Q=981을 출력한다. count 모드의 elapsed_ns는 계수 실행에서 나온 값이다. 공식 시간 표는 time 모드로 별도 측정한다. [작은 입력의 예상 출력](tests/test_extrema.cpp)

## 본 실험 재현

~~~sh
make build/benchmark
python3 scripts/run_experiment.py --profile full --output build/reproduction
python3 scripts/plot_results.py --profile full --results build/reproduction
~~~

기본 조건은 최대 1,000만 봉이다. 가장 큰 조건에서 공통 입력·출력 배열에 약 320 MB가 필요하다. 조건·방법별로 사전 실행 1회, 시간 측정 5회, 연산 계수 1회를 수행한다. 각 실행은 독립 프로세스다. 측정 시간은 작업 버퍼의 할당·해제와 출력 계산을 포함한 알고리즘 호출 전체의 경과 시간이다. 진행 로그에는 시각, 진행률, 조건·단계, 소요시간이 나온다. 경과 시간은 장비와 실행 환경에 따라 변하고, 입력·출력 체크섬과 가격 비교 횟수는 같은 설정에서 재현된다.

## 추가 실험 재현

보고서 11쪽의 직접 탐색 시간 예측치는 `results/summary.csv`에서 100만 봉 walk의 W=20 중앙값을 20으로 나누고 각 창 길이를 곱해 구한다. 나머지 네 길이의 상대오차는 예측값과 실측값의 절대 차이를 실측값으로 나눈 값이다. 12쪽에서는 덱의 다섯 중앙값 가운데 중간값을 정수 ms로 반올림한 뒤 직접 탐색의 기울기로 나눠 두 시간이 비슷해질 창 길이를 추정한다.

직접 탐색과 단조 덱의 시간 중앙값 순위가 바뀌는 구간을 확인한다. 시드 42의 무작위 보행 100만 봉에서 W=25, 30, 31, 32, 33, 34, 35, 40, 45, 50을 세 방법으로 비교한다. 조건·방법별 사전 실행 1회, 시간 측정 11회, 연산 계수 1회로 총 390회다.

~~~sh
make build/benchmark
python3 scripts/run_experiment.py --profile crossover --output build/crossover
python3 scripts/plot_results.py --profile crossover --results build/crossover
~~~

`summary.csv`의 `faster_than_deque`는 같은 W와 반복 번호에서 해당 방법이 단조 덱보다 빨랐던 횟수다. 덱 자체는 빈칸으로 둔다. `crossover.png`는 W=30~35의 직접 탐색과 단조 덱 중앙값을 확대한다. 실행 환경과 측정 편차에 따라 순위가 바뀌는 위치는 달라질 수 있다.

보고서 12쪽의 표와 그래프는 첫 실험 결과다. 동일 설정으로 다시 측정한 원자료와 요약은 `results/crossover/recheck/`에 있다. 재검증하려면 위 두 명령의 출력 및 입력 경로를 모두 `build/crossover/recheck`로 바꿔 다시 실행한다. 각 실험의 중앙값을 따로 구하면 직접 탐색과 덱의 순위가 바뀐 구간은 각각 33~34봉과 32~33봉이다.

보고서 13쪽은 위 실험과 겹치지 않는 시드 1~10으로 100만 봉 무작위 보행을 생성해 W=30~36에서 비교한 결과다. 70조합의 순서와 각 회차의 방법 순서를 섞는다. 각 방법의 시간 측정 11회, 사전 실행과 연산 계수 각 1회로 총 2,730회다.

~~~sh
python3 scripts/run_experiment.py --profile seeds --output build/seeds
python3 scripts/plot_results.py --profile seeds --results build/seeds
~~~

`seeds/summary.csv`에는 시드별로 세 방법의 시간 중앙값이 있다. `seed_gaps.png`의 각 점은 같은 W와 시드에서 직접 탐색의 중앙값에서 덱의 중앙값을 뺀 차이다. 음수면 직접 탐색, 양수면 덱이 빠르다. 선은 W별로 이 차이 10개의 중앙값을 잇는다.

보고서 17쪽의 경계 조건 실험에서는 N=W=1,000,000의 무작위 보행 입력으로 방법마다 7회 시간을 측정한다. 요약을 생성할 때 직접 탐색과 블록 방식의 가격 비교 횟수가 각 구현의 계산식과 일치하는지 확인한다.

~~~sh
python3 scripts/run_experiment.py --profile boundary --output build/boundary
python3 scripts/plot_results.py --profile boundary --results build/boundary
~~~

| 경로 | 내용 |
|---|---|
| results/measurements.csv | 9조건의 반복별 원자료, 입력 및 출력 체크섬, 상태 |
| results/summary.csv | 조건·방법별 중앙값, 최소·최대 시간, 보조 메모리와 연산량 |
| results/environment.json | 측정 장비와 버전, 시드, 반복 횟수 |
| results/validation.log | 정답 검사 및 ASan·UBSan 검증 실행 기록 |
| results/benchmark.log | 본 실험 진행 로그 |
| results/crossover/ | 창 길이 10조건의 원자료·요약·환경·그래프 |
| results/seeds/ | 시드 10개 × 창 길이 7개의 원자료·요약·환경·시간 차이 그래프 |
| results/boundary/ | 창이 하나인 추가 실험의 원자료·요약·환경 |
| report/ | 본문과 최종 PDF를 작성하는 데 사용한 그림 |

`make benchmark`는 `results/`에 기본 실험 원자료를 기록한다. `make charts`는 그 원자료를 읽어 요약과 그래프를 만든다. 제출 당시 원자료를 보존하며 재실행하려면 위의 `build/reproduction`, `build/crossover`, `build/seeds`, `build/boundary` 경로를 사용한다. 합성 실험 데이터는 `src/benchmark.cpp`에서 조건마다 생성한다.

외부 코드 복사 없이 세 알고리즘을 구현했다. 블록 방식의 원리는 van Herk의 논문을 참고했다. [문헌](https://doi.org/10.1016/0167-8655(92)90069-C)

보고서 편집 원본은 report/report.html이다. PDF는 report/run-capture.png의 실제 터미널 화면을 포함한다. 로컬에서 다시 만들려면 PyMuPDF를 설치한 뒤 `python3 scripts/build_report.py --output build/range_extrema_report.pdf`를 실행한다. 공개 저장소 연결을 검증한 경우 `--published` 옵션을 추가한다. 제출자 정보를 표지에 넣으려면 `--student-id`와 `--student-name`을 함께 지정한다.
