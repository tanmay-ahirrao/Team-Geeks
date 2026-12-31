# Account 4 notes: Kubernetes (k8s/ folder only)

**Important:** these files have NOT been run on k3d or Docker. No pod has ever started from them. See "What was tested".

## 1. What I made

| File | What it does |
|---|---|
| `namespace.yaml` | Creates the namespace `sarathi` |
| `configmap.yaml` | Settings that are not secret |
| `secret.example.yaml` | Shows which secrets exist (placeholders only) |
| `create-secret.ps1` | Creates real random secrets inside the cluster, writes no file |
| `postgres.yaml` | Database with a 2 GB persistent volume |
| `redis.yaml` | Redis |
| `migrate-job.yaml` | Runs `python -m scripts.prestart` once |
| `wait-for-migration.yaml` | Makes api, scheduler and worker wait for that job |
| `api.yaml` | 2 api copies and the only public Service (port 80 to 8000) |
| `scheduler.yaml` | Exactly 1 copy, no Service |
| `worker.yaml` | Background worker |
| `hpa.yaml` | Grows api from 2 to 4 copies when CPU is high |
| `kustomization.yaml` | Lets you apply everything with one command |

### TRUSTED_PROXIES is empty here, on purpose
In k3d, nothing in front of the app reads web requests or adds the visitor's IP address. It only forwards the connection. So any `X-Forwarded-For` header comes from the visitor and could be fake. **Do not** put `172.28.0.0/16` (that is for Compose) or the pod network here.

The downside: all visitors look like the same few IP addresses, so per-IP limits are shared. For example, 30 wrong logins in a minute pauses sign-in for everyone. This is fine for a local demo, not for a public server.

### Other choices
- `DB_POOL_SIZE=5`, `DB_MAX_OVERFLOW=5` and Postgres `max_connections=200`, so 4 api copies do not use up all database connections.
- The waiting step uses a Kubernetes account that can only read the `migrate` job.

## 2. How to run it (PowerShell)

### Once: install the tools
Install Docker Desktop and start it. Then:
```powershell
winget install -e --id Kubernetes.kubectl
winget install -e --id k3d.k3d
```
Close PowerShell and open it again.

### Create and deploy
Run these from the project folder (the one with `Dockerfile`), in this order. Stop if one fails.
```powershell
docker build -t shikayat-sarathi:local .
k3d cluster create sarathi -p "8081:80@loadbalancer" --k3s-arg "--disable=traefik@server:0"
k3d image import shikayat-sarathi:local -c sarathi
kubectl apply -f k8s/namespace.yaml
powershell -ExecutionPolicy Bypass -File k8s\create-secret.ps1
```
The last command prints the admin password. **Write it down.**

If you have a Sarvam key, type `$env:SARVAM_API_KEY = "your key"` before running the secret script. Without it the app still starts.

```powershell
kubectl apply -k k8s
kubectl wait --for=condition=complete job/migrate -n sarathi --timeout=600s
kubectl rollout status deployment/api -n sarathi --timeout=600s
kubectl rollout status deployment/scheduler -n sarathi --timeout=600s
kubectl rollout status deployment/worker -n sarathi --timeout=600s
```
Expected: `job.batch/migrate condition met`, then `successfully rolled out` three times. The first time is slow because Postgres and Redis images are downloaded.

### Check
```powershell
kubectl get pods,svc,pvc,hpa -n sarathi
curl.exe http://localhost:8081/api/health
curl.exe http://localhost:8081/api/ready
kubectl exec -n sarathi deploy/api -c api -- printenv SCHEDULER_LEADER
kubectl exec -n sarathi deploy/scheduler -c scheduler -- printenv SCHEDULER_LEADER
```
Expected:
- Pods: 2 `api`, 1 each of `db`, `redis`, `scheduler`, `worker`, all `1/1 Running`. 1 `migrate` pod `Completed`.
- `pgdata` is `Bound`.
- The HPA shows something like `5%/70%`. `<unknown>` for the first minute or two is normal.
- Health: `{"status":"ok"}`. Ready: starts with `{"status":"ready"`.
- The last two commands print `false`, then `true`.

