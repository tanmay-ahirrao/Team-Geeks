# Shikayat Sarathi frontend: design decisions (27 Dec 2026)

Follow the pictures in `docs/design_reference/` EXCEPT where this file says otherwise. This file wins.
Pictures contain invented names, numbers and features. Never copy them as real data.

## Pictures (file names start with Gemini_Generated_Image_)
| File ending | Screen |
|---|---|
| 61d6382d604183be | Login / sign up |
| 0a24649d729b5600 | Home |
| e248f11a3963868b | Chatbot |
| 50e387fa88d13c56 (and __1_, __2_) | Reports, Settings, My Complaints |
| edc12caffc2358d5 (and __1_) | City art, light and dark |

## Every page
- Responsive for mobile and laptop.
- Marathi / Hindi / English slider at the top of every page, error pages included. It must work, and all text must be translated.
- Light: cream/white with navy lines. Dark: completely dark blue with white text and white-line city.
- City art at the bottom (app/static/app/img/city-light.png, city-dark.png). Never behind data or long text.
- Help, Privacy and Terms at the bottom of every page. On mobile, above the bottom tabs. In chatbot: menu or one small line.
- Laptop header: logo, Home, My Complaints, Reports, Settings, Register a Grievance, notification bell. Mobile: bottom tabs.
- Help robot opens the chatbot and must not cover buttons. No sparkle watermark. No breadcrumbs.
- Do not claim "Official" portal. Do not promise SMS or WhatsApp.

## Flow
Login first, then Home. Register a Grievance offers two choices: Chat with assistant, or Fill quick form.

## Login / sign up
- Username (not email/mobile). No DigiLocker, Aadhaar, OTP button or "Remember me".
- Keep 112 emergency box and staff sign-in link. "Forgot password" only where email sign-in is enabled.

## Passwords (sign up, change, reset)
- No checklist, hints or strength bar. Only on submit, show only the mistakes made.
- Blocking rules (server too): 8+ characters, not common, no username/name, passwords match.
- Capital, number, symbol are NOT required. Small "Suggest a password" link on sign up (proposed, may be dropped).

## Home
As the picture: headline, two buttons, blue curve, three "How It Works" cards. Change "SMS/email updates" to "Get updates and track progress".

## Chatbot and quick form
- Chatbot as the picture, without "Read". Show "Online" only if it reflects a real connection. Keep voice and photo.
- Quick form in the same style: Problem (description, photo), Location (GPS, taluka, locality, PIN), Finish (extra details, recurring, consent). Keep every existing field.

## My Complaints
Search, status filters, three count cards, expanding six-step timeline. Keep sorting, photos, follow-up questions, disputes, offline copy, sensitive-case hiding. No Export Report, no satisfaction percentage.

## Reports
Totals, monthly filed vs resolved chart, category donut, for citizens and staff. Citizens: district-wide, no sensitive data. Officers: their department. Admins: all. No export for citizens. Real figures only; label mock history.

## Settings
Username, full name, email, password, language, theme, accessibility, install app, log out (this device / all).
Remove mobile number, city, SMS/WhatsApp/email switches, linked accounts, "Verified".

## Staff
- Sign-in like citizen login: government-allotted ID and password, email code if enabled, no sign up.
- Laptop sidebar, mobile menu. Officers see their scope; admins all departments plus admin tabs.
- Case screen: "Why this decision?" (category, urgency, similar cases, confidence, policy rule).
- Analysis: monthly, category, status, urgency, SLA; admins also department and taluka.
- Map: hotspots, filters, taluka table; sensitive cases never identified.
- KEEP all staff CSV downloads.

## Information and error pages
Same header, footer and colours; one reading column. Error pages: large code, short message, two buttons, city art
(404: Go to Home + Track My Complaint; 500: Try again + Go to Home; logged out: logo only in header).

## Not confirmed by Tanmay
- Home: keep recent complaints and status below the two buttons; move public figures to Reports.
- Staff dashboard opens on an overview (cards, small map, graphs, five urgent cases).
- A citizen-side map beyond the location picker.

## Status
Done (v11): v10 work, plus similar past cases in the Why box and a confirm box on password reset. Open: officer map (being worked on separately). Test on your own laptop and phone.
Left: everything else above, including backend work for monthly/category data and server password rules.
Test on the running app: mobile, laptop, light, dark, three languages.
