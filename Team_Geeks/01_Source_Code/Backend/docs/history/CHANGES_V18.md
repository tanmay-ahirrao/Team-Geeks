# v18 - model safety screen

- Complaints the keyword guard does not hold are also screened by Sarvam. It can only add caution (hold / raise priority). No key, error or timeout: keywords decide.
- The complaint text is sent to Sarvam for this. Turn off with `SAFETY_MODEL_CHECK=false`. Check your consent wording covers it.
- Fixed: `SARVAM_API_KEY` placed in `.env` was not reaching the Sarvam client. With a key there, chat, voice and the planner now run live.
- Test with a real key: `python -m scripts.check_safety_model`
- Not tested against the real Sarvam service; tests use a stand-in.
