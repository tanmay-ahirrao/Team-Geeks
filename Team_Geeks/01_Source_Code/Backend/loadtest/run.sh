#!/bin/sh
# Starts the fake AI, the app (gunicorn) and the worker, then runs Locust at each user count.
# Needs DATABASE_URL pointing at a THROWAWAY PostgreSQL database. Run from the project root:
#   DATABASE_URL=postgresql://... sh loadtest/run.sh 50 200 500
set -eu
: "${DATABASE_URL:?point this at a throwaway database}"
LOCUST=${LOCUST:-locust}
export ENV=dev ADMIN_PASSWORD="${ADMIN_PASSWORD:-Load-$$-test-only}" SECRET_KEY="load-test-only-key-$$-0123456789abcdef"
export LT_ADMIN_PASSWORD="$ADMIN_PASSWORD" PORT=8097 WEB_CONCURRENCY="${WEB_CONCURRENCY:-4}" FAKE_AI_DELAY="${FAKE_AI_DELAY:-1.5}"
# every virtual user shares one IP, so the per-IP limits are lifted for this test only
for v in PER_MIN ANON_PER_MIN IP_CEILING_PER_MIN LOGIN_PER_MIN REGISTER_PER_MIN LOGIN_FAILS_PER_MIN; do export RATE_LIMIT_$v=10000000; done
mkdir -p loadtest/results
python -m loadtest.fake_ai & AI=$!
python -m scripts.prestart > loadtest/results/prestart.log 2>&1
gunicorn -c gunicorn.conf.py loadtest.fake_app:app > loadtest/results/web.log 2>&1 & WEB=$!
python -m loadtest.fake_worker > loadtest/results/worker.log 2>&1 & WORKER=$!
trap 'kill $AI $WEB $WORKER 2>/dev/null || true' EXIT
for i in $(seq 60); do curl -fs "http://127.0.0.1:$PORT/api/health" >/dev/null && break; sleep 1; done
for users in ${@:-50 200 500}; do
  echo "=== $users users, fake AI delay ${FAKE_AI_DELAY}s, $WEB_CONCURRENCY web processes ==="
  $LOCUST -f loadtest/locustfile.py --headless -H "http://127.0.0.1:$PORT" -u "$users" -r "$((users / 10))" \
    -t "${DURATION:-60s}" --only-summary --csv "loadtest/results/u$users" > "loadtest/results/u$users.log" 2>&1 || true
  sed -n '/Type .*Name/,$p' "loadtest/results/u$users.log"
  echo "fake AI calls so far: $(curl -s http://127.0.0.1:8098/count)"
done
