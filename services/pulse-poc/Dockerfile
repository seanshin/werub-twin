# Pulse Physiology POC 마이크로서비스 — 공식 kitware/pulse 이미지 래핑.
# 베이스에 Pulse Python(PyPulse) + 사전안정화 state 28종 동봉. 갭=pandas(import 체인) → 추가.
FROM kitware/pulse:4.3.1

# 베이스 이미지(Debian 11, 2024-10)는 OS CVE 백로그 보유(trivy: CRITICAL 36/HIGH 997, 대부분 os-pkgs).
# apt 업그레이드로 fix 가능 CVE 저감(FMEA F18 D 저감). 엔진 ABI 영향 무(런타임 스모크 재검증).
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && apt-get clean && rm -rf /var/lib/apt/lists/*

# 베이스 pip(20.3.4)은 구버전 → 업그레이드 후 런타임 의존 설치
RUN python3 -m pip install --no-cache-dir --upgrade pip \
 && python3 -m pip install --no-cache-dir pandas fastapi "uvicorn[standard]"

COPY app.py /pulse/bin/app.py
WORKDIR /pulse/bin

# 컨테이너 내부 포트(호스트 발행은 127.0.0.1 바인딩으로만 — 신뢰경계)
EXPOSE 8300
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8300", "--workers", "1"]
