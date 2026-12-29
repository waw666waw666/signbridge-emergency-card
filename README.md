# SignBridge Emergency Card

Sign language → big readable text → tap to speak, for Deaf patients at emergency
rooms and service counters. Built on the Sign-Speak IRIS 5 API (`iris.5.glance`).

- Upload a signing clip (mp4/mov/webm/avi) → translated text shown large enough
  to read across a counter → one tap speaks it aloud (Web Speech API).
- No time to sign? Eight one-tap emergency phrase cards (chest pain, allergy,
  call an interpreter, …) work with zero network.
- The Secret API key never reaches the browser: `server.py` proxies
  `POST /v1/files` → `POST /v1/sign/translations` → poll, key from
  `SIGN_SPEAK_API_KEY` env only.

Run:

```bash
export SIGN_SPEAK_API_KEY=<your-secret-key>  # server-side only, never in browser
python3 server.py  # then open http://127.0.0.1:8000/
```

Verified live 2026-12-29 end to end: upload needs a `purpose=input` part before
the `file` part; job input is exactly `{"file_id": id}`; a 2s synthetic clip
returned status `completed` (empty text, as expected) with usage 2.0 input
seconds. A real signing clip still needs to be demoed in the submission video.


## Deploy (try-it link)
Any host that runs Python 3 stdlib only: set env `SIGN_SPEAK_API_KEY` (Secret, server-side only) and `PORT`, run `python3 server.py`. `Procfile` and `Dockerfile` included. Health check: `GET /api/health` returns key_configured true/false without revealing the key.
