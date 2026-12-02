"""Portrait of Amigo's invented municipal representative (Realistic Vision 5.1, CPU). The published avatar is seed 11.

Full pipeline (2026-12-02), with the talking-avatar environment (~/.local/share/amigo-kms/talking/venv):
  1. python deploy/tools/avatar_portrait.py OUT_DIR ~/.local/share/amigo-kms/talking/models/realistic-vision-5.1 11
  2. SadTalker (GPU; unload the LLM first if VRAM is short, then reload it and check it is fully on the GPU):
     inference.py --driven_audio X.wav --source_image OUT_DIR/cand_11.png --still --preprocess full --size 256
     --enhancer gfpgan       (talking.wav: ~8 s of Amigo's Hebrew TTS; idle/listening.wav: 7 s of quiet pink noise)
     Keep --still: without it SadTalker moves the head over a still body and the neck shows a seam.
  3. Life without a seam: move the whole frame (sway, tilt, breathing), one full cycle per clip so it loops:
     ffmpeg -i X.mp4 -vf "rotate=a='A*sin(2*PI*t/D)':fillcolor=0x4f5150,crop=w=iw*0.9:h=ih*0.9:
       x='(iw-ow)/2+iw*S*sin(2*PI*t/D+1.3)':y='(ih-oh)/2+ih*S*0.6*sin(4*PI*t/D)',scale=1024:1280"
       -c:v libx264 -crf 20 -an -movflags +faststart life-X.mp4
     D = clip seconds; talking A=0.016 S=0.035, listening A=0.012 S=0.03, idle A=0.010 S=0.025.
  4. Admin > Avatar: upload the three clips and choose the realistic avatar. No viseme sheet
     (deploy/tools/avatar_visemes.py): it pastes mouths at a fixed position and the frame moves.
"""
import sys, time, torch
from diffusers import StableDiffusionPipeline, DPMSolverMultistepScheduler
out, model, seeds = sys.argv[1], sys.argv[2], [int(s) for s in sys.argv[3].split(",")]
torch.set_num_threads(12)
pipe = StableDiffusionPipeline.from_pretrained(model, torch_dtype=torch.float32, safety_checker=None, requires_safety_checker=False)
pipe.scheduler = DPMSolverMultistepScheduler.from_config(pipe.scheduler.config, use_karras_sigmas=True, algorithm_type="dpmsolver++")
prompt = ("RAW photo, professional corporate headshot of a friendly woman in her thirties, municipal customer service "
          "representative, dark brown hair neatly tied back, gentle closed-mouth smile, looking directly at the camera, "
          "wearing a tailored navy blue blazer over a white blouse, head and shoulders, centered, plain light grey-blue "
          "studio background, soft even lighting, sharp focus, natural skin texture, 8k uhd, dslr")
neg = ("cleavage, revealing, bare shoulders, glasses, jewelry, text, logo, watermark, cartoon, illustration, 3d, "
       "deformed, disfigured, extra limbs, bad anatomy, blurry, lowres, open mouth, teeth, hands")
for s in seeds:
    t = time.time()
    img = pipe(prompt, negative_prompt=neg, width=512, height=640, num_inference_steps=28, guidance_scale=6.0,
               generator=torch.Generator().manual_seed(s)).images[0]
    img.save(f"{out}/cand_{s}.png"); print("seed", s, f"{time.time()-t:.0f}s", flush=True)
