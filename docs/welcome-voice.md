# The mayor's welcome — voice engines and pronunciation (2026-12-01)

## Reference videos (checked by title only, not downloaded)
| Video | Title (YouTube) | Channel |
|---|---|---|
| VMRXfLb0L-E | New Netanya mayor Avi Salama interviewed (Hebrew) | C14 |
| BcpAkkfYycs | "Avi Salama: I will be mayor of Netanya in the first round" (Hebrew) | All•in podcasts |
| NBoWDXw43xQ | "Netanya: interview du nouveau maire français" (French), 22 Jan 2026 | Qualita |

All three links are valid and their titles name Avi Salama. The speaker was not verified by listening. Public interviews are **not** consent: they are not used as voice samples.

## Generic voices in use now (local, this PC, CPU)
Measured by synthesizing the proposed script and listening back with the local recognizer (character error rate, lower is better).

| Language | Voice | Length | Understood | Notes |
|---|---|---|---|---|
| Hebrew | phonikud + "shaul" (non-commercial licence) | 18.0 s | 98.5% | "אמיגו" was heard as "הניגון" — check the name by ear |
| English | Piper LJ Speech (public domain) | 18.6 s | 97.3% | "Netanya" heard as "Netanyahu" — check by ear |
| French | Piper SIWIS (non-commercial) | 18.2 s | 96.8% | "Netanya" heard as "Netagne" |
| Spanish | Piper davefx (CC0) | 19.5 s | 100% | |
| Russian | Piper irina (licence unclear → non-commercial) | 21.0 s | 91.1% | "Нетания" heard as "Нитания" |
| Amharic | Meta MMS (non-commercial) | 33.8 s | 95.5%* | *checked with Meta's own recognizer (same family — optimistic). Slow, robotic. Needs a native speaker. |

The check runs automatically for every new recording (admin portal → Mayor's welcome) and can be repeated.

## Voice-cloning engines (only after documented consent)
| Engine | Runs | Hebrew | Amharic | en/fr/es/ru | Licence | Notes |
|---|---|---|---|---|---|---|
| ElevenLabs Instant Voice Cloning | cloud | check | v4 models only (per docs) | yes | paid service | built in (consent-gated); sends the approved text and the samples to ElevenLabs |
| Chatterbox Multilingual (Resemble AI) | local GPU | yes | no | yes | MIT; watermarks output | best local candidate; not installed — the GPU is used by the language model |
| XTTS-v2 (Coqui) | local GPU | no | no | yes | non-commercial (CPML) | not suitable |

No engine found covers Amharic in the mayor's voice; Amharic would stay with a generic voice (labelled) or use the mayor's own recording.

## The mayor speaks Hebrew
The welcome is spoken in Hebrew only (setting "Spoken language" = Hebrew). Residents who choose another language hear
the Hebrew recording with subtitles in their language: each approved translation must have the same number of sentences,
and sentence *n* is shown while he says sentence *n*. The text now says that Amigo, the AI assistant, will be happy to help.

## Rules built into the app
* Nothing is public until the text is approved by the mayor's office **and** a recording is approved; the switch is off by default.
* The mayor's voice (own recording or clone) requires an active consent record (scope, languages, dates, signed document, stored encrypted); revoking it unpublishes those recordings and deletes the cloned voice.
* The public API only serves published recordings; residents cannot make any voice say arbitrary text in the mayor's voice.
* Every recording is labelled for residents: synthetic voice / AI clone with consent / AI-translated text.
* The photo (official portrait, netanya.muni.il, credit רמי זרנגר) is stored but shown only after its use is marked authorized.

## Talking portrait (AI-animated photo) — only after consent
The app accepts a lip-synced video of the mayor's photo for a recording, and residents then see it instead of the still
photo, labelled "AI-animated photo, with the mayor's consent". Rules: the consent record must tick "animated photo"
and cover the language; the video length must match the recording (±2 s); it is approved and published together with
the recording; revoking the consent unpublishes it at once.

**Installed:** SadTalker (commit cd4c046, Apache-2.0 per its README; its 3D face model derives from the Basel Face Model —
check those terms before public use) in `~/.local/share/amigo-kms/talking` with its own Python 3.10 + CPU PyTorch
environment (~1.6 GB) and models (~1.7 GB: SadTalker 256, mapping, GFPGAN / facexlib from their GitHub releases).
It runs on the CPU at the lowest priority (the GPU's 6 GB are used by the language model): about 1.3 minutes of computing
per second of speech. The admin button "Generate animated photo (local)" queues it as a background job, and only when an
active consent allows an animated likeness for the language and the photo's use is authorized. It was tested on one of
SadTalker's sample artworks — never on the mayor's photo.

Other candidates (licences to be confirmed):

| Tool | Runs | Note |
|---|---|---|
| SadTalker | local GPU | one photo + audio → talking head; open source |
| MuseTalk | local GPU | real-time lip-sync; open source |
| LivePortrait | local GPU | needs a driving video; its face detector has a non-commercial licence |
| Wav2Lip | local GPU | non-commercial research licence — not suitable |
| HeyGen / D-ID | cloud | commercial talking-photo services (outside "local only") |

ElevenLabs makes voices only; it does not animate photos.

## Amigo's realistic avatar (local, free)
ElevenLabs' avatar and image generation API needs a Pro plan, so Amigo's realistic avatar was made locally:
* **Face:** Realistic Vision 5.1 (Stable Diffusion 1.5, CreativeML OpenRAIL-M — commercial use allowed with its use
  restrictions), downloaded to `~/.local/share/amigo-kms/talking/models/realistic-vision-5.1` (4.0 GB, safetensors only),
  run on the CPU (~80 s per 512×512 portrait). Prompted as an invented woman in her early fifties; four candidates, one chosen.
* **Clips:** SadTalker (local, CPU, GFPGAN face enhancer): *talking* driven by Amigo's ElevenLabs voice (Alice) saying a
  short Hebrew line; *idle* and *listening* driven by near-silence (blinks, mouth closed). Uploaded as Amigo's avatar clips
  (Assistant → Avatar) and played muted by state while the live voice speaks.
* With an ElevenLabs Pro plan, Assistant → Avatar → "Generate with ElevenLabs" makes sharper, lip-synced clips instead.

## Lips that follow each answer
Each spoken sentence comes with a loudness track (`/api/public/voice/speak` → `env`, 25 values a second, hex 0–f).
While it plays, the app draws the matching tile of the mouth-shape sheet (16 frames of the talking clip, from closed to
open, cut to the face) over the face area of the avatar video, updated every 40 ms. Building the sheet:
`~/.local/share/amigo-kms/talking/venv/bin/python deploy/tools/avatar_visemes.py talking.mp4 visemes.jpg visemes.json`,
then upload both to `POST /api/admin/avatar/visemes` (file + meta). The waist-up picture was made by extending the chosen
portrait around the unchanged face (Realistic Vision 5.1, inpainting on the GPU, 512×768).
