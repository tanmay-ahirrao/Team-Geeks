# Team Geeks merged build

- Base: grievance_system_2 (includes its security and spelling fixes).
- Added: v6 Track 13 (dashboards, notifications, admin correction), merged three-way against v6 T8.
  One test conflict (tests/test_t8_escalation.py) resolved in favour of system_2.
- Added: clustered staff map from merged v6 (junior and admin), replacing the staff heat map screens.
  OFFICER became JUNIOR; hotspot CSV now uses the same rule and columns as the new map.
- Upgrade an existing database: back it up, then `alembic upgrade head` (adds notifications.read_at).