Then open http://localhost:8081 and sign in at http://localhost:8081/staff as `admin`.

Check that data survives a database restart:
```powershell
kubectl rollout restart deployment/db -n sarathi
kubectl rollout status deployment/db -n sarathi
```
Your admin login and any complaint you filed should still be there.

### Optional: try the autoscaling
```powershell
kubectl run load -n sarathi --image=busybox:1.36 --restart=Never -- sh -c "for i in 1 2 3 4 5 6 7 8; do (while true; do wget -q -O /dev/null http://api/; done) & done; wait"
kubectl get hpa -n sarathi --watch
```
If CPU goes above 70%, `REPLICAS` rises, up to 4. It may not get that high with this small load. Press Ctrl+C, then:
```powershell
kubectl delete pod load -n sarathi
```

### Logs
```powershell
kubectl logs -n sarathi job/migrate -c migrate
kubectl logs -n sarathi -l app=api -c api --prefix --tail=100
kubectl logs -n sarathi deploy/scheduler -c scheduler --tail=100
kubectl logs -n sarathi deploy/worker -c worker --tail=100
```
If a pod is stuck:
```powershell
kubectl logs -n sarathi deploy/api -c wait-for-migration
kubectl get events -n sarathi --sort-by=.lastTimestamp
kubectl describe pods -n sarathi
```

| You see | Meaning |
|---|---|
| `Init:0/1` | Still waiting for the migration. Check the migrate logs |
| `ImagePullBackOff` on api | Run the `k3d image import` command again |
| `CreateContainerConfigError` | The secret is missing. Run the secret script |
| `UniqueViolation` in api logs | The image is older than the `prestart.py` fix. Follow "After you change the code" |
| migrate failed for good | Fix the cause, then `kubectl delete job migrate -n sarathi` and `kubectl apply -k k8s` |

### After you change the code
```powershell
docker build -t shikayat-sarathi:local .
k3d image import shikayat-sarathi:local -c sarathi
kubectl delete job migrate -n sarathi
kubectl apply -k k8s
kubectl wait --for=condition=complete job/migrate -n sarathi --timeout=600s
kubectl rollout restart deployment/api deployment/scheduler deployment/worker -n sarathi
```
Do not delete the `migrate` job at any other time. New api pods look for it, and will wait forever if it is gone.

### Stop, start, delete
```powershell
k3d cluster stop sarathi      # keeps your data
k3d cluster start sarathi
```
Delete **everything**, including the database and secrets:
```powershell
k3d cluster delete sarathi
```

## 3. What was tested

Tested in a Linux sandbox:
- All manifests loaded into a real Kubernetes 1.33 API server with strict checking.
- The waiting script kept waiting, then exited after I marked the job successful by hand. Its account cannot read other jobs or any secret.
- `create-secret.ps1` in PowerShell 7.4: it made the secret, the encryption key is valid, and a second run changed nothing.
- The app outside containers, with Postgres 16, Redis and `ENV=prod`: prestart, health, ready, home page, and the worker's two probe commands.
- With `TRUSTED_PROXIES` empty, fake `X-Forwarded-For` values were ignored.
- Memory requests are based on measured use: about 215 MB per gunicorn process and 170 MB for an idle worker.

**NOT tested:**
- Docker build, k3d, image import, or any running pod.
- Probes, init containers and passwords inside real pods.
- http://localhost:8081, the LoadBalancer, the persistent volume and autoscaling.
- Windows, and Windows PowerShell 5.1.
- The commands in section 2, as written.

## 4. Changes needed from others (I did not make them)

1. **Owner of Compose:** each process can open 30 database connections by default, and Postgres allows 100. With 2 api copies, scheduler and worker this can run out under load. Set `DB_POOL_SIZE=5` and `DB_MAX_OVERFLOW=5`.
2. **Owner of `.gitignore` and `.dockerignore`:** add `k8s/secret.yaml`, in case someone makes a real secret file there.
3. **Owner of `DEPLOY.md`:** add one line pointing to these Kubernetes steps.

Already done: the `scripts/prestart.py` fix for the agent tables (reported as applied; I have not seen or tested that copy).
