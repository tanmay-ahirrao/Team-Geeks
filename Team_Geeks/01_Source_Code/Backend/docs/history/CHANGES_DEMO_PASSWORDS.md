# Demo passwords (apply after permissions_fix_2.patch)

- Removed the passwords shown on the staff sign-in page.
- The three published demo passwords work only when `DEMO_MODE=true`, `ENV=dev` and the request comes
  directly from the same computer. This applies to every account, including ones already in the database.
- Demo accounts are created only in demo mode. With no `ADMIN_PASSWORD` outside it, no admin is created.
- An existing admin account with a demo password is moved to `ADMIN_PASSWORD` at startup.
- `ENV=prod` will not start with `DEMO_MODE=true` or a demo `ADMIN_PASSWORD`.
- Sign-up and user management refuse the demo passwords outside demo mode.

## Before you deploy or demo
- Everyone has to sign in again once: older sessions cannot be told apart from demo sessions.
- A local demo now needs `DEMO_MODE=true` in `.env`.
- Demo logins no longer work from a phone, over Wi-Fi, through a tunnel or in Docker. Use your own passwords.
- Officer or citizen accounts that had a demo password cannot sign in outside demo mode; an admin sets a new one.
