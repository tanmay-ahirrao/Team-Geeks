# Running the free pilot

## Accounts you create (all have free tiers; check current terms)
Oracle Cloud (server, pick an Indian region), DuckDNS (free name), Brevo (email), Cloudflare (Turnstile), UptimeRobot.

## Server
1. Create an Always Free Ampere A1 instance with Ubuntu. Open ports 80 and 443 in **both** the Oracle security list and
   the server firewall. Keep 8000, 8080 and 5432 closed.
2. Point your DuckDNS name at the server's public IP.
3. Install Docker with its Compose plugin (2.24 or newer). Copy the project to the server.
4. `cp deploy/env.pilot.example .env`, fill every `<...>`, then `chmod 600 .env`. Save a copy off the server.
5. Start:
```bash
docker compose up -d --build        # COMPOSE_FILE in .env adds the HTTPS file
docker compose run --rm --no-deps api python -m scripts.alert "test" you@example.com
```

## Backups and monitoring
Run `bash deploy/backup.sh` then `bash deploy/restore_test.sh`. Then `crontab -e`:
```
30 20 * * *  cd ~/shikayat && bash deploy/backup.sh >> backup.log 2>&1
*/5 * * * *  cd ~/shikayat && bash deploy/monitor.sh >> monitor.log 2>&1
0 21 * * 0   cd ~/shikayat && bash deploy/restore_test.sh >> restore.log 2>&1
```
(Times are the server's clock, normally UTC.)

**Off the server:** in Oracle Object Storage create a bucket and a pre-authenticated request that allows object writes,
and put its URL (ending in `/o/`) in `BACKUP_UPLOAD_URL`. It expires on the date you choose: renew it. This copy is in
the same Oracle account, so also download a backup to your own computer now and then.

In UptimeRobot add an HTTPS check for `https://<your name>/api/health`.

Use these `deploy/` backup scripts for the pilot; `scripts/backup.sh` is the plain, unencrypted alternative.

## Privacy
Account deletion is in Settings; it is refused while a complaint is open. Retention stays off until your team picks a
period. Then set `RETENTION_DAYS` and add a daily cron line:
`docker compose exec -T api python -m scripts.retention --apply`

After upgrading from v31 or earlier, run this once. It cleans cases that were already erased:
`docker compose exec -T api python -m scripts.retention --repair --apply`
What is erased and what is kept: `docs/ERASURE.md`.

Before inviting anyone, fill the blanks in `app/static/pages/js/site-config.js` (who runs the service, contact,
retention, outside processors) and have the privacy and terms pages reviewed.

Erased data remains in backups until they are deleted (14 days on the server; set a lifecycle rule on the bucket).

## Phone check before inviting people
- [ ] Sign in with an email code, and reset a password
- [ ] File a complaint with a photo and location; find it under My complaints
- [ ] Officer moves it to In progress, then Resolved; each email arrives
- [ ] Citizen confirms, or disputes
- [ ] Delete a test account
- [ ] Stop the `api` containers; an alert email arrives; start it again

## Finish line (2 weeks)
Small group files and tracks complaints, emails arrive, a restore test passes, no serious bug is open.
